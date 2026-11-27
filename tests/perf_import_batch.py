import os,sys,tempfile,time,json,hashlib
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,'/app')
from PIL import Image
root=Path(tempfile.mkdtemp());(root/'photos').mkdir();os.environ['PHOTO_DIR']=str(root/'photos');os.environ['DATA_DIR']=str(root/'data')
import app
client=app.app.test_client();client.post('/api/login',json={'username':'admin','password':'admin'});headers={'X-CSRF-Token':client.get('/api/me').json['csrf']}
app.items={str(i):dict(id=str(i),name=f'{i}.png',path=f'folder/{i}.png',width=1200,height=1800,size=1000000,version=hashlib.sha256(str(i).encode()).hexdigest()[:24],scanned_at=1700000000+i) for i in range(100000)}
app.INDEX.write_text(json.dumps(list(app.items.values())))
def fake(url,path):
    Image.new('RGB',(16,16)).save(path,format='PNG');return url
tokens=[]
with patch('scraper.download',side_effect=fake):
    for i in range(20):
        response=client.post('/api/scrape/download',json={'url':f'https://example.com/{i}.png'},headers=headers)
        assert response.status_code==200,response.json
        tokens.append(response.json['token'])
writes=0;total=0;original=Path.write_text
def counted(path,data,*a,**kw):
    global writes,total
    if path.name=='index.import.tmp':writes+=1;total+=len(data.encode('utf-8'))
    return original(path,data,*a,**kw)
start=time.perf_counter()
with patch.object(Path,'write_text',counted):
    response=client.post('/api/scrape/save-batch',json={'tokens':tokens,'folder':''},headers=headers)
    assert response.status_code==200,response.json
    assert all('item' in r for r in response.json['results'])
elapsed=time.perf_counter()-start
print(json.dumps({'catalog_size':100000,'batch_size':20,'save_seconds':round(elapsed,3),'index_writes':writes,'index_written_MiB':round(total/1024/1024,1)}))
