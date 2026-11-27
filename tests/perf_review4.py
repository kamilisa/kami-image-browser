import os,sys,tempfile,time,random,statistics,json
sys.path.insert(0,'/app');os.environ['DATA_DIR']=tempfile.mkdtemp()
import app
c=app.app.test_client();c.post('/api/login',json={'username':'admin','password':'admin'})
r=random.Random(42);catalog={str(i):dict(id=str(i),name=f'{r.randrange(1000000)}.jpg',path=f'folder{i%1000}/{i}.jpg',size=r.randrange(1000000),scanned_at=i) for i in range(100000)}
samples=[]
for _ in range(7):
    app.items=dict(catalog)
    start=time.perf_counter();response=c.get('/api/images?sort=name&q=folder42/');samples.append((time.perf_counter()-start)*1000)
    assert response.json['total']==100
print(json.dumps({'cold_filtered_search_100k_ms':round(statistics.median(samples),2)}))
