import sys,time,sqlite3,threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from pathlib import Path
import unittest
sys.path.insert(0,'/app')
import test_app
from PIL import Image

class PerformanceCorrectness(unittest.TestCase):
    setUp=test_app.GalleryTest.setUp
    tearDown=test_app.GalleryTest.tearDown
    def test_unchanged_scan_keeps_index_and_thumbnails(self):
        m=self.module;m.scan();identity=next(iter(m.items))
        self.client.get(f'/api/image/{identity}/thumb').close()
        before=m.INDEX.stat().st_mtime_ns;thumbs=list(m.THUMBS.glob('*.jpg'))
        m.scan('incremental')
        self.assertEqual(before,m.INDEX.stat().st_mtime_ns)
        self.assertTrue(all(p.exists() for p in thumbs))
        m.scan('full');self.assertFalse(any(p.exists() for p in thumbs))
    def test_cached_order_refreshes_on_delete_and_scan(self):
        m=self.module;m.scan();h={'X-CSRF-Token':self.csrf}
        for sort in ('date','size','name'):
            self.assertEqual(self.client.get('/api/images?sort='+sort).json['total'],2)
        identity=next(iter(m.items))
        self.assertEqual(self.client.post(f'/api/image/{identity}/trash',json={},headers=h).status_code,200)
        for sort in ('date','size','name'):
            self.assertEqual(self.client.get('/api/images?sort='+sort).json['total'],1)
        Image.new('RGB',(60,80)).save(self.photos/'new.jpg');m.scan()
        self.assertEqual(self.client.get('/api/images?sort=date').json['total'],2)
    def test_tag_unicode_casefold_and_combination(self):
        m=self.module;m.scan();identity=next(iter(m.items));h={'X-CSRF-Token':self.csrf}
        for tag in ('Straße','STRASSE','Sky'):
            self.client.post(f'/api/image/{identity}/tags',json={'tag':tag},headers=h)
        result=self.client.get('/api/images?search_type=tags&q=strasse,sky').json
        self.assertEqual(result['total'],1)
        self.client.post(f'/api/image/{identity}/tags',json={'tag':'Sky','action':'remove'},headers=h)
        self.assertEqual(self.client.get('/api/images?search_type=tags&q=strasse,sky').json['total'],0)
    def test_revalidation_requires_active_session(self):
        self.module.scan();identity=next(iter(self.module.items));url=f'/api/image/{identity}/thumb'
        response=self.client.get(url);etag=response.headers['ETag']
        self.assertEqual(response.headers['Cache-Control'],'private, no-cache');response.close()
        response=self.client.get(url,headers={'If-None-Match':etag});self.assertEqual(response.status_code,304);response.close()
        self.client.post('/api/logout',json={},headers={'X-CSRF-Token':self.csrf})
        self.assertEqual(self.client.get(url,headers={'If-None-Match':etag}).status_code,401)
    def test_orientation_and_alpha(self):
        exif=Image.Exif();exif[274]=6
        Image.new('RGB',(400,800),'red').save(self.photos/'oriented.jpg',exif=exif)
        self.module.scan()
        row=next(r for r in self.module.items.values() if r['name']=='oriented.jpg')
        import io
        response=self.client.get(f"/api/image/{row['id']}/thumb")
        with Image.open(io.BytesIO(response.data)) as image:self.assertEqual(image.size,(480,240))
        response.close()
    def test_same_image_concurrent_requests_generate_once(self):
        m=self.module;m.scan();identity=next(iter(m.items));token=self.client.get_cookie('gallery_session').value
        original=Image.open;count=0;mutex=threading.Lock()
        def opened(*args,**kwargs):
            nonlocal count
            with mutex:count+=1
            time.sleep(.04)
            return original(*args,**kwargs)
        def fetch(_):
            c=m.app.test_client();c.set_cookie('gallery_session',token)
            r=c.get(f'/api/image/{identity}/thumb');code=r.status_code;r.close();return code
        with patch.object(m.Image,'open',side_effect=opened),ThreadPoolExecutor(max_workers=6) as pool:
            self.assertEqual(list(pool.map(fetch,range(6))),[200]*6)
        self.assertEqual(count,1)
    def test_migrate_existing_tags(self):
        m=self.module
        with sqlite3.connect(m.TAG_DB) as con:
            con.execute('DROP TABLE tags');con.execute('CREATE TABLE tags(image_id TEXT,tag TEXT,PRIMARY KEY(image_id,tag))')
            con.execute('INSERT INTO tags VALUES (?,?)',('existing','Straße'))
        import importlib.util
        spec=importlib.util.spec_from_file_location('migration_gallery','/app/app.py')
        fresh=importlib.util.module_from_spec(spec);spec.loader.exec_module(fresh)
        with sqlite3.connect(m.TAG_DB) as con:
            self.assertEqual(con.execute('SELECT image_id,tag,tag_key FROM tags').fetchone(),('existing','Straße','strasse'))

    def test_failed_thumbnail_write_leaves_no_temporary_file(self):
        m=self.module;m.scan();identity=next(iter(m.items))
        def failed_save(image,path,*args,**kwargs):
            Path(path).write_bytes(b'partial jpeg')
            raise OSError('disk write failed')
        for kind in ('thumb','preview'):
            with patch.object(Image.Image,'save',failed_save):
                self.assertEqual(self.client.get(f'/api/image/{identity}/{kind}').status_code,404)
            self.assertFalse(list(m.THUMBS.glob('*.tmp')))
            response=self.client.get(f'/api/image/{identity}/{kind}')
            self.assertEqual(response.status_code,200);response.close()

if __name__=='__main__':unittest.main()
