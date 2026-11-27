import sys,unittest,tempfile,os,importlib.util,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,'/app')
from PIL import Image
class BatchTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.photos=self.root/'photos';self.photos.mkdir();os.environ['PHOTO_DIR']=str(self.photos);os.environ['DATA_DIR']=str(self.root/'data')
  spec=importlib.util.spec_from_file_location('batchapp','/app/app.py');self.m=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.m)
  self.c=self.m.app.test_client();self.c.post('/api/login',json={'username':'admin','password':'admin'});self.h={'X-CSRF-Token':self.c.get('/api/me').json['csrf']}
 def tearDown(self):self.tmp.cleanup()
 def stage(self):
  def fake(url,path):Image.new('RGB',(20,30)).save(path,format='PNG');return url
  with patch('scraper.download',side_effect=fake):return self.c.post('/api/scrape/download',json={'url':'https://example.com/same.png'},headers=self.h).json['token']
 def save(self,tokens):
  confirmations={}
  for token in tokens:
   check=self.c.post('/api/scrape/check',json={'tokens':[token]},headers=self.h)
   if check.status_code==200:confirmations[token]=check.json['results'][0]['signature']
  return self.c.post('/api/scrape/save-batch',json={'tokens':tokens,'folder':'','confirmations':confirmations},headers=self.h)
 def test_partial_collision_one_commit(self):
  tokens=[self.stage(),self.stage()];original=Path.write_text;writes=[]
  def write(path,*args,**kwargs):
   if path.name=='index.import.tmp':writes.append(path)
   return original(path,*args,**kwargs)
  with patch.object(Path,'write_text',write):r=self.save(tokens+['expired']).json
  self.assertEqual(len(writes),1);self.assertEqual(len(self.m.items),2);self.assertEqual(r['results'][2]['status'],404)
  self.assertNotEqual(r['results'][0]['item']['path'],r['results'][1]['item']['path']);self.assertEqual(len(json.loads(self.m.INDEX.read_text())),2)
 def test_commit_failure_rolls_back_and_retry(self):
  tokens=[self.stage(),self.stage()];original=Path.replace
  def fail(path,target):
   if path.name=='index.import.tmp':raise OSError('disk failure')
   return original(path,target)
  with patch.object(Path,'replace',fail):r=self.save(tokens).json
  self.assertTrue(all('error' in v for v in r['results']));self.assertEqual(list(self.photos.iterdir()),[]);self.assertEqual(self.m.items,{})
  self.assertTrue(all('item' in v for v in self.save(tokens).json['results']))
 def test_copy_failure_partial_success(self):
  import scraper
  tokens=[self.stage(),self.stage()];original=scraper.shutil.copyfileobj;calls=0
  def copy(source,target):
   nonlocal calls
   calls+=1
   if calls==1:target.write(b'partial');raise OSError('copy failed')
   return original(source,target)
  with patch('scraper.shutil.copyfileobj',side_effect=copy):r=self.save(tokens).json
  self.assertIn('error',r['results'][0]);self.assertIn('item',r['results'][1]);self.assertEqual(len(list(self.photos.iterdir())),1)
  self.assertIn('item',self.save(tokens[:1]).json['results'][0])
 def test_validation_and_scan(self):
  token=self.stage();self.assertEqual(self.save([token,token]).status_code,400);self.assertEqual(self.save([]).status_code,400)
  self.m.status['running']=True;self.assertEqual(self.save([token]).status_code,409)
if __name__=='__main__':unittest.main()
