from PIL import Image
import time,statistics
for mode in ('RGB','L','RGBA','P'):
    im=Image.new(mode,(1920,1280))
    if mode=='P':im.info['transparency']=0
    def old():
        rgba=im.convert('RGBA');out=Image.new('RGB',rgba.size,'#f2f3f5');out.paste(rgba,mask=rgba.getchannel('A'));return out
    def new():
        if 'A' in im.getbands() or 'transparency' in im.info:return old()
        return im if im.mode=='RGB' else im.convert('RGB')
    assert old().tobytes()==new().tobytes()
    if mode=='RGB':
        for label,fn in [('old',old),('new',new)]:
            samples=[]
            for _ in range(15):
                t=time.perf_counter();out=fn();samples.append((time.perf_counter()-t)*1000)
            print(label,round(statistics.median(samples),3),'ms (color compositing stage only)')
print('PASS RGB, grayscale, RGBA, palette transparency pixel equivalence')
