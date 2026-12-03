import hashlib
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from flask import abort, g, jsonify, redirect, request
from werkzeug.security import check_password_hash, generate_password_hash
from cpu_limits import worker_info


def install_accounts(app, data_dir):
    database = Path(data_dir) / 'accounts.sqlite3'

    @contextmanager
    def db():
        connection = sqlite3.connect(database, timeout=15)
        connection.row_factory = sqlite3.Row
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    with db() as con:
        con.executescript('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL, admin INTEGER NOT NULL DEFAULT 0,
                default_password INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY, user_id INTEGER NOT NULL,
                csrf TEXT NOT NULL, expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS extension_devices (
                id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, digest TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL, created_at REAL);
            CREATE TABLE IF NOT EXISTS attempts (address TEXT PRIMARY KEY, count INTEGER, started REAL);
        ''')
        # Preserve existing pairings while migrating the former one-token-per-user table.
        con.execute('BEGIN IMMEDIATE')
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='extension_tokens'").fetchone():
            for row in con.execute('SELECT user_id,digest FROM extension_tokens').fetchall():
                con.execute('INSERT INTO extension_devices VALUES (?,?,?,?,?)',
                            (secrets.token_urlsafe(12), row['user_id'], row['digest'], '原有设备', None))
            con.execute('DROP TABLE extension_tokens')
        if not con.execute('SELECT 1 FROM users LIMIT 1').fetchone():
            con.execute('INSERT INTO users(username,password,admin,default_password) VALUES(?,?,1,1)',
                        ('admin', generate_password_hash('admin')))
        con.execute("INSERT OR IGNORE INTO settings VALUES('scan_mode','incremental')")
        con.execute("INSERT OR IGNORE INTO settings VALUES('scan_workers','auto')")
        con.execute("INSERT OR IGNORE INTO settings VALUES('site_title','掌中世界')")
        con.execute("INSERT OR IGNORE INTO settings VALUES('site_motto','LOCAL GALLERY')")
        con.execute("INSERT OR IGNORE INTO settings VALUES('trash_retention_days','90')")

    from preferences import install_preferences
    install_preferences(app, db)

    def title():
        with db() as con:
            return con.execute("SELECT value FROM settings WHERE key='site_title'").fetchone()[0]

    @app.get('/api/site')
    def site():
        with db() as con:
            motto=con.execute("SELECT value FROM settings WHERE key='site_motto'").fetchone()[0]
        return jsonify(title=title(),motto=motto)

    @app.post('/api/site')
    def update_site():
        admin_only()
        data=body()
        value=data.get('title')
        motto=data.get('motto')
        if motto is not None and (not isinstance(motto,str) or len(motto.strip())>160):
            return jsonify(error='格言最多 160 个字符，可留空'),400
        if not isinstance(value,str) or not 1 <= len(value.strip()) <= 60:
            return jsonify(error='网站标题需为 1–60 个字符'),400
        with db() as con:
            con.execute("UPDATE settings SET value=? WHERE key='site_title'",(value.strip(),))
            if motto is not None:
                con.execute("UPDATE settings SET value=? WHERE key='site_motto'",(motto.strip(),))
        return jsonify(title=value.strip())

    def workers():
        with db() as con:
            return worker_info(con.execute("SELECT value FROM settings WHERE key='scan_workers'").fetchone()[0])

    app.extensions['scan_workers'] = workers

    def mode():
        with db() as con:
            return con.execute("SELECT value FROM settings WHERE key='scan_mode'").fetchone()[0]

    def digest(token):
        return hashlib.sha256(token.encode()).hexdigest()

    @app.post('/api/extension/token')
    def extension_token():
        name = body().get('name', '未命名设备')
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60:
            return jsonify(error='设备名称需为 1–60 个字符'), 400
        token = secrets.token_urlsafe(32)
        identity = secrets.token_urlsafe(12)
        created = time.time()
        with db() as con:
            con.execute('INSERT INTO extension_devices VALUES (?,?,?,?,?)',
                        (identity, g.user['id'], digest(token), name.strip(), created))
        return jsonify(token=token, id=identity, name=name.strip(), created_at=created)

    @app.get('/api/extension/tokens')
    def extension_tokens():
        with db() as con:
            items = [dict(row) for row in con.execute(
                'SELECT id,name,created_at FROM extension_devices WHERE user_id=? ORDER BY created_at DESC,id',
                (g.user['id'],))]
        return jsonify(items=items)

    @app.post('/api/extension/revoke')
    def revoke_extension():
        identity = body().get('id')
        if not isinstance(identity, str) or not identity:
            return jsonify(error='请选择需要撤销的设备'), 400
        with db() as con:
            result = con.execute('DELETE FROM extension_devices WHERE id=? AND user_id=?',
                                 (identity, g.user['id']))
            if not result.rowcount:
                return jsonify(error='设备不存在或已撤销'), 404
        return jsonify(ok=True)

    @app.get('/api/extension/ping')
    def extension_ping():
        return jsonify(username=g.user['username'])

    def admin_only():
        if not g.user['admin']:
            abort(403)

    def trash_retention_days():
        with db() as con:
            return int(con.execute("SELECT value FROM settings WHERE key='trash_retention_days'").fetchone()[0])

    app.extensions['trash_retention_days'] = trash_retention_days

    @app.route('/api/trash/settings', methods=['GET', 'POST'])
    def trash_settings():
        admin_only()
        if request.method == 'POST':
            days = body().get('days')
            if type(days) is not int or not 1 <= days <= 36500:
                return jsonify(error='保留天数需为 1–36500 的整数'), 400
            with db() as con:
                con.execute("UPDATE settings SET value=? WHERE key='trash_retention_days'", (str(days),))
        return jsonify(days=trash_retention_days())

    def body():
        value = request.get_json()
        if not isinstance(value, dict):
            abort(400)
        return value

    @app.before_request
    def authenticate():
        g.user = None
        # Extension tokens are scoped exclusively to upload and connection checks.
        if request.path in ('/api/extension/upload', '/api/extension/ping'):
            value = request.headers.get('Authorization', '')
            if not value.startswith('Bearer ') or len(value) > 256:
                return jsonify(error='请配置有效的扩展配对令牌'), 401
            with db() as con:
                row = con.execute('SELECT users.* FROM users JOIN extension_devices e ON e.user_id=users.id WHERE e.digest=?', (digest(value[7:]),)).fetchone()
            if not row:
                return jsonify(error='配对令牌无效或已撤销'), 401
            g.user = dict(row)
            return
        token = request.cookies.get('gallery_session', '')
        with db() as con:
            row = con.execute('''SELECT users.*, sessions.csrf, sessions.token FROM sessions
                JOIN users ON users.id=sessions.user_id WHERE token=? AND expires>?''',
                (digest(token), time.time())).fetchone() if token else None
        if row:
            g.user = dict(row)
        public = request.path in ('/favicon.ico', '/static/favicon.ico', '/static/favicon.svg', '/login', '/api/login', '/static/login.js', '/static/style.css', '/static/design.css', '/static/theme.js') or (request.path == '/api/site' and request.method == 'GET')
        if not public and not g.user:
            if request.path.startswith('/api/'):
                return jsonify(error='请先登录'), 401
            return redirect('/login')
        if request.method in ('POST', 'PUT', 'DELETE', 'PATCH'):
            if not request.is_json and not (request.path == '/api/scrape/upload' and request.mimetype == 'multipart/form-data'):
                abort(415)
            origin = request.headers.get('Origin')
            if origin and origin != request.host_url.rstrip('/'):
                abort(403)
            if request.path != '/api/login' and not secrets.compare_digest(
                    request.headers.get('X-CSRF-Token', ''), g.user['csrf']):
                abort(403)

    @app.after_request
    def no_cache(response):
        # Revalidate cached image/static bytes on every use; auth still runs before 304.
        cacheable = request.method == 'GET' and response.status_code in (200, 304) and (request.endpoint in ('image_file', 'downloaded_preview') or (request.endpoint == 'static' and not request.path.endswith('.html')))
        response.headers['Cache-Control'] = 'private, no-cache' if cacheable else 'no-store'
        if cacheable:
            response.vary.add('Cookie')
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'same-origin'
        return response

    @app.get('/login')
    def login_page():
        if g.user:
            return redirect('/')
        return app.send_static_file('login.html')

    @app.post('/api/login')
    def login():
        data = body()
        username, password = data.get('username'), data.get('password')
        if not isinstance(username, str) or not isinstance(password, str) or len(password) > 256:
            abort(400)
        now = time.time()
        address = request.remote_addr or ''
        with db() as con:
            con.execute('DELETE FROM attempts WHERE started<?', (now - 300,))
            attempt = con.execute('SELECT count FROM attempts WHERE address=?', (address,)).fetchone()
            if attempt and attempt[0] >= 10:
                return jsonify(error='尝试次数过多，请五分钟后重试'), 429
            user = con.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
            if not user or not check_password_hash(user['password'], password):
                con.execute('''INSERT INTO attempts VALUES(?,1,?) ON CONFLICT(address)
                    DO UPDATE SET count=count+1''', (address, now))
                return jsonify(error='用户名或密码错误'), 401
            con.execute('DELETE FROM attempts WHERE address=?', (address,))
            con.execute('DELETE FROM sessions WHERE expires<?', (now,))
            token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            con.execute('INSERT INTO sessions VALUES(?,?,?,?)',
                        (digest(token), user['id'], csrf, now + 7 * 86400))
        response = jsonify(ok=True)
        response.set_cookie('gallery_session', token, max_age=7 * 86400,
                            httponly=True, samesite='Lax', secure=request.is_secure)
        return response

    @app.get('/api/me')
    def me():
        with db() as con:
            warning = bool(con.execute('SELECT 1 FROM users WHERE admin=1 AND default_password=1').fetchone())
        return jsonify(username=g.user['username'], admin=bool(g.user['admin']),
                       default_password=warning, csrf=g.user['csrf'], scan_mode=mode(), **workers())

    @app.post('/api/logout')
    def logout():
        with db() as con:
            con.execute('DELETE FROM sessions WHERE token=?', (g.user['token'],))
        response = jsonify(ok=True)
        response.delete_cookie('gallery_session')
        return response

    @app.post('/api/password')
    def password():
        data = body()
        old, new = data.get('current_password'), data.get('new_password')
        if not isinstance(old, str) or not isinstance(new, str) or not 8 <= len(new) <= 128:
            return jsonify(error='新密码需为 8–128 个字符'), 400
        if not check_password_hash(g.user['password'], old):
            return jsonify(error='当前密码不正确'), 400
        with db() as con:
            con.execute('UPDATE users SET password=?,default_password=0 WHERE id=?',
                        (generate_password_hash(new), g.user['id']))
            con.execute('DELETE FROM sessions WHERE user_id=? AND token!=?', (g.user['id'], g.user['token']))
        return jsonify(ok=True)

    @app.get('/api/users')
    def users():
        admin_only()
        with db() as con:
            rows = con.execute('SELECT username,admin FROM users ORDER BY id').fetchall()
        return jsonify(users=[dict(row) for row in rows])

    @app.post('/api/users')
    def add_user():
        admin_only()
        data = body()
        username, password = data.get('username'), data.get('password')
        if not isinstance(username, str) or not 1 <= len(username.strip()) <= 40:
            return jsonify(error='用户名需为 1–40 个字符'), 400
        if not isinstance(password, str) or not 8 <= len(password) <= 128:
            return jsonify(error='密码需为 8–128 个字符'), 400
        try:
            with db() as con:
                con.execute('INSERT INTO users(username,password) VALUES(?,?)',
                            (username.strip(), generate_password_hash(password)))
        except sqlite3.IntegrityError:
            return jsonify(error='用户名已存在'), 409
        return jsonify(ok=True), 201

    @app.post('/api/settings')
    def settings():
        admin_only()
        data = body()
        selected = data.get('scan_mode')
        concurrency = data.get('scan_workers')
        if concurrency is not None and concurrency not in ['auto'] + [str(i) for i in range(1, 9)]:
            abort(400)
        if selected not in ('full', 'incremental'):
            abort(400)
        with db() as con:
            con.execute("UPDATE settings SET value=? WHERE key='scan_mode'", (selected,))
            if concurrency is not None:
                con.execute("UPDATE settings SET value=? WHERE key='scan_workers'", (concurrency,))
        return jsonify(ok=True, scan_mode=selected)

    return mode
