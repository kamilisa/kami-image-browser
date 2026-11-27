import sys
sys.path.insert(0,'/app')
from pathlib import Path
from PIL import Image,ImageOps
from duplicates import fingerprint,similarity
import tempfile,time,json
source=Path('/sample/6f05e585-70f4-489f-b70d-35a8100d93ad.png')
start=time.perf_counter();original=fingerprint(source);results=[]
with tempfile.TemporaryDirectory() as directory:
 for size in ((640,928),(320,464)):
  path=Path(directory)/f'{size[0]}.jpg'
  with Image.open(source) as image:
   image=ImageOps.exif_transpose(image).convert('RGB');image.resize(size,Image.Resampling.LANCZOS).save(path,'JPEG',quality=88)
  result=similarity(original,fingerprint(path));assert result and result[0]=='similar',(size,result)
  results.append({'size':size,'match':result})
print(json.dumps({'real_png_scaled_jpeg':results,'seconds':round(time.perf_counter()-start,3)}))
