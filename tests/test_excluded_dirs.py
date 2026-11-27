import unittest,sys,json,importlib.util
sys.path.insert(0,'/app')
import test_app
from PIL import Image
class ExcludedDirectories(unittest.TestCase):
 setUp=test_app.GalleryTest.setUp
 tearDown=test_app.GalleryTest.tearDown
 def test_scan_and_folder_filters(self):
  for folder in ('@eaDir','nested/@recycle','nested/@custom/deep'):
   p=self.photos/folder;p.mkdir(parents=True);Image.new('RGB',(20,30)).save(p/'hidden.png')
  Image.new('RGB',(20,30)).save(self.photos/'@allowed.png')
  self.module.scan();self.assertEqual(len(self.module.items),3)
  paths=[f['path'] for f in self.client.get('/api/folders').json['folders']];self.assertFalse(any('@' in p for p in paths))
  for folder in ('@eaDir','nested/@recycle'):
   self.assertEqual(self.client.post('/api/images/folders?sort=random',json={'folders':[folder]},headers={'X-CSRF-Token':self.csrf}).status_code,400)
   with self.assertRaises(ValueError):self.module.safe_path(folder+'/hidden.png')
  self.assertTrue((self.photos/'@eaDir/hidden.png').exists())
 def test_old_index_filtered_and_persisted(self):
  self.module.scan();rows=list(self.module.items.values());rows.append(dict(rows[0],id='old-hidden',path='nested/@eaDir/hidden.png'))
  self.module.INDEX.write_text(json.dumps(rows))
  spec=importlib.util.spec_from_file_location('reload_gallery','/app/app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
  self.assertNotIn('old-hidden',m.items);self.assertTrue(m.index_needs_cleanup)
  m.scan();self.assertFalse(m.index_needs_cleanup);self.assertNotIn('old-hidden',{r['id'] for r in json.loads(m.INDEX.read_text())})
if __name__=='__main__':unittest.main()
