"""Persistent, bounded background duplicate detection; no external model/database."""
import hashlib
import json
import logging
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from PIL import Image, ImageOps
from flask import g, jsonify, request

ALGORITHM = 1
RADIUS = 6
MAX_MATCHES = 20


def fingerprint(path, checkpoint=lambda: None):
    before = path.stat()
    digest = hashlib.sha256()
    with path.open('rb') as source:
        while True:
            checkpoint()
            block = source.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    checkpoint()
    with Image.open(path) as image:
        animated = getattr(image, 'n_frames', 1) > 1
        image.thumbnail((256, 256))
        image = ImageOps.exif_transpose(image)
        width, height = image.size
        rgba = image.convert('RGBA')
        rgb = Image.new('RGB', rgba.size, '#f2f3f5')
        rgb.paste(rgba, mask=rgba.getchannel('A'))
        gray = rgb.convert('L')
        horizontal = list(gray.resize((9, 8), Image.Resampling.LANCZOS).tobytes())
        vertical = list(gray.resize((8, 9), Image.Resampling.LANCZOS).tobytes())
        bits = 0
        for y in range(8):
            for x in range(8):
                bits = (bits << 1) | (horizontal[y*9+x] > horizontal[y*9+x+1])
        for y in range(8):
            for x in range(8):
                bits = (bits << 1) | (vertical[y*8+x] > vertical[(y+1)*8+x])
        # Nearly featureless pictures are too ambiguous for perceptual matching.
        visual = not animated and 8 <= bits.bit_count() <= 120
        sample = rgb.resize((16, 16), Image.Resampling.LANCZOS).tobytes()
    checkpoint()
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError('文件正在变化，请下次扫描后重试')
    return dict(sha=digest.hexdigest(), dhash=f'{bits:032x}', aspect=width/height,
                sample=sample, visual=int(visual), size=after.st_size, mtime=after.st_mtime_ns)


def bands(value):
    number = int(value, 16)
    return [(i, str((number >> (i*19)) & ((1 << 19)-1))) for i in range(7)]


def similarity(a, b):
    if a['sha'] == b['sha']:
        return 'exact', 0
    if not a['visual'] or not b['visual']:
        return None
    if abs(a['aspect'] / b['aspect'] - 1) > .025:
        return None
    distance = (int(a['dhash'],16) ^ int(b['dhash'],16)).bit_count()
    if distance > RADIUS:
        return None
    # Confirm candidates using small color images to reject unrelated compositions.
    if sum(abs(x-y) for x,y in zip(a['sample'], b['sample'])) / 768 > 14:
        return None
    return 'similar', distance


class Paused(Exception):
    pass


class Duplicates:
    def __init__(self, app, state):
        self.app, self.state = app, state
        self.path = state['DATA_DIR'] / 'duplicates.sqlite3'
        self.event = threading.Event()
        self.mutex = threading.Lock()
        self.run_lock = threading.Lock()
        self.coverage_lock = threading.Lock()
        self.coverage_cache = None
        self.progress = dict(phase='waiting', processed=0, total=0, generated=0, reused=0, failed=0, error=None, finished_at=None)
        with self.db() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript('''
                CREATE TABLE IF NOT EXISTS fingerprints (
                    id TEXT PRIMARY KEY, version TEXT, algorithm INTEGER,
                    sha TEXT, dhash TEXT, aspect REAL, sample BLOB, visual INTEGER,
                    size INTEGER, mtime INTEGER, paired INTEGER NOT NULL DEFAULT 0);
                CREATE INDEX IF NOT EXISTS fp_sha ON fingerprints(sha);
                CREATE TABLE IF NOT EXISTS bands (band INTEGER, value TEXT, id TEXT,
                    PRIMARY KEY(band,value,id));
                CREATE INDEX IF NOT EXISTS band_id ON bands(id);
                CREATE TABLE IF NOT EXISTS pairs (
                    key TEXT PRIMARY KEY, a TEXT, av TEXT, b TEXT, bv TEXT,
                    kind TEXT, distance INTEGER, detected REAL);
                CREATE INDEX IF NOT EXISTS pair_recent ON pairs(detected DESC);
                CREATE INDEX IF NOT EXISTS pair_a ON pairs(a);
                CREATE INDEX IF NOT EXISTS pair_b ON pairs(b);
                CREATE TABLE IF NOT EXISTS decisions (
                    user_id INTEGER, pair_key TEXT, PRIMARY KEY(user_id,pair_key));
            ''')
            db.commit()
        self.routes()

    def db(self):
        connection = sqlite3.connect(self.path, timeout=15)
        connection.row_factory = sqlite3.Row
        return closing(connection)

    def snapshot(self):
        with self.state['lock']:
            # Catalog mutations publish a replacement dictionary.
            return self.state['items']

    def update(self, **values):
        with self.mutex:
            self.progress.update(values)

    def schedule(self):
        self.event.set()

    def start(self):
        threading.Thread(target=self.worker, daemon=True, name='duplicate-index').start()
        self.schedule()

    def worker(self):
        while True:
            self.event.wait()
            self.event.clear()
            try:
                self.run_once()
            except Exception:
                logging.exception('Duplicate indexing failed')
                self.update(phase='error', error='查重失败，请检查 /data 空间、权限及容器日志')

    def checkpoint(self):
        if self.state['status']['running']:
            raise Paused()

    def compute(self, path, background=False):
        # Share the existing decoder budget with thumbnail creation.
        with self.state['thumb_slots']:
            return fingerprint(path, self.checkpoint if background else lambda: None)

    def register(self, item, fp):
        with self.coverage_lock, self.db() as db:
            self.coverage_cache = None
            db.execute('DELETE FROM bands WHERE id=?', (item['id'],))
            db.execute('INSERT OR REPLACE INTO fingerprints(id,version,algorithm,sha,dhash,aspect,sample,visual,size,mtime) VALUES (?,?,?,?,?,?,?,?,?,?)',
                       (item['id'],item['version'],ALGORITHM,fp['sha'],fp['dhash'],fp['aspect'],fp['sample'],fp['visual'],fp['size'],fp['mtime']))
            if fp['visual']:
                db.executemany('INSERT INTO bands VALUES (?,?,?)', [(band,value,item['id']) for band,value in bands(fp['dhash'])])
            db.commit()

    def matches(self, fp, catalog, exclude=None, background=False):
        matches, seen = [], set()
        saturated = False
        with self.db() as db:
            def consider(rows):
                nonlocal saturated
                for row in rows:
                    if background:
                        self.checkpoint()
                    identity = row['id']
                    if identity in seen or identity == exclude:
                        continue
                    seen.add(identity)
                    item = catalog.get(identity)
                    if not item or item['version'] != row['version'] or row['algorithm'] != ALGORITHM:
                        continue
                    match = similarity(fp, row)
                    if match:
                        if len(matches) >= MAX_MATCHES:
                            saturated = True
                            return
                        matches.append(dict(item=item, kind=match[0], distance=match[1]))
            consider(db.execute('SELECT * FROM fingerprints WHERE sha=? ORDER BY id', (fp['sha'],)))
            if fp['visual'] and not saturated:
                terms = bands(fp['dhash'])
                # Hamming <= 6 implies one of seven disjoint bands is identical.
                clauses = ' OR '.join('(band=? AND value=?)' for _ in terms)
                ids = db.execute('SELECT DISTINCT id FROM bands WHERE '+clauses, [v for term in terms for v in term])
                for batch in iter(lambda: ids.fetchmany(128), []):
                    placeholders = ','.join('?' for _ in batch)
                    consider(db.execute('SELECT * FROM fingerprints WHERE id IN ('+placeholders+')', [r[0] for r in batch]))
                    if saturated:
                        break
        return matches, saturated

    def remember_pairs(self, item, matches, keep_user=None):
        with self.db() as db:
            for match in matches:
                other = match['item']
                a,b = sorted((item,other), key=lambda row:row['id'])
                key = hashlib.sha256(json.dumps([a['id'],a['version'],b['id'],b['version'],ALGORITHM]).encode()).hexdigest()
                db.execute('INSERT OR IGNORE INTO pairs VALUES (?,?,?,?,?,?,?,?)',
                           (key,a['id'],a['version'],b['id'],b['version'],match['kind'],match['distance'],time.time()))
                if keep_user is not None:
                    db.execute('INSERT OR IGNORE INTO decisions VALUES (?,?)',(keep_user,key))
            db.commit()

    def run_once(self):
        with self.run_lock:
            while self.state['status']['running']:
                self.update(phase='paused')
                time.sleep(.25)
            with self.state['lock']:
                source = self.state['items']
                catalog = dict(source)
            self.update(phase='running', processed=0, total=len(catalog), generated=0, reused=0, failed=0, error=None, limited=0)
            with self.coverage_lock, self.db() as db:
                self.coverage_cache = None
                known = {r['id']:r for r in db.execute('SELECT id,version,algorithm,paired FROM fingerprints')}
                for identity,row in known.items():
                    if identity not in catalog or catalog[identity]['version'] != row['version'] or row['algorithm'] != ALGORITHM:
                        db.execute('DELETE FROM fingerprints WHERE id=?',(identity,))
                        db.execute('DELETE FROM bands WHERE id=?',(identity,))
                        db.execute('DELETE FROM pairs WHERE a=? OR b=?',(identity,identity))
                db.execute('DELETE FROM decisions WHERE pair_key NOT IN (SELECT key FROM pairs)')
                db.commit()
            generated = reused = failed = limited = 0
            for index,item in enumerate(catalog.values()):
                try:
                    self.checkpoint()
                    old = known.get(item['id'])
                    if old and old['version']==item['version'] and old['algorithm']==ALGORITHM:
                        fp = None
                        if not old['paired']:
                            with self.db() as db:
                                fp = dict(db.execute('SELECT * FROM fingerprints WHERE id=?',(item['id'],)).fetchone())
                        reused += 1
                    else:
                        path = self.state['safe_path'](item['path'])
                        fp = self.compute(path, background=True)
                        version = hashlib.sha256(f"{item['path']}:{fp['size']}:{fp['mtime']}".encode()).hexdigest()[:24]
                        if version != item['version']:
                            raise ValueError('扫描后文件已变化')
                        self.register(item, fp)
                        generated += 1
                    # Existing fingerprints still need pair reconciliation after restart/import.
                    if self.state['items'] is not source:
                        self.schedule()
                        return
                    current = catalog
                    if not (old and old['version']==item['version'] and old['algorithm']==ALGORITHM and old['paired']):
                        matches, capped = self.matches(fp, current, exclude=item['id'], background=True)
                        self.remember_pairs(item, matches)
                        limited += int(capped)
                        with self.db() as db:
                            db.execute('UPDATE fingerprints SET paired=1 WHERE id=? AND version=?',(item['id'],item['version']))
                            db.commit()
                except Paused:
                    self.update(phase='paused')
                    self.schedule()
                    return
                except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                    failed += 1
                self.update(processed=index+1, generated=generated, reused=reused, failed=failed, limited=limited)
                if not (old and old['version']==item['version'] and old['algorithm']==ALGORITHM):
                    time.sleep(.02)  # Yield between newly decoded files.
            self.update(phase='done', finished_at=time.time())

    def status(self):
        with self.mutex:
            result = dict(self.progress)
        result['percent'] = round(result['processed']*100/result['total']) if result['total'] else (100 if result['phase']=='done' else 0)
        if self.state['status']['running'] and result['phase'] in ('running','paused'):
            result['phase']='paused'
        return result

    def coverage(self, catalog):
        # Serialize cache population with fingerprint commits so a concurrent
        # registration cannot leave a stale count cached indefinitely.
        with self.coverage_lock:
            if self.coverage_cache is not None and self.coverage_cache[0] is catalog:
                return dict(self.coverage_cache[1])
            with self.db() as db:
                indexed = sum(r['id'] in catalog and catalog[r['id']]['version']==r['version'] and r['algorithm']==ALGORITHM for r in db.execute('SELECT id,version,algorithm FROM fingerprints'))
            result = dict(indexed=indexed, total=len(catalog), complete=indexed==len(catalog))
            self.coverage_cache = (catalog, result)
            return dict(result)

    def routes(self):
        @self.app.get('/api/duplicates')
        def results():
            try:
                offset=max(0,int(request.args.get('offset',0)))
            except ValueError:
                return jsonify(error='无效分页'),400
            catalog=self.snapshot()
            result=[]
            total=0
            with self.db() as db:
                rows=db.execute('SELECT p.* FROM pairs p WHERE NOT EXISTS (SELECT 1 FROM decisions d WHERE d.pair_key=p.key AND d.user_id=?) ORDER BY p.detected DESC,p.key',(g.user['id'],))
                for row in rows:
                    a,b=catalog.get(row['a']),catalog.get(row['b'])
                    if not a or not b or a['version']!=row['av'] or b['version']!=row['bv']:
                        continue
                    if offset<=total<offset+20:
                        result.append(dict(key=row['key'],kind=row['kind'],distance=row['distance'],detected=row['detected'],items=[a,b]))
                    total+=1
            return jsonify(status=self.status(),items=result,total=total,coverage=self.coverage(catalog))

        @self.app.post('/api/duplicates/keep')
        def keep():
            data=request.get_json(silent=True)
            key=data.get('key') if isinstance(data,dict) else None
            if not isinstance(key,str):
                return jsonify(error='无效查重结果'),400
            with self.db() as db:
                if not db.execute('SELECT 1 FROM pairs WHERE key=?',(key,)).fetchone():
                    return jsonify(error='结果已失效，请刷新'),404
                db.execute('INSERT OR IGNORE INTO decisions VALUES (?,?)',(g.user['id'],key))
                db.commit()
            return jsonify(ok=True)


def install_duplicates(app, state):
    service=Duplicates(app,state)
    app.extensions['duplicates']=service
    return service
