import unittest
import test_app
class PopularTagsTest(unittest.TestCase):
    setUp=test_app.GalleryTest.setUp
    tearDown=test_app.GalleryTest.tearDown
    def test_frequency_and_removed_images(self):
        m=self.module;m.scan();ids=list(m.items);h={'X-CSRF-Token':self.csrf}
        for identity in ids:
            r=self.client.post('/api/image/'+identity+'/tags',json={'tag':'common'},headers=h)
            self.assertEqual(r.status_code,200)
        self.client.post('/api/image/'+ids[0]+'/tags',json={'tag':'rare'},headers=h)
        result=self.client.get('/api/image/'+ids[0]+'/tags').json
        self.assertEqual(result['popular'][0],{'tag':'common','count':len(ids)})
        self.client.post('/api/image/'+ids[0]+'/tags',json={'tag':'common'},headers=h)
        self.assertEqual(self.client.get('/api/image/'+ids[0]+'/tags').json['popular'],result['popular'])
        self.client.post('/api/image/'+ids[0]+'/trash',json={},headers=h)
        remaining=self.client.get('/api/image/'+ids[1]+'/tags').json['popular']
        self.assertEqual(remaining,[{'tag':'common','count':len(ids)-1}])
        self.assertEqual(m.app.test_client().get('/api/image/'+ids[1]+'/tags').status_code,401)
