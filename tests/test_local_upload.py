import io
import unittest
from PIL import Image
import test_extension


class LocalUpload(unittest.TestCase):
    setUp = test_extension.ExtensionTest.setUp
    tearDown = test_extension.ExtensionTest.tearDown
    module = test_extension.ExtensionTest.module

    def image(self):
        stream = io.BytesIO()
        Image.new('RGB', (32, 24), 'green').save(stream, format='PNG')
        stream.seek(0)
        return {'image': (stream, 'local.png')}

    def test_session_upload_persists_and_uses_existing_save_flow(self):
        response = self.c.post('/api/scrape/upload', data=self.image(), headers=self.h)
        self.assertEqual(response.status_code, 200, response.json)
        token = response.json['token']
        self.assertEqual(self.c.get('/api/scrape/pending').json['items'][0]['token'], token)
        self.assertEqual(self.c.get('/api/scrape/'+token+'/preview').status_code, 200)
        restarted = self.module(); client = restarted.app.test_client()
        client.post('/api/login', json={'username':'admin','password':'admin'})
        self.assertEqual(client.get('/api/scrape/pending').json['items'][0]['token'], token)
        result = self.c.post('/api/scrape/save', json={'token':token,'folder':''}, headers=self.h)
        self.assertEqual(result.status_code, 200, result.json)
        self.assertTrue((self.m.PHOTO_DIR/'local.png').is_file())

    def test_upload_requires_session_csrf_and_same_origin(self):
        url = '/api/scrape/upload'
        self.assertEqual(self.m.app.test_client().post(url,data=self.image()).status_code, 401)
        self.assertEqual(self.c.post(url,data=self.image()).status_code, 403)
        self.assertEqual(self.c.post(url,data=self.image(),headers={**self.h,'Origin':'https://other.example'}).status_code, 403)
        self.assertEqual(self.c.post(url,data=self.image(),headers={**self.h,'Origin':'http://localhost'}).status_code, 200)
        token = self.c.post('/api/extension/token',json={},headers=self.h).json['token']
        self.assertEqual(self.m.app.test_client().post(url,data=self.image(),headers={'Authorization':'Bearer '+token}).status_code, 401)
        self.assertEqual(self.c.post('/api/preferences',data=self.image(),headers=self.h).status_code, 415)

    def test_validation_owner_and_queue_limit(self):
        url = '/api/scrape/upload'
        self.assertEqual(self.c.post(url,data={'image':(io.BytesIO(b'fake'),'bad.png')},headers=self.h).status_code, 400)
        self.assertEqual(self.c.get('/api/scrape/pending').json['items'], [])
        self.c.post('/api/users',json={'username':'reader','password':'readerpass'},headers=self.h)
        other = self.m.app.test_client();other.post('/api/login',json={'username':'reader','password':'readerpass'})
        headers = {'X-CSRF-Token':other.get('/api/me').json['csrf']}
        result = other.post(url,data=self.image(),headers=headers)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.c.get('/api/scrape/pending').json['items'], [])
        self.assertEqual(self.c.get('/api/scrape/'+result.json['token']+'/preview').status_code, 404)
        for _ in range(19):
            self.assertEqual(other.post(url,data=self.image(),headers=headers).status_code, 200)
        self.assertEqual(other.post(url,data=self.image(),headers=headers).status_code, 400)
        self.assertEqual(len(other.get('/api/scrape/pending').json['items']), 20)

    def test_request_limits_and_failed_upload_cleanup(self):
        import struct
        import zlib
        from pathlib import Path
        url = '/api/scrape/upload'
        images = [self.image()['image'], self.image()['image']]
        self.assertEqual(self.c.post(url,data={'image':images},headers=self.h).status_code, 400)
        response = self.c.post(url,data={'image':(io.BytesIO(b'x'*(33*1024*1024)),'large.png')},headers=self.h)
        self.assertEqual(response.status_code, 413)
        self.assertIn('32 MB', response.json['error'])
        response.request.input_stream.close()
        png = self.image()['image'][0].getvalue()
        header = struct.pack('>II',8000,6000)+png[24:29]
        oversized = png[:16]+header+struct.pack('>I',zlib.crc32(b'IHDR'+header))+png[33:]
        response = self.c.post(url,data={'image':(io.BytesIO(oversized),'pixels.png')},headers=self.h)
        self.assertEqual(response.status_code, 400)
        self.assertIn('4000', response.json['error'])
        self.assertEqual(list((Path(self.tmp.name)/'data'/'imports').iterdir()), [])
        self.assertEqual(self.c.get('/api/scrape/pending').json['items'], [])
        # Errors release the shared upload slot rather than blocking later work.
        self.assertEqual(self.c.post(url,data=self.image(),headers=self.h).status_code, 200)
