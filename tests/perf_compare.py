import sys,os,tempfile,time,statistics,json,sqlite3,random
from pathlib import Path
sys.path.insert(0,'/app')
from PIL import Image
root=Path(tempfile.mkdtemp());os.environ['PHOTO_DIR']=str(root/'photos');os.environ['DATA_DIR']=str(root/'data');(root/'photos').mkdir()
import app
c=app.app.test_client();c.post('/api/login',json={'username':'admin','password':'admin'});h={'X-CSRF-Token':c.get('/api/me').json['csrf']}
rng=random.Random(123)
app.items={str(i):dict(id=str(i),name=f'{rng.randrange(100000):06}.jpg',path=f'folder{i%100}/{i}.jpg',width=100,height=100,size=rng.randrange(10000000),scanned_at=rng.random(),version=str(i)) for i in range(100000)}
with sqlite3.connect(app.TAG_DB) as db:
    db.executemany('INSERT INTO tags(image_id,tag) VALUES (?,?)',((str(i),f'tag{i%100}') for i in range(100000)))
    if 'tag_key' in [r[1] for r in db.execute('PRAGMA table_info(tags)')]:db.execute('UPDATE tags SET tag_key=tag')
def bench(fn,n=9):
    times=[]
    for _ in range(n):
        start=time.perf_counter();r=fn();assert r.status_code==200;r.get_data();r.close();times.append((time.perf_counter()-start)*1000)
    return round(statistics.median(times[1:]),2)
results={}
results['normal_date_100k_ms']=bench(lambda:c.get('/api/images?sort=date&offset=5000&limit=50'))
results['random_first_100k_ms']=bench(lambda:c.post('/api/images/random',json={'exclude':[]},headers=h))
results['tag_search_100k_ms']=bench(lambda:c.get('/api/images?search_type=tags&q=tag42&sort=date'))
app.items={}
Image.effect_noise((6000,4000),40).convert('RGB').save(root/'photos'/'large.jpg',quality=90)
app.scan();identity=next(iter(app.items))
def cold():
    for f in app.THUMBS.glob('*.jpg'):f.unlink()
    return c.get(f'/api/image/{identity}/thumb')
results['cold_jpeg_24mp_ms']=bench(cold,5)
results['warm_thumbnail_ms']=bench(lambda:c.get(f'/api/image/{identity}/thumb'))
print(json.dumps(results))
