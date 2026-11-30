import importlib.util
import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from upload_helper import upload


class ExtensionTest(unittest.TestCase):
    def test_preview_reuses_decode_and_checks_owner_before_304(self):
        from unittest.mock import patch
        token=upload(self.c,self.h).json['token']
        url='/api/scrape/'+token+'/preview'
        response=self.c.get(url)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.headers['Cache-Control'],'private, no-cache')
        etag=response.headers['ETag']
        content=response.data
        response.close()
        with patch('scraper.Image.open',side_effect=AssertionError('decoded cached preview')):
            response=self.c.get(url)
            self.assertEqual(response.data,content)
            response.close()
            checked=self.c.get(url,headers={'If-None-Match':etag})
            self.assertEqual(checked.status_code,304)
            self.assertEqual(checked.headers['Cache-Control'],'private, no-cache')
        self.c.post('/api/users',json={'username':'other','password':'otherpass'},headers=self.h)
        other=self.m.app.test_client()
        other.post('/api/login',json={'username':'other','password':'otherpass'})
        self.assertEqual(other.get(url,headers={'If-None-Match':etag}).status_code,404)
        anonymous=self.m.app.test_client()
        denied=anonymous.get(url,headers={'If-None-Match':etag})
        self.assertEqual(denied.status_code,401)
        self.assertEqual(denied.headers['Cache-Control'],'no-store')
        self.c.post('/api/scrape/discard',json={'tokens':[token]},headers=self.h)
        self.assertEqual(self.c.get(url,headers={'If-None-Match':etag}).status_code,404)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root/'photos').mkdir()
        os.environ['PHOTO_DIR'] = str(root/'photos')
        os.environ['DATA_DIR'] = str(root/'data')
        self.m = self.module()
        self.c = self.m.app.test_client()
        self.c.post('/api/login', json={'username':'admin','password':'admin'})
        self.h = {'X-CSRF-Token':self.c.get('/api/me').json['csrf']}

    def module(self):
        spec = importlib.util.spec_from_file_location('extension_test_app', '/app/app.py')
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    def tearDown(self):
        self.tmp.cleanup()

    def test_token_scope_multiple_devices_and_revocation(self):
        self.assertEqual(self.c.post('/api/extension/token', json={}).status_code,403)
        token = self.c.post('/api/extension/token',json={},headers=self.h).json['token']
        headers = {'Authorization':'Bearer '+token}
        c = self.m.app.test_client()
        self.assertEqual(c.get('/api/extension/ping',headers=headers).status_code,200)
        self.assertEqual(c.get('/api/images',headers=headers).status_code,401)
        self.assertEqual(c.post('/api/extension/upload',data={}).status_code,401)
        second = self.c.post('/api/extension/token',json={'name':'笔记本'},headers=self.h).json
        self.assertEqual(c.get('/api/extension/ping',headers=headers).status_code,200)
        self.assertEqual(c.get('/api/extension/ping',headers={'Authorization':'Bearer '+second['token']}).status_code,200)
        self.assertEqual(self.c.post('/api/extension/revoke',json={},headers=self.h).status_code,400)
        self.assertEqual(self.c.post('/api/extension/revoke',json={'id':second['id']},headers=self.h).status_code,200)
        self.assertEqual(c.get('/api/extension/ping',headers={'Authorization':'Bearer '+second['token']}).status_code,401)
        self.assertEqual(c.get('/api/extension/ping',headers=headers).status_code,200)

    def test_queue_survives_restart_and_source_scan(self):
        r=upload(self.c,self.h,source='https://x.com/artist',page_url='https://x.com/artist/status/123')
        self.assertEqual(r.status_code,200,r.json)
        token=r.json['token']
        restarted=self.module()
        c=restarted.app.test_client()
        c.post('/api/login',json={'username':'admin','password':'admin'})
        h={'X-CSRF-Token':c.get('/api/me').json['csrf']}
        self.assertEqual(c.get('/api/scrape/pending').json['items'][0]['token'],token)
        result=c.post('/api/scrape/save',json={'token':token,'folder':''},headers=h)
        self.assertEqual(result.status_code,200,result.json)
        restarted.scan('full')
        row=next(iter(restarted.items.values()))
        self.assertEqual(row['source'],'https://x.com/artist/status/123')
        self.assertEqual(row['page_url'],'https://x.com/artist/status/123')
        self.assertFalse(c.get('/api/scrape/pending').json['items'])
        self.assertFalse(list((restarted.DATA_DIR/'imports').glob('*.json')))

    def test_source_is_recovered_from_x_page_url(self):
        r = upload(self.c, self.h, page_url='https://x.com/NS_LinAn/status/2118352554719629633')
        self.assertEqual(r.status_code, 200, r.json)
        token = r.json['token']
        result = self.c.post('/api/scrape/save', json={'token': token, 'folder': ''}, headers=self.h)
        self.assertEqual(result.status_code, 200, result.json)
        self.assertEqual(result.json['item']['source'], 'https://x.com/NS_LinAn/status/2118352554719629633')

    def test_owner_and_package(self):
        upload(self.c,self.h)
        self.c.post('/api/users',json={'username':'reader','password':'readerpass'},headers=self.h)
        other=self.m.app.test_client()
        other.post('/api/login',json={'username':'reader','password':'readerpass'})
        self.assertFalse(other.get('/api/scrape/pending').json['items'])
        archive=zipfile.ZipFile(io.BytesIO(self.c.get('/api/extension/package').data))
        for file in ('manifest.json','background.js','extract.js','options.html','options.js','icon.png'):
            self.assertIn(file,archive.namelist())

    def test_generic_page_source_and_backup(self):
        url='https://example.org/gallery/post?item=42&view=large#image-3'
        r=upload(self.c,self.h,source='https://x.com/old_artist',page_url=url)
        self.assertEqual(r.status_code,200,r.json)
        saved=self.c.post('/api/scrape/save',json={'token':r.json['token'],'folder':''},headers=self.h)
        self.assertEqual(saved.status_code,200,saved.json)
        self.assertEqual(saved.json['item']['source'],url)
        exported=self.c.get('/api/backup/tags').json
        self.assertTrue(any(row.get('source')==url for row in exported['images']))

    def test_page_source_validation(self):
        from scraper import page_source
        for value in ('javascript:alert(1)','data:text/html,test','https://','https://user:pass@example.org','https://example.org/\nfoo','https://example.org/a b'):
            self.assertIsNone(page_source(value))
        self.assertEqual(page_source('http://nas.local/page?q=1#image'),'http://nas.local/page?q=1#image')
