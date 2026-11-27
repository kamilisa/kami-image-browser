from test_extension import ExtensionTest
from upload_helper import upload
from unittest.mock import patch
from pathlib import Path


class MovingTest(ExtensionTest):
    def test_move_backup_collision_and_rollback(self):
        token=upload(self.c,self.h,source='https://x.com/artist').json['token']
        row=self.c.post('/api/scrape/save',json={'token':token,'folder':''},headers=self.h).json['item']
        self.c.post('/api/image/'+row['id']+'/tags',json={'tag':'example'},headers=self.h)
        (self.m.PHOTO_DIR/'dest').mkdir()
        url='/api/image/'+row['id']+'/move'
        body={'folder':'dest','version':row['version']}
        original=Path.replace
        def fail(path,target):
            if path.name=='index.move.tmp':raise OSError('disk failure')
            return original(path,target)
        with patch.object(Path,'replace',fail):
            self.assertEqual(self.c.post(url,json=body,headers=self.h).status_code,409)
        self.assertTrue((self.m.PHOTO_DIR/row['path']).exists())
        self.assertFalse((self.m.PHOTO_DIR/'dest'/row['name']).exists())
        result=self.c.post(url,json=body,headers=self.h)
        self.assertEqual(result.status_code,200,result.json)
        new=result.json['item']
        self.assertNotEqual(new['id'],row['id'])
        self.assertEqual(new['tags'],['example'])
        self.assertEqual(new['source'],'https://x.com/artist')
        backup=self.c.get('/api/backup/tags').json['images']
        self.assertEqual([r['image_id'] for r in backup],[new['id']])
        self.assertEqual(backup[0]['path'],'dest/'+row['name'])
        (self.m.PHOTO_DIR/row['name']).write_bytes(b'occupied')
        self.assertEqual(self.c.post('/api/image/'+new['id']+'/move',json={'folder':'','version':new['version']},headers=self.h).status_code,409)
