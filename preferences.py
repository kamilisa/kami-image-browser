import time
from flask import g, request, jsonify


def install_preferences(app, db):
    with db() as con:
        con.execute('CREATE TABLE IF NOT EXISTS user_preferences (user_id INTEGER PRIMARY KEY, auto_load INTEGER NOT NULL DEFAULT 1)')
        schema = 'CREATE TABLE IF NOT EXISTS folder_visits (user_id INTEGER NOT NULL, path TEXT NOT NULL, scope TEXT NOT NULL, visits INTEGER NOT NULL, last_visit REAL NOT NULL, PRIMARY KEY(user_id,path,scope))'
        con.execute('BEGIN IMMEDIATE')
        con.execute(schema)
        con.execute('CREATE TABLE IF NOT EXISTS save_folders (user_id INTEGER NOT NULL,path TEXT NOT NULL,saves INTEGER NOT NULL,last_save REAL NOT NULL,PRIMARY KEY(user_id,path))')
        if 'scope' not in {row['name'] for row in con.execute('PRAGMA table_info(folder_visits)')}:
            con.execute('ALTER TABLE folder_visits RENAME TO folder_visits_legacy')
            con.execute(schema)
            con.execute("INSERT INTO folder_visits SELECT user_id,path,'recursive',visits,last_visit FROM folder_visits_legacy")
            con.execute('DROP TABLE folder_visits_legacy')

    def record_save_folder(path, count):
        with db() as con:
            con.execute('INSERT INTO save_folders VALUES(?,?,?,?) ON CONFLICT(user_id,path) DO UPDATE SET saves=saves+excluded.saves,last_save=excluded.last_save', (g.user['id'],path,count,time.time()))
            con.execute('DELETE FROM save_folders WHERE user_id=? AND path NOT IN (SELECT path FROM save_folders WHERE user_id=? ORDER BY last_save DESC,path LIMIT 100)', (g.user['id'],g.user['id']))

    app.extensions['record_save_folder'] = record_save_folder

    @app.get('/api/preferences/save-folders')
    def frequent_save_folders():
        valid = app.extensions['valid_history_folder']
        with db() as con:
            rows = con.execute('SELECT path,saves,last_save FROM save_folders WHERE user_id=? ORDER BY saves DESC,last_save DESC,path', (g.user['id'],)).fetchall()
            items = []
            for row in rows:
                if valid(row['path']):
                    if len(items) < 4:
                        items.append(dict(row))
                else:
                    con.execute('DELETE FROM save_folders WHERE user_id=? AND path=?', (g.user['id'],row['path']))
        return jsonify(items=items)

    @app.route('/api/preferences/folders', methods=['GET', 'POST'])
    def folder_history():
        valid = app.extensions['valid_history_folder']
        with db() as con:
            if request.method == 'POST':
                data = request.get_json(silent=True)
                entries = data.get('entries') if isinstance(data, dict) else None
                # Older clients always meant the directory and its descendants.
                if isinstance(data, dict) and 'entries' not in data and isinstance(data.get('paths'), list):
                    entries = [{'path': path, 'scope': 'recursive'} for path in data['paths']]
                if (not isinstance(entries, list) or not 1 <= len(entries) <= 256
                        or any(not isinstance(entry, dict) or not isinstance(entry.get('path'), str)
                               or len(entry['path']) > 4096 or entry.get('scope') not in ('recursive', 'direct')
                               or not valid(entry['path']) for entry in entries)):
                    return jsonify(error='无效目录访问记录'), 400
                now = time.time()
                for path, scope in {(entry['path'], entry['scope']) for entry in entries}:
                    con.execute('INSERT INTO folder_visits VALUES (?,?,?,1,?) ON CONFLICT(user_id,path,scope) DO UPDATE SET visits=visits+1,last_visit=excluded.last_visit', (g.user['id'], path, scope, now))
                # Keep per-account history bounded; discarded entries can be learned again.
                con.execute('DELETE FROM folder_visits WHERE user_id=? AND rowid NOT IN (SELECT rowid FROM folder_visits WHERE user_id=? ORDER BY last_visit DESC,visits DESC,path,scope LIMIT 100)', (g.user['id'],g.user['id']))
            rows = con.execute('SELECT path,scope,visits,last_visit FROM folder_visits WHERE user_id=? ORDER BY visits DESC,last_visit DESC,path,scope', (g.user['id'],)).fetchall()
            items=[]
            for row in rows:
                if valid(row['path']):
                    if len(items)<4:items.append(dict(row))
                else:
                    con.execute('DELETE FROM folder_visits WHERE user_id=? AND path=?',(g.user['id'],row['path']))
        return jsonify(items=items)

    @app.route('/api/preferences', methods=['GET', 'POST'])
    def preferences():
        with db() as con:
            if request.method == 'POST':
                data = request.get_json(silent=True)
                if not isinstance(data, dict) or type(data.get('auto_load')) is not bool:
                    return jsonify(error='自动加载选项无效'), 400
                con.execute('INSERT INTO user_preferences VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET auto_load=excluded.auto_load', (g.user['id'], int(data['auto_load'])))
            row = con.execute('SELECT auto_load FROM user_preferences WHERE user_id=?', (g.user['id'],)).fetchone()
        return jsonify(auto_load=bool(row['auto_load']) if row else True)
