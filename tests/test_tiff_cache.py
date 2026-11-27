import sys,unittest,io
from unittest.mock import patch
sys.path.insert(0,'/app')
import test_app
from PIL import Image
class TiffCache(unittest.TestCase):
 setUp=test_app.GalleryTest.setUp
 tearDown=test_app.GalleryTest.tearDown
 def test_cached_full_invalidation_and_conditional_request(self):
  path=self.photos/'sample.tiff';Image.new('RGB',(80,120),'red').save(path);m=self.module;m.scan();row=next(r for r in m.items.values() if r['name']=='sample.tiff');url=f"/api/image/{row['id']}/full"
  r=self.client.get(url);etag=r.headers['ETag'];self.assertEqual(Image.open(io.BytesIO(r.data)).size,(80,120));r.close()
  cached=m.THUMBS/(row['version']+'-full.jpg');self.assertTrue(cached.exists())
  with patch.object(m.Image,'open',side_effect=AssertionError('unnecessary decode')):
   r=self.client.get(url);self.assertEqual(r.status_code,200);r.close()
   r=self.client.get(url,headers={'If-None-Match':etag});self.assertEqual(r.status_code,304);r.close()
  m.scan();self.assertTrue(cached.exists())
  Image.new('RGB',(100,140),'blue').save(path);m.scan();self.assertFalse(cached.exists())
  r=self.client.get(url);self.assertEqual(Image.open(io.BytesIO(r.data)).size,(100,140));r.close()
  m.scan('full');self.assertFalse(any(m.THUMBS.glob('*-full.jpg')))
 def test_failed_encode_cleans_temporary_file(self):
  Image.new('RGB',(80,120)).save(self.photos/'sample.tiff');m=self.module;m.scan();row=next(r for r in m.items.values() if r['name']=='sample.tiff')
  def fail(image,fp,*a,**kw):
   from pathlib import Path
   Path(fp).write_bytes(b'partial');raise OSError('disk error')
  with patch.object(Image.Image,'save',fail):self.assertEqual(self.client.get(f"/api/image/{row['id']}/full").status_code,404)
  self.assertEqual(list(m.THUMBS.glob('*.tmp')),[])
if __name__=='__main__':unittest.main()
