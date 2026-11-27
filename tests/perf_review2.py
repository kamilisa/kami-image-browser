import sys,os,tempfile,time,json,statistics,struct,zlib
from pathlib import Path
from PIL import Image,PngImagePlugin
sys.path.insert(0,'/app')
r=Path(tempfile.mkdtemp());(r/'photos').mkdir();os.environ['PHOTO_DIR']=str(r/'photos');os.environ['DATA_DIR']=str(r/'data')
import app
from metadata import read_metadata
info=PngImagePlugin.PngInfo();info.add_text('Comment','{"seed":123,"prompt":"test"}',zip=True)
Image.effect_noise((3000,2000),30).convert('RGB').save(r/'photos'/'test.png',pnginfo=info)
def measure(fn,n=5):
    out=[]
    for _ in range(n):
        t=time.perf_counter();fn();out.append((time.perf_counter()-t)*1000)
    return round(statistics.median(out),2)
results={'png_full_scan_ms':measure(lambda:app.scan('full')),'png_metadata_ms':measure(lambda:read_metadata(r/'photos'/'test.png'))}
c=app.app.test_client();c.post('/api/login',json=dict(username='admin',password='admin'));h={'X-CSRF-Token':c.get('/api/me').json['csrf']}
app.items={str(i):dict(id=str(i),path=f'a/b/c/f{i%100}/{i}.png',name=f'{i}.png',version=str(i),size=10,scanned_at=i) for i in range(100000)}
c.post('/api/images/random',json={'exclude':[]},headers=h)
results['random_page2_100k_ms']=measure(lambda:c.post('/api/images/random',json={'exclude':[str(i) for i in range(50)]},headers=h),9)
results['folder_tree_100k_ms']=measure(lambda:c.get('/api/folders'))
print(json.dumps(results))
