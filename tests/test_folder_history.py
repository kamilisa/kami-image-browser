import unittest
import sqlite3
import test_extension

class FolderHistory(unittest.TestCase):
    setUp=test_extension.ExtensionTest.setUp
    tearDown=test_extension.ExtensionTest.tearDown
    module=test_extension.ExtensionTest.module

    def test_scopes_are_independent_validated_and_persistent(self):
        (self.m.PHOTO_DIR/'a').mkdir()
        url='/api/preferences/folders'
        direct={'path':'a','scope':'direct'}
        recursive={'path':'a','scope':'recursive'}
        for entries in [[direct,direct],[recursive],[direct]]:
            self.assertEqual(self.c.post(url,json={'entries':entries},headers=self.h).status_code,200)
        for entry in [{'path':'a','scope':'bad'},{'path':'a','scope':[]},{'path':'a'},None]:
            self.assertEqual(self.c.post(url,json={'entries':[direct,entry]},headers=self.h).status_code,400)
        restarted=self.module();client=restarted.app.test_client()
        client.post('/api/login',json={'username':'admin','password':'admin'})
        items=client.get(url).json['items']
        self.assertEqual([(item['scope'],item['visits']) for item in items],[('direct',2),('recursive',1)])

    def test_legacy_history_migrates_without_changing_scope_or_counts(self):
        (self.m.PHOTO_DIR/'a').mkdir()
        from pathlib import Path
        with sqlite3.connect(Path(self.tmp.name)/'data'/'accounts.sqlite3') as con:
            con.execute('DROP TABLE folder_visits')
            con.execute('CREATE TABLE folder_visits (user_id INTEGER NOT NULL,path TEXT NOT NULL,visits INTEGER NOT NULL,last_visit REAL NOT NULL,PRIMARY KEY(user_id,path))')
            user_id=con.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
            con.execute('INSERT INTO folder_visits VALUES (?,?,?,?)',(user_id,'a',7,123.5))
        for _ in range(2):
            restarted=self.module();client=restarted.app.test_client()
            client.post('/api/login',json={'username':'admin','password':'admin'})
            self.assertEqual(client.get('/api/preferences/folders').json['items'],[{'path':'a','scope':'recursive','visits':7,'last_visit':123.5}])

    def test_ranking_limit_isolation_and_deleted_paths(self):
        for path in ['a','b','c','d','e']:(self.m.PHOTO_DIR/path).mkdir()
        url='/api/preferences/folders'
        self.assertEqual(self.c.get(url).json['items'],[])
        for path in ['a','b','c','d','e','a','a','c']:
            self.assertEqual(self.c.post(url,json={'paths':[path,path]},headers=self.h).status_code,200)
        items=self.c.get(url).json['items'];self.assertEqual(len(items),4)
        self.assertEqual(items[0]['path'],'a');self.assertEqual(items[0]['visits'],3);self.assertEqual(items[1]['path'],'c')
        (self.m.PHOTO_DIR/'a').rmdir();self.assertNotIn('a',[item['path'] for item in self.c.get(url).json['items']])
        self.c.post('/api/users',json={'username':'other','password':'otherpass'},headers=self.h)
        other=self.m.app.test_client();other.post('/api/login',json={'username':'other','password':'otherpass'})
        self.assertEqual(other.get(url).json['items'],[])
        self.assertEqual(self.m.app.test_client().get(url).status_code,401)
        self.assertEqual(self.c.post(url,json={'paths':['b']}).status_code,403)

    def test_invalid_paths_are_atomic_and_symlinks_excluded(self):
        url='/api/preferences/folders';(self.m.PHOTO_DIR/'good').mkdir();(self.m.PHOTO_DIR/'link').symlink_to(self.m.PHOTO_DIR/'good',target_is_directory=True)
        for paths in [[],['missing'],['../'],['/etc'],['good/../good'],['good//'],['@cache'],['.gallery-trash'],['link'],['good',None],['good','missing']]:
            self.assertEqual(self.c.post(url,json={'paths':paths},headers=self.h).status_code,400)
        self.assertEqual(self.c.get(url).json['items'],[])
        self.assertEqual(self.c.post(url,json={'paths':['']},headers=self.h).status_code,200)
        self.m=self.module();self.assertEqual(self.c.get(url).json['items'][0]['path'],'')
