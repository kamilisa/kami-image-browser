import unittest
from unittest.mock import patch
import test_app

class RandomBounds(unittest.TestCase):
    setUp=test_app.GalleryTest.setUp
    tearDown=test_app.GalleryTest.tearDown

    def test_revision_stable_for_pages_and_changes_on_catalog_replacement(self):
        self.module.items={str(i):dict(id=str(i),name=f'{i}.png',path=f'{i}.png') for i in range(120)}
        first=self.client.get('/api/images?offset=0').json
        second=self.client.get('/api/images?offset=50').json
        self.assertEqual(first['revision'],second['revision'])
        self.module.items={**self.module.items,'new':dict(id='new',name='new.png',path='new.png')}
        self.assertNotEqual(first['revision'],self.client.get('/api/images').json['revision'])

    def test_rejection_sampling_fallback_is_bounded_and_unique(self):
        self.module.items={str(i):dict(id=str(i),name=f'{i}.png',path=f'{i}.png') for i in range(250)}
        headers={'X-CSRF-Token':self.csrf}
        # Always pick an excluded entry: the old rejection loop never terminates.
        with patch('random.randrange',return_value=0) as choose:
            response=self.client.post('/api/images/random',json={'exclude':['0','unknown']},headers=headers)
        self.assertEqual(response.status_code,200)
        self.assertLessEqual(choose.call_count,1000)
        ids=[row['id'] for row in response.json['items']]
        self.assertEqual(len(ids),50);self.assertEqual(len(set(ids)),50)
        self.assertNotIn('0',ids);self.assertEqual(response.json['remaining'],199)

    def test_repeated_nonexcluded_pick_still_completes(self):
        self.module.items={str(i):dict(id=str(i),name=f'{i}.png',path=f'{i}.png') for i in range(250)}
        with patch('random.randrange',return_value=1):
            response=self.client.post('/api/images/random',json={'exclude':['0']},headers={'X-CSRF-Token':self.csrf})
        ids=[row['id'] for row in response.json['items']]
        self.assertEqual(len(ids),50);self.assertEqual(len(set(ids)),50);self.assertIn('1',ids)
