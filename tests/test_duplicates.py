from upload_helper import upload
import unittest,sys,tempfile,os,importlib.util,shutil,time,json,threading
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
sys.path.insert(0,'/app')
from duplicates import fingerprint,similarity,Paused

class DuplicateTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.photos=self.root/'photos';self.photos.mkdir();os.environ['PHOTO_DIR']=str(self.photos);os.environ['DATA_DIR']=str(self.root/'data')
  spec=importlib.util.spec_from_file_location('dedup_app','/app/app.py');self.m=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.m);self.service=self.m.app.extensions['duplicates']
  self.c=self.m.app.test_client();self.c.post('/api/login',json={'username':'admin','password':'admin'});self.h={'X-CSRF-Token':self.c.get('/api/me').json['csrf']}
 def tearDown(self):self.tmp.cleanup()
 def fixture(self):
  image=Image.new('RGB',(600,900),'#9ab3b9');draw=ImageDraw.Draw(image)
  for i in range(15):draw.ellipse((i*21,i*32,i*21+180,i*32+100),fill=(i*15,220-i*10,60+i*6))
  image.save(self.photos/'original.png');shutil.copyfile(self.photos/'original.png',self.photos/'copy.png');image.resize((300,450),Image.Resampling.LANCZOS).save(self.photos/'small.jpg',quality=92)
  Image.new('RGB',(200,400),'red').save(self.photos/'different.png')
 def run_index(self):self.m.scan();self.service.run_once()
 def pairs(self,client=None):return (client or self.c).get('/api/duplicates').json
 def stage(self,path=None):
  path=path or self.photos/'original.png'
  r=upload(self.c,self.h,path.read_bytes())
  self.assertEqual(r.status_code,200,r.json);return r.json['token']
 def check(self,tokens):return self.c.post('/api/scrape/check',json={'tokens':tokens},headers=self.h).json
 def test_exact_and_scaled_reuse_and_keep(self):
  self.fixture();self.run_index();result=self.pairs();kinds={r['kind'] for r in result['items']};self.assertEqual(kinds,{'exact','similar'},result)
  self.assertEqual(result['status']['percent'],100);self.assertEqual(result['coverage']['indexed'],4)
  key=result['items'][0]['key'];self.c.post('/api/duplicates/keep',json={'key':key},headers=self.h)
  with patch.object(self.service,'compute',side_effect=AssertionError('decoded unchanged')):self.run_index()
  self.assertNotIn(key,{r['key'] for r in self.pairs()['items']});self.assertEqual(self.pairs()['status']['reused'],4)
  # A new copy must still appear even after keeping an earlier pair.
  shutil.copyfile(self.photos/'original.png',self.photos/'new.png');self.run_index();self.assertTrue(any(any(i['name']=='new.png' for i in r['items']) for r in self.pairs()['items']))
 def test_mutation_and_removed_records(self):
  self.fixture();self.run_index();old={r['key'] for r in self.pairs()['items']}
  Image.new('RGB',(40,40),'green').save(self.photos/'original.png');(self.photos/'copy.png').unlink();self.run_index()
  self.assertFalse(old & {r['key'] for r in self.pairs()['items']});self.assertEqual(self.pairs()['coverage']['total'],3)
 def test_coverage_cache_tracks_registration_and_catalog_changes(self):
  self.fixture();self.m.scan();catalog=self.service.snapshot()
  self.assertEqual(self.service.coverage(catalog)['indexed'],0)
  with patch.object(self.service,'db',side_effect=AssertionError('unchanged coverage read database')):
   cached=self.service.coverage(self.service.snapshot());cached['indexed']=999
   self.assertEqual(self.service.coverage(catalog)['indexed'],0)
  row=next(iter(catalog.values()))
  self.service.register(row,fingerprint(self.photos/row['path']))
  self.assertEqual(self.service.coverage(catalog)['indexed'],1)
  changed=dict(catalog);changed[row['id']]=dict(row,version='changed')
  self.assertEqual(self.service.coverage(changed)['indexed'],0)
  remaining={key:value for key,value in catalog.items() if key!=row['id']}
  self.assertEqual(self.service.coverage(remaining),dict(indexed=0,total=3,complete=False))
  self.service.run_once()
  self.assertTrue(self.service.coverage(self.service.snapshot())['complete'])
 def test_restart_uses_fingerprints(self):
  self.fixture();self.run_index();spec=importlib.util.spec_from_file_location('dedup_reload','/app/app.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);service=m.app.extensions['duplicates']
  with patch.object(service,'compute',side_effect=AssertionError('decoded on restart')):service.run_once()
  self.assertEqual(service.status()['reused'],4)
 def test_scan_queues_without_decoding_and_pause_resume(self):
  self.fixture()
  with patch.object(self.service,'compute',side_effect=AssertionError('scanner must not hash')):self.m.scan()
  self.assertTrue(self.service.event.is_set())
  with patch.object(self.service,'compute',side_effect=Paused()):self.service.run_once()
  self.assertEqual(self.service.status()['phase'],'paused');self.service.run_once();self.assertEqual(self.service.status()['phase'],'done')
 def test_scrape_requires_confirmation_and_skip(self):
  self.fixture();self.run_index();token=self.stage();info=self.check([token]);self.assertTrue(info['results'][0]['matches']);self.assertTrue(info['coverage']['complete'])
  result=self.c.post('/api/scrape/save-batch',json={'tokens':[token],'folder':''},headers=self.h).json
  self.assertTrue(result['results'][0]['needs_confirmation']);self.assertEqual(len(self.m.items),4)
  result=self.c.post('/api/scrape/save-batch',json={'tokens':[token],'folder':'','confirmations':{token:info['results'][0]['signature']}},headers=self.h).json
  self.assertIn('item',result['results'][0]);self.assertEqual(len(self.m.items),5)
  saved_id=result['results'][0]['item']['id'];self.service.run_once();self.assertFalse(any(any(i['id']==saved_id for i in pair['items']) for pair in self.pairs()['items']))
  other=self.stage();self.c.post('/api/scrape/discard',json={'tokens':[other]},headers=self.h);self.assertEqual(self.c.get('/api/scrape/'+other+'/preview').status_code,404)
 def test_same_batch_and_changed_candidate_reconfirm(self):
  self.fixture();self.m.scan();token1=self.stage();token2=self.stage();info=self.check([token1,token2]);self.assertFalse(info['coverage']['complete']);self.assertTrue(all(r['matches'] for r in info['results']))
  old={r['token']:r['signature'] for r in info['results']};self.service.run_once()
  result=self.c.post('/api/scrape/save-batch',json={'tokens':[token1,token2],'folder':'','confirmations':old},headers=self.h).json
  self.assertTrue(all(r['needs_confirmation'] for r in result['results']))
 def test_permissions_and_per_user_keep(self):
  self.fixture();self.run_index();self.c.post('/api/users',json={'username':'reader','password':'readerpass'},headers=self.h);reader=self.m.app.test_client();reader.post('/api/login',json={'username':'reader','password':'readerpass'});rh={'X-CSRF-Token':reader.get('/api/me').json['csrf']}
  pair=self.pairs()['items'][0];reader.post('/api/duplicates/keep',json={'key':pair['key']},headers=rh)
  self.assertNotIn(pair['key'],{r['key'] for r in self.pairs(reader)['items']});self.assertIn(pair['key'],{r['key'] for r in self.pairs()['items']})
  self.assertEqual(reader.post('/api/image/'+pair['items'][0]['id']+'/trash',json={},headers=rh).status_code,403)
  self.assertEqual(self.m.app.test_client().get('/api/duplicates').status_code,401)
  self.assertEqual(self.c.post('/api/duplicates/keep',json={'key':pair['key']}).status_code,403)
  token=self.stage();self.assertEqual(reader.get('/api/scrape/'+token+'/preview').status_code,404)
 def test_hash_checkpoint_and_unrelated_flat_images(self):
  self.fixture()
  with self.assertRaises(Paused):fingerprint(self.photos/'original.png',lambda:(_ for _ in ()).throw(Paused()))
  Image.new('RGB',(30,30),'blue').save(self.photos/'blue.png')
  self.assertIsNone(similarity(fingerprint(self.photos/'different.png'),fingerprint(self.photos/'blue.png')))
 def test_pair_survives_no_change_scan_and_delete(self):
  self.fixture();self.run_index();pair=self.pairs()['items'][0];row=pair['items'][0]
  self.assertEqual(self.c.post('/api/image/'+row['id']+'/trash',json={'version':'wrong'},headers=self.h).status_code,409)
  self.assertEqual(self.c.post('/api/image/'+row['id']+'/trash',json={'version':row['version']},headers=self.h).status_code,200)
  self.assertFalse(any(any(i['id']==row['id'] for i in p['items']) for p in self.pairs()['items']))

 def test_corrupt_file_does_not_stop_background(self):
  self.fixture();self.m.scan();(self.photos/'original.png').write_bytes(b'broken')
  self.service.run_once();self.assertEqual(self.service.status()['phase'],'done');self.assertEqual(self.service.status()['failed'],1)
 def test_two_workers_cannot_run_overlapping_passes(self):
  self.fixture();self.m.scan()
  with self.service.run_lock:
   entered=threading.Event()
   def work():self.service.run_once();entered.set()
   worker=threading.Thread(target=work);worker.start();self.assertFalse(entered.wait(.05))
  worker.join(10);self.assertTrue(entered.is_set())
 def test_live_scan_interrupts_hashing_at_checkpoint(self):
  self.fixture();self.m.scan();original=self.service.compute
  def compute(path,background=False):
   self.m.status['running']=True
   return original(path,background)
  with patch.object(self.service,'compute',side_effect=compute):self.service.run_once()
  self.assertEqual(self.service.status()['phase'],'paused')
  self.m.status['running']=False;self.service.run_once();self.assertEqual(self.service.status()['phase'],'done')

if __name__=='__main__':unittest.main()
