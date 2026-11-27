import unittest,sys
sys.path.insert(0,'/app')
import test_app
class FolderRandom(unittest.TestCase):
 setUp=test_app.GalleryTest.setUp
 tearDown=test_app.GalleryTest.tearDown
 def test_scoped_random_paging_and_search(self):
  m=self.module;m.items={str(i):dict(id=str(i),name=f'{i}.png',path=('a/sub/' if i<75 else 'b/')+f'{i}.png') for i in range(120)}
  h={'X-CSRF-Token':self.csrf}
  def fetch(folders,excluded,q=''):
   return self.client.post('/api/images/folders?sort=random'+q,json={'folders':folders,'exclude':excluded},headers=h).json
  first=fetch(['a','a/sub'],['119','unknown']);self.assertEqual(first['total'],75);self.assertEqual(len(first['items']),50);self.assertEqual(first['remaining'],25)
  ids=[r['id'] for r in first['items']];self.assertTrue(all(r['path'].startswith('a/') for r in first['items']))
  second=fetch(['a'],ids+['119']);self.assertEqual(len(second['items']),25);self.assertEqual(second['remaining'],0);self.assertFalse(set(ids)&{r['id'] for r in second['items']})
  self.assertEqual(fetch(['a'],ids+[r['id'] for r in second['items']])['items'],[])
  self.assertEqual(fetch(['a','b'],[])['total'],120)
  self.assertEqual(fetch([''],[])['total'],120)
  self.assertEqual(fetch(['a'],[],'&q=sub/7')['total'],6)
if __name__=='__main__':unittest.main()
