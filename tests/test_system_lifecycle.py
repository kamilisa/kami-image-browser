import unittest
import test_extension
from upload_helper import upload

class SystemLifecycle(unittest.TestCase):
    setUp=test_extension.ExtensionTest.setUp
    tearDown=test_extension.ExtensionTest.tearDown
    module=test_extension.ExtensionTest.module

    def test_upload_move_restart_trash_restore_backup_purge(self):
        source='https://example.org/post?image=1#view'
        token=upload(self.c,self.h,page_url=source).json['token']
        result=self.c.post('/api/scrape/save',json={'token':token,'folder':''},headers=self.h)
        self.assertEqual(result.status_code,200,result.json)
        row=result.json['item']
        self.c.post('/api/image/'+row['id']+'/tags',json={'tag':'system-test'},headers=self.h)
        (self.m.PHOTO_DIR/'dest').mkdir()
        result=self.c.post('/api/image/'+row['id']+'/move',json={'folder':'dest','version':row['version']},headers=self.h)
        self.assertEqual(result.status_code,200,result.json)
        moved=result.json['item'];self.assertNotEqual(moved['id'],row['id'])
        # Recreate the app against the same files, as a process restart would.
        self.m=self.module();self.c=self.m.app.test_client()
        self.c.post('/api/login',json={'username':'admin','password':'admin'})
        self.h={'X-CSRF-Token':self.c.get('/api/me').json['csrf']}
        self.m.scan('full')
        backup=self.c.get('/api/backup/tags').json
        record=next(r for r in backup['images'] if r['image_id']==moved['id'])
        self.assertEqual(record['source'],source);self.assertEqual(record['tags'],['system-test'])
        self.assertFalse(any(r['image_id']==row['id'] for r in backup['images']))
        result=self.c.post('/api/image/'+moved['id']+'/trash',json={},headers=self.h)
        self.assertEqual(result.status_code,200,result.json)
        trash=self.c.get('/api/trash').json['items'][0]
        restored=self.c.post('/api/trash/'+trash['trash_id']+'/restore',json={},headers=self.h)
        self.assertEqual(restored.status_code,200,restored.json)
        self.m.scan('full')
        imported=self.c.post('/api/backup/tags',json=backup,headers=self.h)
        self.assertEqual(imported.status_code,200,imported.json)
        self.assertEqual(self.m.items[moved['id']]['source'],source)
        self.assertEqual(self.c.get('/api/image/'+moved['id']+'/tags').json['tags'],['system-test'])
        self.c.post('/api/image/'+moved['id']+'/trash',json={},headers=self.h)
        trash=self.c.get('/api/trash').json['items'][0]
        result=self.c.post('/api/trash/'+trash['trash_id']+'/purge',json={'confirm':trash['trash_id']},headers=self.h)
        self.assertEqual(result.status_code,200,result.json)
        self.assertFalse(self.c.get('/api/backup/tags').json['images'])
