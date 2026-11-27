import hashlib
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from flask import Flask, g

sys.path.insert(0, '/app')
from backup import install_backup


class BackupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'tags.sqlite3'
        with sqlite3.connect(self.db) as db:
            db.execute('CREATE TABLE tags(image_id TEXT,tag TEXT,tag_key TEXT,PRIMARY KEY(image_id,tag))')
        self.app = Flask(__name__)
        self.admin = True
        @self.app.before_request
        def user():
            g.user = {'admin': self.admin}
        self.state = {'TAG_DB': self.db, 'lock': threading.Lock(), 'items': {}}
        install_backup(self.app, self.state)
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def row(self, path, tags):
        return {'image_id': hashlib.sha256(path.encode()).hexdigest(), 'path': path, 'tags': tags}

    def put(self, rows):
        return self.client.post('/api/backup/tags', json={'format': 'kami-image-browser-tags', 'version': 1, 'images': rows})

    def test_roundtrip_merge_and_pending(self):
        row = self.row('风景/a.jpg', ['风景', 'Night'])
        self.assertEqual(self.put([row]).json['pending'], 1)
        self.assertEqual(self.put([row]).json['added'], 0)
        # Even when the image is absent, export retains the stable relationship.
        backup = self.client.get('/api/backup/tags').json
        self.assertIsNone(backup['images'][0]['path'])
        with sqlite3.connect(self.db) as db:
            db.execute('DELETE FROM tags')
        self.assertEqual(self.client.post('/api/backup/tags', json=backup).json['added'], 2)
        self.state['items'][row['image_id']] = {'path': row['path']}
        exported = self.client.get('/api/backup/tags').json
        self.assertEqual(exported['images'][0]['path'], row['path'])
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT tag_key FROM tags WHERE tag='Night'").fetchone()[0], 'night')

    def test_invalid_and_overflow_are_atomic(self):
        original = self.row('a.jpg', [str(i) for i in range(20)])
        self.put([original])
        self.assertEqual(self.put([self.row('b.jpg', ['new']), self.row('a.jpg', ['overflow'])]).status_code, 400)
        self.assertEqual(len(self.client.get('/api/backup/tags').json['images']), 1)
        invalid = self.row('c.jpg', ['tag'])
        invalid['path'] = '../c.jpg'
        self.assertEqual(self.put([self.row('b.jpg', ['new']), invalid]).status_code, 400)
        self.assertEqual(len(self.client.get('/api/backup/tags').json['images']), 1)
        self.assertEqual(self.put([self.row('c.jpg', ['x'*41])]).status_code, 400)
        self.assertEqual(self.client.post('/api/backup/tags', json={}).status_code, 400)

    def test_admin_only(self):
        self.admin = False
        self.assertEqual(self.client.get('/api/backup/tags').status_code, 403)
        self.assertEqual(self.put([]).status_code, 403)
