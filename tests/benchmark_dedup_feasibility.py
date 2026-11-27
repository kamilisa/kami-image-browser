import os,time,json,random,hashlib,statistics
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image,ImageOps
import sys
sys.path.insert(0,'/app')
from png_metadata import open_png_metadata
paths=[]
for directory,dirs,files in os.walk('/photos'):
 dirs[:]=[d for d in dirs if not d.startswith('@') and d!='.gallery-trash' and not (Path(directory)/d).is_symlink()]
 for name in files:
  p=Path(directory)/name
  if p.suffix.lower()=='.png' and not p.is_symlink():paths.append(p)
sample=random.Random(425).sample(sorted(paths),min(120,len(paths)))
def version(p):
 rel=p.relative_to('/photos').as_posix();st=p.stat()
 return hashlib.sha256(f'{rel}:{st.st_size}:{st.st_mtime_ns}'.encode()).hexdigest()
def metadata(p):
 v=version(p)
 with open_png_metadata(p) as picture:return v,picture.size,picture.getexif().get(274)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def visual(p):
 with Image.open(p) as image:
  image.thumbnail((128,128))
  image=ImageOps.exif_transpose(image).convert('L').resize((9,8),Image.Resampling.LANCZOS)
  values=list(image.getdata());bits=0
  for y in range(8):
   for x in range(8):bits=(bits<<1)|(values[y*9+x]>values[y*9+x+1])
  return bits
modes={'metadata_only':metadata,'metadata_sha256':lambda p:(metadata(p),sha(p)),'metadata_sha256_visual':lambda p:(metadata(p),sha(p),visual(p))}
result={'total_images':len(paths),'sample_images':len(sample),'sample_MiB':round(sum(p.stat().st_size for p in sample)/1048576,1),'rounds':2,'runs':{}}
# Each stage reads the same sample. Disk caches are not flushed.
for workers in (1,2):
 for name,fn in modes.items():
  seconds=[]
  for repeat in range(2):
   t=time.perf_counter()
   with ThreadPoolExecutor(max_workers=workers) as pool:list(pool.map(fn,sample))
   seconds.append(time.perf_counter()-t)
  result['runs'][f'{workers}_workers_{name}']={'seconds':[round(s,3) for s in seconds],'median_ms_per_image':round(statistics.median(seconds)*1000/len(sample),2)}
  print(json.dumps({'progress':f'{workers} workers {name}','seconds':seconds}),flush=True)
# Model persisted fingerprints: unchanged files need stat/version checks, not hashes or decoding.
known={str(p):version(p) for p in sample}
t=time.perf_counter();unchanged=sum(known[str(p)]==version(p) for p in sample)
result['unchanged_120_version_checks_seconds']=round(time.perf_counter()-t,4)
result['unchanged']=unchanged
print('RESULT '+json.dumps(result),flush=True)
