import hashlib
import os
import sqlite3
import unittest
from pathlib import Path
import test_extension


class DeviceTokensTest(unittest.TestCase):
    setUp = test_extension.ExtensionTest.setUp
    tearDown = test_extension.ExtensionTest.tearDown
    module = test_extension.ExtensionTest.module

    def test_account_isolation_and_no_secret_in_list(self):
        first = self.c.post('/api/extension/token', json={'name':'A <电脑>'}, headers=self.h).json
        self.assertEqual(self.c.post('/api/users', json={'username':'other','password':'otherpass'}, headers=self.h).status_code,201)
        other = self.m.app.test_client()
        other.post('/api/login', json={'username':'other','password':'otherpass'})
        h = {'X-CSRF-Token':other.get('/api/me').json['csrf']}
        self.assertEqual(other.get('/api/extension/tokens').json['items'],[])
        self.assertEqual(other.post('/api/extension/revoke', json={'id':first['id']}, headers=h).status_code,404)
        listed = self.c.get('/api/extension/tokens').json['items']
        self.assertEqual(len(listed),1)
        self.assertEqual(listed[0]['name'],'A <电脑>')
        self.assertEqual(set(listed[0]),{'id','name','created_at'})
        anonymous = self.m.app.test_client()
        bearer = {'Authorization':'Bearer '+first['token']}
        self.assertEqual(anonymous.get('/api/extension/tokens', headers=bearer).status_code,401)
        self.assertEqual(anonymous.post('/api/extension/revoke', json={'id':first['id']}, headers=bearer).status_code,401)
        self.assertEqual(anonymous.get('/api/extension/ping', headers=bearer).status_code,200)

    def test_legacy_migration_and_restart_keep_pairing(self):
        database = Path(os.environ['DATA_DIR'])/'accounts.sqlite3'
        raw = 'legacy-device-secret'
        with sqlite3.connect(database) as con:
            con.execute('DROP TABLE extension_devices')
            con.execute('CREATE TABLE extension_tokens (user_id INTEGER PRIMARY KEY,digest TEXT UNIQUE NOT NULL)')
            con.execute('INSERT INTO extension_tokens VALUES (1,?)',(hashlib.sha256(raw.encode()).hexdigest(),))
        migrated = self.module()
        bearer = {'Authorization':'Bearer '+raw}
        self.assertEqual(migrated.app.test_client().get('/api/extension/ping',headers=bearer).status_code,200)
        items = self.c.get('/api/extension/tokens').json['items']
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]['name'],'原有设备')
        self.assertIsNone(items[0]['created_at'])
        second = self.c.post('/api/extension/token',json={'name':'B'},headers=self.h).json
        restarted = self.module().app.test_client()
        self.assertEqual(restarted.get('/api/extension/ping',headers=bearer).status_code,200)
        self.assertEqual(restarted.get('/api/extension/ping',headers={'Authorization':'Bearer '+second['token']}).status_code,200)
        self.assertEqual(len(self.c.get('/api/extension/tokens').json['items']),2)
        self.c.post('/api/extension/revoke',json={'id':items[0]['id']},headers=self.h)
        self.assertEqual(restarted.get('/api/extension/ping',headers=bearer).status_code,401)
        self.assertEqual(restarted.get('/api/extension/ping',headers={'Authorization':'Bearer '+second['token']}).status_code,200)

    def test_invalid_names_and_csrf_do_not_change_pairings(self):
        for name in ['', '  ', 'x'*61, None, 1]:
            self.assertEqual(self.c.post('/api/extension/token',json={'name':name},headers=self.h).status_code,400)
        first = self.c.post('/api/extension/token',json={'name':'A'},headers=self.h).json
        self.assertEqual(self.c.post('/api/extension/revoke',json={'id':first['id']}).status_code,403)
        self.assertEqual(self.c.post('/api/extension/token',json=[] ,headers=self.h).status_code,400)
        self.assertEqual(len(self.c.get('/api/extension/tokens').json['items']),1)
