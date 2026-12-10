import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch
import test_batch


class SaveFolders(unittest.TestCase):
    setUp = test_batch.BatchTest.setUp
    tearDown = test_batch.BatchTest.tearDown
    stage = test_batch.BatchTest.stage

    def save(self, folder, count=1):
        tokens = [self.stage() for _ in range(count)]
        checks = self.c.post('/api/scrape/check',json={'tokens':tokens},headers=self.h).json
        return self.c.post('/api/scrape/save-batch',json={'tokens':tokens,'folder':folder,
            'confirmations':{r['token']:r['signature'] for r in checks['results']}},headers=self.h)

    def test_ranking_root_isolation_and_invalid_paths(self):
        url='/api/preferences/save-folders'
        self.assertEqual(self.m.app.test_client().get(url).status_code,401)
        self.assertEqual(self.c.get(url).json['items'],[])
        for path in ['a','b','c','d','e']:(self.photos/path).mkdir()
        for path in ['a','b','c','d','e','a','a']:
            self.assertIn('item',self.save(path).json['results'][0])
        items=self.c.get(url).json['items']
        self.assertEqual(len(items),4);self.assertEqual(items[0]['path'],'a');self.assertEqual(items[0]['saves'],3)
        import importlib.util
        spec=importlib.util.spec_from_file_location('save_history_restart','/app/app.py')
        restarted=importlib.util.module_from_spec(spec);spec.loader.exec_module(restarted)
        client=restarted.app.test_client();client.post('/api/login',json={'username':'admin','password':'admin'})
        self.assertEqual(client.get(url).json['items'],items)
        self.assertEqual(self.c.get('/api/preferences/folders').json['items'],[])
        # The root directory has an empty relative path, not ".".
        self.assertIn('item',self.save('',4).json['results'][0])
        self.assertEqual(self.c.get(url).json['items'][0]['path'],'')
        self.c.post('/api/users',json={'username':'other','password':'otherpass'},headers=self.h)
        client=self.m.app.test_client();client.post('/api/login',json={'username':'other','password':'otherpass'})
        self.assertEqual(client.get(url).json['items'],[])
        # Stale, unsafe and symlink records are removed on read.
        (self.photos/'link').symlink_to(self.photos/'a',target_is_directory=True)
        import os
        with sqlite3.connect(Path(os.environ['DATA_DIR'])/'accounts.sqlite3') as con:
            uid=con.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
            for path in ['missing','../bad','link']:
                con.execute('INSERT INTO save_folders VALUES(?,?,100,1)',(uid,path))
        self.assertNotIn('link',[r['path'] for r in self.c.get(url).json['items']])
        with sqlite3.connect(Path(os.environ['DATA_DIR'])/'accounts.sqlite3') as con:
            self.assertEqual(con.execute("SELECT count(*) FROM save_folders WHERE path IN ('missing','../bad','link')").fetchone()[0],0)

    def test_failed_save_not_counted_and_history_failure_does_not_fail_save(self):
        original=Path.replace
        def fail(path,target):
            if path.name=='index.import.tmp':raise OSError('test')
            return original(path,target)
        with patch.object(Path,'replace',fail):
            self.assertIn('error',self.save('').json['results'][0])
        self.assertEqual(self.c.get('/api/preferences/save-folders').json['items'],[])
        with self.assertLogs(level='ERROR'):
            with patch.dict(self.m.app.extensions,{'record_save_folder':lambda *args: (_ for _ in ()).throw(sqlite3.OperationalError('test'))}):
                self.assertIn('item',self.save('').json['results'][0])
        self.assertEqual(self.c.get('/api/preferences/save-folders').json['items'],[])

    def test_partial_save_counts_only_committed_images(self):
        import scraper
        original=scraper.shutil.copyfileobj;calls=0
        def copy(source,target):
            nonlocal calls
            calls+=1
            if calls==1:raise OSError('test')
            return original(source,target)
        with patch('scraper.shutil.copyfileobj',side_effect=copy):
            results=self.save('',2).json['results']
        self.assertIn('error',results[0]);self.assertIn('item',results[1])
        self.assertEqual(self.c.get('/api/preferences/save-folders').json['items'][0]['saves'],1)
