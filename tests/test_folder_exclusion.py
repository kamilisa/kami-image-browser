import unittest,sys
sys.path.insert(0,'/app')
import test_app
class FolderExclusion(unittest.TestCase):
 setUp=test_app.GalleryTest.setUp
 tearDown=test_app.GalleryTest.tearDown
 def test_scope_sort_random_paging(self):
  m=self.module;m.items={str(i):dict(id=str(i),name=f'{i}.png',path=('A/B/' if i<20 else 'A/BB/' if i<95 else 'C/')+f'{i}.png',size=i,scanned_at=i) for i in range(120)}
  def fetch(sort='date',excluded=None,ids=None):return self.client.post('/api/images/folders?sort='+sort,json={'folders':['A'],'excluded_folders':['A/B'] if excluded is None else excluded,'exclude':ids or []},headers={'X-CSRF-Token':self.csrf})
  for sort in ('date','name','size'):
   r=fetch(sort).json;self.assertEqual(r['total'],75);self.assertTrue(all(i['path'].startswith('A/BB/') for i in r['items']))
  first=fetch('random').json;self.assertEqual(first['remaining'],25);ids=[r['id'] for r in first['items']]
  second=fetch('random',ids=ids+['0','119']).json;self.assertEqual(second['remaining'],0);self.assertEqual(len(second['items']),25);self.assertFalse(set(ids)&{i['id'] for i in second['items']})
  self.assertEqual(fetch(excluded=['']).json['total'],0)
  for value in (['../x'],['@eaDir'],'A/B',[None]):self.assertEqual(fetch(excluded=value).status_code,400)
if __name__=='__main__':unittest.main()
