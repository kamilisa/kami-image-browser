import importlib.util
import os
import sys
sys.path.insert(0, '/app')
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from PIL import Image


class GalleryTest(unittest.TestCase):
    def test_shared_tags(self):
        self.module.scan()
        identity=next(iter(self.module.items))
        url=f'/api/image/{identity}/tags'
        headers={'X-CSRF-Token':self.csrf}
        self.assertEqual(self.module.app.test_client().get(url).status_code,401)
        self.client.post('/api/users',json={'username':'tagger','password':'taggerpass'},headers=headers)
        reader=self.module.app.test_client();reader.post('/api/login',json={'username':'tagger','password':'taggerpass'})
        rh={'X-CSRF-Token':reader.get('/api/me').json['csrf']}
        for _ in range(2):
            self.assertEqual(reader.post(url,json={'tag':'风景'},headers=rh).status_code,200)
        self.assertEqual(self.client.get(url).json['tags'],['风景'])
        reader.post(url,json={'tag':'夜景'},headers=rh)
        for endpoint in ('/api/images','/api/images/random','/api/images/folders'):
            query='?search_type=tags&q=风景，夜景'
            response=self.client.get(endpoint+query) if endpoint=='/api/images' else self.client.post(endpoint+query,json={'folders':[''],'exclude':[]},headers=headers)
            self.assertEqual(response.json['total'],1)
        self.assertEqual(self.client.get('/api/images?search_type=tags&q=风景,不存在').json['total'],0)
        reader.post(url,json={'tag':'夜景','action':'remove'},headers=rh)
        self.module.scan('full')
        self.assertEqual(self.client.get(url).json['tags'],['风景'])
        rows=self.client.get('/api/images').json['items']
        self.assertEqual(next(r for r in rows if r['id']==identity)['tags'],['风景'])
        self.assertEqual(reader.post(url,json={'tag':' '},headers=rh).status_code,400)
        reader.post(url,json={'tag':'风景','action':'remove'},headers=rh)
        self.assertEqual(self.client.get(url).json['tags'],[])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.photos = root / 'photos'
        self.photos.mkdir()
        (self.photos / 'nested').mkdir()
        Image.new('RGB', (120, 200), 'red').save(self.photos / 'nested' / '中文.jpg')
        Image.new('RGBA', (200, 100), (0, 255, 0, 80)).save(self.photos / 'transparent.png')
        (self.photos / 'broken.jpg').write_text('not an image')
        outside = root / 'private.jpg'
        Image.new('RGB', (10, 10)).save(outside)
        (self.photos / 'link.jpg').symlink_to(outside)
        os.environ['PHOTO_DIR'] = str(self.photos)
        os.environ['DATA_DIR'] = str(root / 'cache')
        spec = importlib.util.spec_from_file_location('gallery', '/app/app.py')
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.client = self.module.app.test_client()
        self.client.post('/api/login', json={'username': 'admin', 'password': 'admin'})
        self.csrf = self.client.get('/api/me').json['csrf']

    def tearDown(self):
        self.temp.cleanup()

    def test_scan_preview_search_and_rescan(self):
        self.module.scan()
        status = self.client.get('/api/status').json
        self.assertEqual(status['total'], 2)
        self.assertEqual(status['skipped'], 2)
        rows = self.client.get('/api/images?limit=1').json
        self.assertEqual(len(rows['items']), 1)
        result = self.client.get('/api/images?q=中文').json
        self.assertEqual(result['total'], 1)
        identity = result['items'][0]['id']
        for kind in ('thumb', 'preview', 'original'):
            response = self.client.get(f'/api/image/{identity}/{kind}')
            self.assertEqual(response.status_code, 200)
            response.close()
        (self.photos / 'nested' / '中文.jpg').unlink()
        self.module.scan()
        self.assertEqual(self.client.get('/api/images').json['total'], 1)
        self.assertEqual(self.client.get(f'/api/image/{identity}/original').status_code, 404)

    def test_path_boundary_and_input_validation(self):
        for path in ('../private.jpg', '/etc/passwd', 'link.jpg'):
            with self.assertRaises(ValueError):
                self.module.safe_path(path)
        self.assertEqual(self.client.post('/api/scan').status_code, 415)
        self.assertEqual(self.client.get('/api/images?offset=no').status_code, 400)
        self.assertEqual(self.client.get('/api/image/unknown/original').status_code, 404)
        self.module.status['running'] = True
        self.assertEqual(self.client.post('/api/scan', json={}, headers={'X-CSRF-Token': self.csrf}).status_code, 409)

    def test_accounts_permissions_and_session_revocation(self):
        anonymous = self.module.app.test_client()
        for path in ('/api/status', '/api/images', '/api/image/no/thumb'):
            self.assertEqual(anonymous.get(path).status_code, 401)
        self.assertEqual(anonymous.get('/').status_code, 302)
        headers = {'X-CSRF-Token': self.csrf}
        self.assertEqual(self.client.post('/api/users', json={'username':'reader','password':'readerpass'}).status_code, 403)
        self.assertEqual(self.client.post('/api/users', json={'username':'reader','password':'readerpass'}, headers=headers).status_code, 201)
        self.assertEqual(self.client.post('/api/settings', json={'scan_mode':'full'},headers=headers).status_code, 200)
        reader = self.module.app.test_client()
        self.assertEqual(reader.post('/api/login',json={'username':'reader','password':'readerpass'}).status_code, 200)
        rh = {'X-CSRF-Token':reader.get('/api/me').json['csrf']}
        self.assertEqual(reader.get('/api/users').status_code,403)
        self.assertEqual(reader.post('/api/settings',json={'scan_mode':'full'},headers=rh).status_code,403)
        self.assertEqual(reader.post('/api/users',json={'username':'hack','password':'password'},headers=rh).status_code,403)
        with patch.object(self.module.threading, 'Thread') as thread:
            self.assertEqual(reader.post('/api/scan',json={'mode':'full'},headers=rh).status_code,202)
            self.assertEqual(thread.call_args.kwargs['args'], ('incremental',))
        self.module.status['running']=False
        with patch.object(self.module.threading, 'Thread') as thread:
            self.client.post('/api/scan',json={},headers=headers)
            self.assertEqual(thread.call_args.kwargs['args'], ('full',))
        self.assertEqual(reader.post('/api/password',json={'current_password':'readerpass','new_password':'newreaderpass'},headers=rh).status_code,200)
        self.assertEqual(self.client.post('/api/password',json={'current_password':'admin','new_password':'newadminpass'},headers=headers).status_code,200)
        self.assertFalse(self.client.get('/api/me').json['default_password'])
        token=reader.get_cookie('gallery_session').value
        reader.post('/api/logout',json={},headers=rh)
        reader.set_cookie('gallery_session',token)
        self.assertEqual(reader.get('/api/images').status_code,401)

    def test_full_scan_reopens_unchanged_images(self):
        (self.photos / 'broken.jpg').unlink()
        (self.photos / 'link.jpg').unlink()
        self.module.scan()
        with patch.object(self.module.Image,'open',wraps=self.module.Image.open) as opened:
            self.module.scan('full')
            self.assertEqual(sum(isinstance(call.args[0], (str, Path)) for call in opened.call_args_list), 2)
        self.assertEqual(self.module.status['reused'],0)

    def test_worker_setting_persistence_and_validation(self):
        self.assertEqual(self.client.get('/api/me').json['scan_workers'],'auto')
        headers={'X-CSRF-Token':self.csrf}
        self.assertEqual(self.client.post('/api/settings',json={'scan_mode':'incremental','scan_workers':'2'},headers=headers).status_code,200)
        self.assertEqual(self.client.get('/api/me').json['effective_workers'],2)
        spec=importlib.util.spec_from_file_location('restored','/app/app.py')
        restored=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(restored)
        self.assertEqual(restored.app.extensions['scan_workers']()['scan_workers'],'2')
        self.assertEqual(self.client.post('/api/settings',json={'scan_mode':'incremental','scan_workers':'99'},headers=headers).status_code,400)
        self.module.scan()
        self.assertEqual(self.module.status['workers'],2)

    def test_random_pages_and_sorting(self):
        self.module.items={str(i):dict(id=str(i),name=f'{i:03}.jpg',path=f'{i:03}.jpg',size=i,scanned_at=i) for i in range(123)}
        headers={'X-CSRF-Token':self.csrf}
        seen=[]
        for expected in (50,50,23,0):
            data=self.client.post('/api/images/random',json={'exclude':seen},headers=headers).json
            ids=[row['id'] for row in data['items']]
            self.assertEqual(len(ids),expected)
            self.assertFalse(set(ids)&set(seen))
            seen.extend(ids)
            self.assertEqual(data['total'],123)
            self.assertEqual(data['remaining'],123-len(seen))
        self.assertEqual(len(set(seen)),123)
        for sort in ('size','date'):
            self.assertEqual(self.client.get('/api/images?sort='+sort).json['items'][0]['id'],'122')
        self.assertEqual(self.client.get('/api/images?sort=name').json['items'][0]['id'],'0')
        result=self.client.post('/api/images/random?q=001',json={},headers=headers).json
        self.assertEqual(result['total'],1)

    def test_folder_selection(self):
        self.module.items={str(i):dict(id=str(i),name='a.jpg',path=p,size=i) for i,p in enumerate(['one/a.jpg','one/sub/a.jpg','one-other/a.jpg','two/a.jpg','root.jpg'])}
        (self.photos/'empty').mkdir()
        tree=self.client.get('/api/folders').json['folders']
        counts={r['path']:r['count'] for r in tree}
        self.assertEqual(counts['one'],2)
        self.assertEqual(counts['empty'],0)
        headers={'X-CSRF-Token':self.csrf}
        data=self.client.post('/api/images/folders',json={'folders':['one','one/sub','two']},headers=headers).json
        self.assertEqual(data['total'],3)
        self.assertEqual(len({r['id'] for r in data['items']}),3)
        data=self.client.post('/api/images/folders?limit=1&offset=1&sort=size',json={'folders':['one']},headers=headers).json
        self.assertEqual(data['items'][0]['id'],'0')
        self.assertEqual(self.client.post('/api/images/folders',json={'folders':['../']},headers=headers).status_code,400)

    def test_site_title(self):
        anonymous=self.module.app.test_client()
        self.assertEqual(anonymous.get('/api/site').json['title'],'掌中世界')
        self.assertEqual(anonymous.post('/api/site',json={'title':'test'}).status_code,401)
        headers={'X-CSRF-Token':self.csrf}
        self.assertEqual(self.client.post('/api/site',json={'title':' '},headers=headers).status_code,400)
        self.assertEqual(self.client.post('/api/site',json={'title':'我的图库'},headers=headers).status_code,200)
        self.assertEqual(anonymous.get('/api/site').json['title'],'我的图库')
        self.client.post('/api/users',json={'username':'reader','password':'readerpass'},headers=headers)
        anonymous.post('/api/login',json={'username':'reader','password':'readerpass'})
        rh={'X-CSRF-Token':anonymous.get('/api/me').json['csrf']}
        self.assertEqual(anonymous.post('/api/site',json={'title':'no'},headers=rh).status_code,403)
        spec=importlib.util.spec_from_file_location('reloaded','/app/app.py')
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        self.assertEqual(mod.app.test_client().get('/api/site').json['title'],'我的图库')
        self.assertEqual(self.client.post('/api/site',json={'title':'我的图库','motto':'记录每一天'},headers=headers).status_code,200)
        self.assertEqual(mod.app.test_client().get('/api/site').json['motto'],'记录每一天')
        self.assertEqual(self.client.post('/api/site',json={'title':'我的图库','motto':'x'*161},headers=headers).status_code,400)
        self.client.post('/api/site',json={'title':'我的图库','motto':''},headers=headers)
        self.assertEqual(mod.app.test_client().get('/api/site').json['motto'],'')

    def test_trash_restore_purge_and_permissions(self):
        self.module.scan()
        row=next(iter(self.module.items.values()))
        source=self.photos/row['path']
        headers={'X-CSRF-Token':self.csrf}
        self.assertEqual(self.client.post(f"/api/image/{row['id']}/trash",json={}).status_code,403)
        self.assertEqual(self.client.post(f"/api/image/{row['id']}/trash",json={},headers=headers).status_code,200)
        self.assertFalse(source.exists())
        key=self.client.get('/api/trash').json['items'][0]['trash_id']
        preview=self.client.get(f'/api/trash/{key}/preview')
        self.assertEqual(preview.status_code,200);preview.close()
        self.module.scan()
        self.assertEqual(len(self.module.items),1)
        self.client.post('/api/users',json={'username':'reader','password':'readerpass'},headers=headers)
        reader=self.module.app.test_client();reader.post('/api/login',json={'username':'reader','password':'readerpass'})
        rh={'X-CSRF-Token':reader.get('/api/me').json['csrf']}
        for path in ('/api/trash',f'/api/trash/{key}/preview'):
            self.assertEqual(reader.get(path).status_code,403)
        self.assertEqual(reader.post(f'/api/trash/{key}/purge',json={'confirm':key},headers=rh).status_code,403)
        self.assertEqual(reader.post(f"/api/image/{row['id']}/trash",json={},headers=rh).status_code,403)
        source.write_text('collision')
        self.assertEqual(self.client.post(f'/api/trash/{key}/restore',json={},headers=headers).status_code,409)
        source.unlink()
        self.assertEqual(self.client.post(f'/api/trash/{key}/restore',json={},headers=headers).status_code,200)
        self.assertTrue(source.exists())
        self.module.scan()
        self.client.post(f"/api/image/{row['id']}/trash",json={},headers=headers)
        key=self.client.get('/api/trash').json['items'][0]['trash_id']
        self.assertEqual(self.client.post(f'/api/trash/{key}/purge',json={},headers=headers).status_code,400)
        self.assertEqual(self.client.post(f'/api/trash/{key}/purge',json={'confirm':key},headers=headers).status_code,200)
        self.assertEqual(self.client.get('/api/trash').json['items'],[])

    def test_trash_readonly_error_preserves_index(self):
        self.module.scan()
        row=next(iter(self.module.items.values()))
        with patch.object(Path,'rename',side_effect=PermissionError('readonly')):
            response=self.client.post(f"/api/image/{row['id']}/trash",json={},headers={'X-CSRF-Token':self.csrf})
        self.assertEqual(response.status_code,409)
        self.assertTrue((self.photos/row['path']).exists())
        self.assertIn(row['id'],self.module.items)

    def test_incremental_scan_after_restart(self):
        (self.photos / 'broken.jpg').unlink()
        (self.photos / 'link.jpg').unlink()
        self.module.scan()
        # Reload the module to verify reuse comes from the saved 1.0-compatible index.
        spec = importlib.util.spec_from_file_location('reloaded', '/app/app.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with patch.object(module.Image, 'open', side_effect=AssertionError('Unchanged image decoded')):
            module.scan()
        self.assertIsNone(module.status['error'])
        self.assertEqual(module.status['reused'], 2)
        self.assertEqual(module.status['added'], 0)
        Image.new('RGB', (300, 400)).save(self.photos / 'transparent.png')
        Image.new('RGB', (50, 60)).save(self.photos / 'new.jpg')
        original_open = module.Image.open
        with patch.object(module.Image, 'open', wraps=original_open) as opened:
            module.scan()
            self.assertEqual(sum(isinstance(call.args[0], (str, Path)) for call in opened.call_args_list), 2)
        self.assertEqual(module.status['added'], 1)
        self.assertEqual(module.status['updated'], 1)
        self.assertEqual(module.status['reused'], 1)
        (self.photos / 'new.jpg').unlink()
        module.scan()
        self.assertEqual(module.status['removed'], 1)
        self.assertEqual(module.status['reused'], 2)


if __name__ == '__main__':
    unittest.main()
