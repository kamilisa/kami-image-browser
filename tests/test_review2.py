import unittest,sys,struct,zlib,io
from unittest.mock import patch
sys.path.insert(0,'/app')
import test_app
from PIL import Image,PngImagePlugin
from metadata import read_metadata
from png_metadata import chunk
class ReviewTwo(unittest.TestCase):
    setUp=test_app.GalleryTest.setUp
    tearDown=test_app.GalleryTest.tearDown
    def test_png_trailing_chunks_no_pixel_decode(self):
        p=self.photos/'trailing.png';Image.new('RGB',(100,200)).save(p)
        raw=p.read_bytes();comment=chunk(b'zTXt',b'Comment\0\0'+zlib.compress(b'{"seed":123}'))
        exif=Image.Exif();exif[274]=6
        p.write_bytes(raw[:-12]+comment+chunk(b'eXIf',exif.tobytes()[6:])+raw[-12:])
        with patch.object(PngImagePlugin.PngImageFile,'load',side_effect=AssertionError('pixel decoding')):
            data=read_metadata(p)
            with __import__('png_metadata').open_png_metadata(p) as picture:self.assertEqual(picture.getexif().get(274),6)
        self.assertIn('123',next(r['value'] for r in data['fields'] if r['name']=='Comment'))
        self.module.scan();row=next(r for r in self.module.items.values() if r['name']=='trailing.png');self.assertEqual((row['width'],row['height']),(200,100))
    def test_palette_and_rgba_metadata(self):
        for mode in ('P','RGBA','L','RGB'):
            p=self.photos/(mode+'.png');info=PngImagePlugin.PngInfo();info.add_itxt('Comment','测试信息',zip=True)
            Image.new(mode,(40,60)).save(p,pnginfo=info)
            self.assertEqual(read_metadata(p)['fields'][0]['value'],'测试信息')
    def test_truncated_png(self):
        p=self.photos/'truncated.png';Image.new('RGB',(40,60)).save(p);p.write_bytes(p.read_bytes()[:-20])
        with self.assertRaises((ValueError,OSError)):read_metadata(p)
    def test_random_exclusions_unknown_and_exhaustion(self):
        m=self.module;m.items={str(i):dict(id=str(i),path=f'{i}.png',name=f'{i}.png') for i in range(120)}
        h={'X-CSRF-Token':self.csrf};seen={'missing'}
        for expected in (70,20,0):
            r=self.client.post('/api/images/random',json={'exclude':list(seen)},headers=h).json
            ids={v['id'] for v in r['items']};self.assertFalse(seen&ids);seen|=ids
            self.assertEqual(r['remaining'],expected)
        self.assertEqual(len(seen),121)
        self.assertEqual(self.client.post('/api/images/random',json={'exclude':list(seen)},headers=h).json['items'],[])
    def test_folder_counts_and_filters(self):
        m=self.module;m.items={str(i):dict(id=str(i),path=p,name=p) for i,p in enumerate(('a/x.png','a/b/y.png','a/b/z.png','root.png'))}
        r=self.client.get('/api/folders').json
        counts={f['path']:f['count'] for f in r['folders']};self.assertEqual(counts[''],4);self.assertEqual(counts['a'],3);self.assertEqual(counts['a/b'],2)
        r=self.client.post('/api/images/folders',json={'folders':['a','a/b']},headers={'X-CSRF-Token':self.csrf}).json
        self.assertEqual(r['total'],3)
if __name__=='__main__':unittest.main()
