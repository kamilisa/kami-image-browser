import unittest,sys,threading
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'/app')
import test_app
class SortConcurrency(unittest.TestCase):
    setUp=test_app.GalleryTest.setUp
    tearDown=test_app.GalleryTest.tearDown
    def test_sort_does_not_hold_catalog_lock_or_publish_stale_cache(self):
        m=self.module;m.scan();token=self.client.get_cookie('gallery_session').value
        entered=threading.Event();resume=threading.Event();original=sorted
        def slow(*a,**kw):
            entered.set();self.assertTrue(resume.wait(5));return original(*a,**kw)
        def fetch():
            c=m.app.test_client();c.set_cookie('gallery_session',token);return c.get('/api/images?sort=name')
        with patch.object(m,'sorted',side_effect=slow,create=True),ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(fetch)
            self.assertTrue(entered.wait(5))
            acquired=m.lock.acquire(timeout=1)
            try:
                self.assertTrue(acquired)
                m.items={}
            finally:
                if acquired:m.lock.release()
                resume.set()
            self.assertEqual(future.result().status_code,200)
        self.assertEqual(self.client.get('/api/images?sort=name').json['total'],0)
if __name__=='__main__':unittest.main()
