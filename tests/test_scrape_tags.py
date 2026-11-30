import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch
import test_batch


class ScrapeTagsTest(unittest.TestCase):
    setUp=test_batch.BatchTest.setUp
    tearDown=test_batch.BatchTest.tearDown
    stage=test_batch.BatchTest.stage

    def save(self,tokens,tags):
        checks=self.c.post('/api/scrape/check',json={'tokens':tokens},headers=self.h).json
        return self.c.post('/api/scrape/save-batch',json={'tokens':tokens,'folder':'',
            'tags':tags,'confirmations':{r['token']:r['signature'] for r in checks['results']}},headers=self.h)

    def all_tags(self):
        with sqlite3.connect(self.m.TAG_DB) as con:
            return con.execute('SELECT image_id,tag,tag_key FROM tags ORDER BY tag').fetchall()

    def test_per_image_tags_persist_and_popular_endpoint(self):
        self.assertEqual(self.m.app.test_client().get('/api/tags/popular').status_code,401)
        self.assertEqual(self.c.get('/api/tags/popular').json,{'items':[]})
        a,b=self.stage(),self.stage()
        results=self.save([a,b],{a:[' 风景 ','风景','Sunny'],b:['人物']}).json['results']
        for row,expected in zip(results,[['Sunny','风景'],['人物']]):
            result=self.c.get('/api/image/'+row['item']['id']+'/tags').json
            self.assertEqual(result['tags'],expected)
        self.assertEqual(len(self.all_tags()),3)
        self.assertEqual({r['tag'] for r in self.c.get('/api/tags/popular').json['items']},{'风景','Sunny','人物'})

    def test_index_failure_rolls_back_tags_and_files_then_retry(self):
        token=self.stage();original=Path.replace
        def fail(path,target):
            if path.name=='index.import.tmp':raise OSError('index failure')
            return original(path,target)
        with patch.object(Path,'replace',fail):
            self.assertIn('error',self.save([token],{token:['tag']}).json['results'][0])
        self.assertEqual(self.all_tags(),[])
        self.assertEqual(list(self.photos.iterdir()),[])
        self.assertIn('item',self.save([token],{token:['tag']}).json['results'][0])
        self.assertEqual(len(self.all_tags()),1)

    def test_tag_database_failure_preserves_pending_and_index(self):
        token=self.stage()
        with sqlite3.connect(self.m.TAG_DB) as con:
            con.execute("CREATE TRIGGER reject_tag BEFORE INSERT ON tags BEGIN SELECT RAISE(ABORT,'blocked'); END")
        self.assertIn('error',self.save([token],{token:['tag']}).json['results'][0])
        self.assertEqual(list(self.photos.iterdir()),[])
        self.assertFalse(self.m.INDEX.exists())
        with sqlite3.connect(self.m.TAG_DB) as con:con.execute('DROP TRIGGER reject_tag')
        self.assertIn('item',self.save([token],{token:['tag']}).json['results'][0])

    def test_partial_copy_failure_only_tags_successful_image(self):
        import scraper
        a,b=self.stage(),self.stage();original=scraper.shutil.copyfileobj;calls=0
        def copy(source,target):
            nonlocal calls
            calls+=1
            if calls==1:raise OSError('copy failed')
            return original(source,target)
        with patch('scraper.shutil.copyfileobj',side_effect=copy):
            results=self.save([a,b],{a:['first'],b:['second']}).json['results']
        self.assertIn('error',results[0]);self.assertIn('item',results[1])
        self.assertEqual([r[1] for r in self.all_tags()],['second'])

    def test_tag_commit_failure_restores_previous_index(self):
        initial=self.stage();self.save([initial],{})
        before=self.m.INDEX.read_bytes();old_items=dict(self.m.items)
        token=self.stage();original=sqlite3.connect
        class FailingCommit:
            def __init__(self,con):self.con=con
            def __getattr__(self,name):return getattr(self.con,name)
            def commit(self):raise sqlite3.OperationalError('commit failed')
        def connect(database,*args,**kwargs):
            con=original(database,*args,**kwargs)
            return FailingCommit(con) if Path(database)==self.m.TAG_DB else con
        with patch('scraper.sqlite3.connect',side_effect=connect):
            self.assertIn('error',self.save([token],{token:['retry']}).json['results'][0])
        self.assertEqual(self.m.INDEX.read_bytes(),before)
        self.assertEqual(self.m.items,old_items)
        self.assertEqual(self.all_tags(),[])

    def test_invalid_tags_and_foreign_owner(self):
        token=self.stage()
        for tags in [[],{token:'tag'},{token:['']},{token:['x'*41]},{token:['x']*21},{'other':['tag']},{token:[None]}]:
            self.assertEqual(self.save([token],tags).status_code,400)
        self.assertEqual(self.all_tags(),[])
        self.c.post('/api/users',json={'username':'other','password':'otherpass'},headers=self.h)
        other=self.m.app.test_client();other.post('/api/login',json={'username':'other','password':'otherpass'})
        h={'X-CSRF-Token':other.get('/api/me').json['csrf']}
        r=other.post('/api/scrape/save-batch',json={'tokens':[token],'folder':'','tags':{token:['forbidden']}},headers=h)
        self.assertEqual(r.json['results'][0]['status'],404)
        self.assertEqual(self.all_tags(),[])
