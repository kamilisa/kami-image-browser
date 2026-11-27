import sys,os,tempfile,time,statistics,json
from pathlib import Path
sys.path.insert(0,'/app')
from PIL import Image
root=Path(tempfile.mkdtemp());(root/'photos').mkdir();os.environ['PHOTO_DIR']=str(root/'photos');os.environ['DATA_DIR']=str(root/'data')
import app
Image.effect_noise((3000,2000),30).convert('RGB').save(root/'photos'/'sample.tiff')
app.scan();identity=next(iter(app.items));c=app.app.test_client();c.post('/api/login',json={'username':'admin','password':'admin'})
times=[]
for i in range(6):
 t=time.perf_counter();r=c.get(f'/api/image/{identity}/full');assert r.status_code==200;r.get_data();r.close();times.append((time.perf_counter()-t)*1000)
print(json.dumps({'first_ms':round(times[0],2),'repeat_median_ms':round(statistics.median(times[1:]),2)}))
