import unittest
import test_app

class LinkedFolders(unittest.TestCase):
    setUp=test_app.GalleryTest.setUp
    tearDown=test_app.GalleryTest.tearDown

    def test_exact_selection_sorted_random_and_adjacent(self):
        paths=['root.png','a/own.png','a/b/child.png','a/b/c/deep.png','a/d/other.png','z/last.png']
        self.module.items={str(i):dict(id=str(i),name=p.rsplit('/',1)[-1],path=p) for i,p in enumerate(paths)}
        headers={'X-CSRF-Token':self.csrf}
        body={'folders':['a','a/d'],'exact_folders':True,'exclude':[]}
        response=self.client.post('/api/images/folders?sort=name',json=body,headers=headers)
        self.assertEqual({r['path'] for r in response.json['items']},{'a/own.png','a/d/other.png'})
        result=self.client.post('/api/images/folders?sort=random',json=body,headers=headers).json
        self.assertEqual(result['total'],2);self.assertEqual(result['remaining'],0)
        self.assertEqual(len(result['items']),2)
        body['exclude']=[row['id'] for row in result['items']]
        self.assertEqual(self.client.post('/api/images/folders?sort=random',json=body,headers=headers).json['items'],[])
        body['exclude']=[]
        adjacent=self.client.post('/api/images/folders?sort=name&adjacent=4&direction=next',json=body,headers=headers).json
        self.assertEqual(adjacent['item']['id'],'1')
        self.assertIsNone(self.client.post('/api/images/folders?sort=name&adjacent=1&direction=next',json=body,headers=headers).json['item'])
        # Root selection in exact mode must not silently include deselected children.
        body['folders']=['']
        self.assertEqual(self.client.post('/api/images/folders?sort=random',json=body,headers=headers).json['total'],1)
        body['exact_folders']=False;body['folders']=['a']
        self.assertEqual(self.client.post('/api/images/folders',json=body,headers=headers).json['total'],4)
        body['exact_folders']='yes'
        self.assertEqual(self.client.post('/api/images/folders',json=body,headers=headers).status_code,400)

    def test_exact_parent_only_does_not_match_nested_or_similar_prefix(self):
        paths=['a/own.png','a/b/child.png','a2/other.png','中文 目录/直属.png']
        self.module.items={str(i):dict(id=str(i),name=p.rsplit('/',1)[-1],path=p) for i,p in enumerate(paths)}
        headers={'X-CSRF-Token':self.csrf}
        body={'folders':['a','中文 目录'],'exact_folders':True}
        result=self.client.post('/api/images/folders',json=body,headers=headers).json
        self.assertEqual({r['path'] for r in result['items']},{paths[0],paths[3]})
