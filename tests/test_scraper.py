import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, '/app')
root = Path(tempfile.mkdtemp())
os.environ['PHOTO_DIR'] = str(root / 'photos')
os.environ['DATA_DIR'] = str(root / 'data')
(root / 'photos' / 'nested').mkdir(parents=True)
import app
import scraper
from PIL import Image

class ScraperTest(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        self.client.post('/api/login', json=dict(username='admin',password='admin'))
        self.headers={'X-CSRF-Token':self.client.get('/api/me').json['csrf']}
    def post(self,path,data):
        if path=='save':
            check=self.client.post('/api/scrape/check',json={'tokens':[data['token']]},headers=self.headers)
            if check.status_code==200:data=dict(data,confirmations={data['token']:check.json['results'][0]['signature']})
        return self.client.post('/api/scrape/'+path,json=data,headers=self.headers)
    def stage(self):
        def fake(url,path):
            Image.new('RGB',(32,24),'blue').save(path,format='PNG')
            return 'https://images.example/photo.png'
        with patch('scraper.download',side_effect=fake):
            result=self.post('download',dict(url='https://images.example/photo.png'))
        self.assertEqual(result.status_code,200,result.json)
        return result.json['token']
    def test_save_collision_scan_and_persistence(self):
        one,two=self.stage(),self.stage()
        first=self.post('save',dict(token=one,folder='nested'))
        second=self.post('save',dict(token=two,folder='nested'))
        self.assertEqual(first.status_code,200,first.json)
        self.assertEqual(second.status_code,200,second.json)
        self.assertNotEqual(first.json['item']['path'],second.json['item']['path'])
        import json
        self.assertIn(first.json['item']['id'],{r['id'] for r in json.loads(app.INDEX.read_text())})
        app.scan('incremental')
        self.assertEqual(app.status['added'],0)
        self.assertGreaterEqual(app.status['reused'],2)
        self.assertEqual(self.post('save',dict(token=one,folder='')).status_code,404)
    def test_invalid_and_restricted_targets(self):
        token=self.stage()
        for folder in ('../escape','.gallery-trash','/tmp','missing'):
            self.assertEqual(self.post('save',dict(token=token,folder=folder)).status_code,409)
        app.status['running']=True
        self.assertEqual(self.post('save',dict(token=token,folder='')).status_code,409)
        app.status['running']=False
        with patch.object(Path,'open',side_effect=PermissionError):
            self.assertEqual(self.post('save',dict(token=token,folder='')).status_code,409)
        self.assertEqual(self.post('save',dict(token=token,folder='')).status_code,200)
    def test_auth_and_cancel(self):
        self.assertEqual(app.app.test_client().post('/api/scrape/download',json={'url':'x'}).status_code,401)
        self.assertEqual(self.client.post('/api/scrape/download',json={'url':'x'}).status_code,403)
        token=self.stage()
        self.client.post('/api/users',json=dict(username='reader',password='readerpass'),headers=self.headers)
        reader=app.app.test_client();reader.post('/api/login',json=dict(username='reader',password='readerpass'))
        headers={'X-CSRF-Token':reader.get('/api/me').json['csrf']}
        self.assertEqual(reader.post('/api/scrape/save',json=dict(token=token,folder=''),headers=headers).status_code,404)
        self.post('discard',dict(tokens=[token]))
        self.assertEqual(self.post('save',dict(token=token,folder='')).status_code,404)
        self.client,self.headers=reader,headers
        token=self.stage()
        self.assertEqual(self.post('save',dict(token=token,folder='')).status_code,200)
    def test_non_images_and_private_urls(self):
        for url in ('file:///etc/passwd','http://127.0.0.1/x','http://[::1]/x'):
            self.assertEqual(self.post('download',dict(url=url)).status_code,400)
        def fake(url,path):
            path.write_text('<html>not image</html>')
            return url
        with patch('scraper.download',side_effect=fake):
            self.assertEqual(self.post('download',dict(url='https://example.com/x')).status_code,400)
        self.assertEqual(self.post('download',[]).status_code,400)
    def test_redirect_private(self):
        response=unittest.mock.Mock(status=302)
        response.getheader.return_value='http://127.0.0.1/private'
        with patch('scraper.socket.getaddrinfo',side_effect=[[(2,1,6,'',('93.184.216.34',80))],[(2,1,6,'',('127.0.0.1',80))]]), patch('scraper.socket.create_connection'), patch('scraper.http.client.HTTPConnection') as conn:
            conn.return_value.getresponse.return_value=response
            with self.assertRaises(ValueError):
                scraper.download('http://example.com/x',root/'test.part')
            self.assertEqual(conn.call_count,1)

if __name__=='__main__':unittest.main()
