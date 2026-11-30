import json
import sqlite3
import unittest
import uuid
from unittest.mock import patch
from pathlib import Path
import test_extension


class TrashRetentionTest(unittest.TestCase):
    setUp = test_extension.ExtensionTest.setUp
    tearDown = test_extension.ExtensionTest.tearDown
    module = test_extension.ExtensionTest.module
    now = 2_000_000_000

    def entry(self, age, identity=None, path=None):
        identity = identity or uuid.uuid4().hex
        entry = self.m.PHOTO_DIR/'.gallery-trash'/uuid.uuid4().hex
        entry.mkdir(parents=True)
        row = dict(id=identity, path=path or identity+'.png', name='test.png', deleted_at=self.now-age*86400)
        (entry/'meta.json').write_text(json.dumps(row),encoding='utf-8')
        (entry/'image').write_bytes(b'test')
        with sqlite3.connect(self.m.TAG_DB) as con:
            con.execute('INSERT OR IGNORE INTO tags VALUES (?,?,?)',(identity,'keep','keep'))
        return entry,row

    def tags(self, identity):
        with sqlite3.connect(self.m.TAG_DB) as con:
            return con.execute('SELECT tag FROM tags WHERE image_id=?',(identity,)).fetchall()

    def cleanup(self):
        with self.m.app.app_context():
            return self.m.cleanup_expired_trash(self.now)

    def test_default_boundary_scan_pause_and_orphan_tags(self):
        self.assertEqual(self.c.get('/api/trash/settings').json,{'days':90})
        expired,row=self.entry(91)
        boundary,_=self.entry(90)
        recent,_=self.entry(89)
        self.m.status['running']=True
        self.assertEqual(self.cleanup(),0)
        self.assertTrue(expired.exists())
        self.m.status['running']=False
        self.assertEqual(self.cleanup(),1)
        self.assertFalse(expired.exists())
        self.assertTrue(boundary.exists() and recent.exists())
        self.assertEqual(self.tags(row['id']),[])

    def test_settings_permissions_validation_persistence_and_shorter_period(self):
        self.assertEqual(self.m.app.test_client().get('/api/trash/settings').status_code,401)
        self.c.post('/api/users',json={'username':'other','password':'otherpass'},headers=self.h)
        other=self.m.app.test_client();other.post('/api/login',json={'username':'other','password':'otherpass'})
        h={'X-CSRF-Token':other.get('/api/me').json['csrf']}
        self.assertEqual(other.get('/api/trash/settings').status_code,403)
        self.assertEqual(other.post('/api/trash/settings',json={'days':7},headers=h).status_code,403)
        self.assertEqual(self.c.post('/api/trash/settings',json={'days':7}).status_code,403)
        for days in [0,-1,36501,1.5,True,'7',None]:
            self.assertEqual(self.c.post('/api/trash/settings',json={'days':days},headers=self.h).status_code,400)
        old,_=self.entry(10)
        self.assertEqual(self.cleanup(),0)
        self.assertEqual(self.c.post('/api/trash/settings',json={'days':7},headers=self.h).json,{'days':7})
        self.m=self.module()
        self.assertEqual(self.m.app.extensions['trash_retention_days'](),7)
        self.assertEqual(self.cleanup(),1)
        self.assertFalse(old.exists())

    def test_preserve_tags_for_live_paths_and_other_trash_copies(self):
        first,row=self.entry(91)
        retained,_=self.entry(1,identity=row['id'],path=row['path'])
        self.assertEqual(self.cleanup(),1)
        self.assertTrue(self.tags(row['id']))
        restored=self.m.PHOTO_DIR/row['path'];restored.write_bytes(b'restored')
        meta=json.loads((retained/'meta.json').read_text());meta['deleted_at']=self.now-100*86400
        (retained/'meta.json').write_text(json.dumps(meta))
        self.assertEqual(self.cleanup(),1)
        self.assertTrue(self.tags(row['id']))
        self.assertEqual(restored.read_bytes(),b'restored')

    def test_invalid_timestamps_paths_symlinks_and_io_errors_are_skipped(self):
        for stamp in [None,'old',float('nan'),float('inf'),0]:
            entry,row=self.entry(100);row['deleted_at']=stamp
            (entry/'meta.json').write_text(json.dumps(row))
        unsafe,_=self.entry(100,path='../outside.png')
        broken,_=self.entry(100);(broken/'meta.json').write_text('{')
        linked,_=self.entry(100);(linked/'image').unlink()
        external=Path(self.tmp.name)/'external';external.write_bytes(b'untouched')
        (linked/'image').symlink_to(external)
        failing,_=self.entry(100)
        valid,_=self.entry(100)
        original=Path.unlink
        def fail(path,*args,**kwargs):
            if path==failing/'image':raise OSError('denied')
            return original(path,*args,**kwargs)
        with patch.object(Path,'unlink',fail),self.assertLogs(level='ERROR'):
            self.assertEqual(self.cleanup(),1)
        self.assertFalse(valid.exists())
        self.assertTrue(failing.exists() and unsafe.exists() and broken.exists() and linked.exists())
        self.assertEqual(external.read_bytes(),b'untouched')
