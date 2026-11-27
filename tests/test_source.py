import sys
import unittest
sys.path.insert(0, '/app')
from scraper import source_homepage

class SourceTest(unittest.TestCase):
    def test_social_profile_urls(self):
        self.assertEqual(source_homepage('https://twitter.com/artist/status/123/photo/1'), 'https://x.com/artist')
        self.assertEqual(source_homepage('https://www.pixiv.net/users/42/artworks/99'), 'https://www.pixiv.net/users/42')
        self.assertEqual(source_homepage('https://www.pixiv.net/artworks/99'), 'https://www.pixiv.net/artworks/99')
        self.assertIsNone(source_homepage('https://pbs.twimg.com/media/abc.jpg'))
