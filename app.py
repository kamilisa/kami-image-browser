import hashlib
from bisect import bisect_left
import re
import json
import logging
import math
import os
import threading
import uuid
import time
import sqlite3
from contextlib import closing, ExitStack
from collections import Counter
from png_metadata import open_png_metadata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_file, g
from PIL import Image, ImageOps, UnidentifiedImageError
from waitress import serve
from accounts import install_accounts

app = Flask(__name__, static_folder="static")

@app.get('/favicon.ico')
def favicon():
    return app.send_static_file('favicon.ico')

PHOTO_DIR = Path(os.environ.get("PHOTO_DIR", "/photos")).resolve()
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
get_scan_mode = install_accounts(app, DATA_DIR)
THUMBS = DATA_DIR / "thumbnails"
THUMBS.mkdir(exist_ok=True)
INDEX = DATA_DIR / "index.json"
TAG_DB = DATA_DIR / 'tags.sqlite3'
with closing(sqlite3.connect(TAG_DB)) as con:
    con.execute('CREATE TABLE IF NOT EXISTS tags(image_id TEXT, tag TEXT, PRIMARY KEY(image_id,tag))')
    if 'tag_key' not in {row[1] for row in con.execute('PRAGMA table_info(tags)')}:
        con.execute('ALTER TABLE tags ADD COLUMN tag_key TEXT')
        con.executemany('UPDATE tags SET tag_key=? WHERE image_id=? AND tag=?', [(tag.casefold(), identity, tag) for identity, tag in con.execute('SELECT image_id,tag FROM tags').fetchall()])
    con.execute('CREATE INDEX IF NOT EXISTS tags_by_key ON tags(tag_key,image_id)')
    con.commit()

def with_tags(rows):
    if not rows:
        return []
    mapping={row['id']:[] for row in rows}
    with closing(sqlite3.connect(TAG_DB)) as con:
        for identity, tag in con.execute('SELECT image_id,tag FROM tags WHERE image_id IN ('+','.join('?' for _ in mapping)+') ORDER BY tag',list(mapping)):
            mapping[identity].append(tag)
    return [dict(row,tags=mapping[row['id']]) for row in rows]

def popular_tags(con):
    with lock:
        identities = json.dumps(list(items))
    return [dict(tag=tag, count=count) for tag, count in con.execute('''
        SELECT tag, COUNT(*) AS uses FROM tags
        WHERE image_id IN (SELECT value FROM json_each(?))
        GROUP BY tag ORDER BY uses DESC, tag LIMIT 8
    ''', (identities,))]

@app.get('/api/tags/popular')
def list_popular_tags():
    with closing(sqlite3.connect(TAG_DB, timeout=15)) as con:
        return jsonify(items=popular_tags(con))


@app.route('/api/image/<identity>/tags',methods=['GET','POST'])
def image_tags(identity):
    with lock:
        if identity not in items:
            abort(404)
    with closing(sqlite3.connect(TAG_DB,timeout=15)) as con:
        if request.method=='POST':
            data=request.get_json()
            tag=data.get('tag') if isinstance(data,dict) else None
            action=data.get('action','add') if isinstance(data,dict) else None
            if not isinstance(tag,str) or not 1<=len(tag.strip())<=40 or action not in ('add','remove'):
                return jsonify(error='标签需为 1–40 个字符'),400
            tag=tag.strip()
            with con:
                con.execute('BEGIN IMMEDIATE')
                existing=[r[0] for r in con.execute('SELECT tag FROM tags WHERE image_id=?',(identity,))]
                if action=='add':
                    if tag not in existing and len(existing)>=20:
                        return jsonify(error='每张图片最多 20 个标签'),400
                    con.execute('INSERT OR IGNORE INTO tags(image_id,tag,tag_key) VALUES(?,?,?)',(identity,tag,tag.casefold()))
                else:
                    con.execute('DELETE FROM tags WHERE image_id=? AND tag=?',(identity,tag))
        return jsonify(tags=[r[0] for r in con.execute('SELECT tag FROM tags WHERE image_id=? ORDER BY tag',(identity,))], popular=popular_tags(con))
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
lock = threading.Lock()
thumb_locks = [threading.Lock() for _ in range(32)]
# Limit decoded image memory and CPU pressure on small NAS devices.
thumb_slots = threading.BoundedSemaphore(min(2, app.extensions['scan_workers']()['effective_workers']))
list_cache_source = None
list_cache = {}
TRASH_NAME = '.gallery-trash'

def excluded_directory(name):
    return name.startswith('@') or name == TRASH_NAME

def excluded_image_path(relative):
    return any(excluded_directory(part) for part in Path(relative).parts[:-1])

def retained_trash_ids():
    ids = set()
    root = PHOTO_DIR / TRASH_NAME
    if root.is_symlink():
        raise OSError('Unsafe trash directory; skip tag cleanup')
    for meta in root.glob('*/meta.json') if root.is_dir() else []:
        try:
            row = json.loads(meta.read_text(encoding='utf-8'))
            if isinstance(row.get('id'), str):
                ids.add(row['id'])
        except (OSError, ValueError, TypeError):
            raise OSError('Unreadable trash metadata; skip tag cleanup')
    return ids

def cleanup_orphan_tags(valid_ids):
    keep = valid_ids | retained_trash_ids()
    with closing(sqlite3.connect(TAG_DB, timeout=15)) as con:
        with con:
            con.execute('CREATE TEMP TABLE retained_ids(id TEXT PRIMARY KEY)')
            con.executemany('INSERT INTO retained_ids VALUES (?)', ((identity,) for identity in keep))
            con.execute('DELETE FROM tags WHERE NOT EXISTS (SELECT 1 FROM retained_ids WHERE id=tags.image_id)')

items = {}
index_needs_cleanup = False
status = {"running": False, "found": 0, "skipped": 0, "error": None, "scanned": False,
          "added": 0, "updated": 0, "reused": 0, "removed": 0}
try:
    saved = json.loads(INDEX.read_text(encoding="utf-8"))
    items = {row["id"]: row for row in saved if not excluded_image_path(row["path"])}
    index_needs_cleanup = len(items) != len(saved)
    status.update(found=len(items), scanned=True)
except (OSError, ValueError, KeyError, TypeError):
    pass


def safe_path(relative):
    if excluded_image_path(relative):
        raise ValueError('Excluded directory')
    candidate = PHOTO_DIR / relative
    # Do not follow symlinks, even if they currently resolve inside the gallery.
    if Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise ValueError("Invalid path")
    cursor = candidate
    while cursor != PHOTO_DIR:
        if cursor.is_symlink():
            raise ValueError("Symbolic links are excluded")
        cursor = cursor.parent
    resolved = candidate.resolve()
    if not resolved.is_relative_to(PHOTO_DIR):
        raise ValueError("Outside photo directory")
    return resolved


def valid_history_folder(path):
    if path and (path.startswith('/') or '\\' in path or any(part in ('', '.', '..') for part in path.split('/'))):
        return False
    try:
        return safe_path(path).is_dir()
    except (OSError, ValueError):
        return False


app.extensions['valid_history_folder'] = valid_history_folder


def scan(mode="incremental"):
    global items, index_needs_cleanup
    scan_workers = app.extensions['scan_workers']()['effective_workers']
    result = {}
    skipped = 0
    started = time.perf_counter()
    last_progress = started
    counts = dict(added=0, updated=0, reused=0, removed=0)
    with lock:
        previous = dict(items)
    try:
        if not PHOTO_DIR.is_dir():
            raise OSError("图片目录不存在，请检查部署时的目录映射。")
        def walk_error(error):
            nonlocal skipped
            skipped += 1
            raise error

        def inspect_image(path):
            try:
                name = path.name
                relative = path.relative_to(PHOTO_DIR).as_posix()
                path = safe_path(relative)
                stat = path.stat()
                identity = hashlib.sha256(relative.encode()).hexdigest()
                version = hashlib.sha256(f"{relative}:{stat.st_size}:{stat.st_mtime_ns}".encode()).hexdigest()[:24]
                old = previous.get(identity)
                if mode != "full" and old and old.get("version") == version:
                    return old, 'reused'
                else:
                    with Image.open(path) as picture:
                        width, height = picture.size
                        if picture.format == 'PNG':
                            with open_png_metadata(path) as metadata:
                                orientation = metadata.getexif().get(274)
                        else:
                            orientation = picture.getexif().get(274)
                        if orientation in (5, 6, 7, 8):
                            width, height = height, width
                        row = dict(id=identity, name=name, path=relative, width=width, height=height, size=stat.st_size, version=version, scanned_at=old.get('scanned_at', 0) if old else time.time())
                        if old and old.get('source'):
                            row['source'] = old['source']
                        if old and old.get('page_url'):
                            row['page_url'] = old['page_url']
                    return row, 'updated' if old else 'added'
            except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError, SyntaxError):
                return None, 'skipped'

        # Bounded batches avoid queuing the entire library in memory.
        def consume(batch, pool):
            nonlocal skipped, last_progress
            for row, outcome in pool.map(inspect_image, batch):
                if row is None:
                    skipped += 1
                else:
                    result[row['id']] = row
                    counts[outcome] += 1
                now = time.perf_counter()
                if now - last_progress >= 0.2:
                    with lock:
                        status.update(found=len(result), skipped=skipped, elapsed_seconds=round(now-started, 2), **counts)
                    last_progress = now

        with ThreadPoolExecutor(max_workers=scan_workers, thread_name_prefix='photo-scan') as pool:
            batch = []
            for directory, folders, files in os.walk(PHOTO_DIR, followlinks=False, onerror=walk_error):
                folders[:] = [f for f in folders if not excluded_directory(f) and not (Path(directory) / f).is_symlink()]
                for name in files:
                    path = Path(directory) / name
                    if path.suffix.lower() in EXTENSIONS:
                        batch.append(path)
                    if len(batch) >= scan_workers * 8:
                        consume(batch, pool)
                        batch.clear()
            consume(batch, pool)
        counts["removed"] = len(previous.keys() - result.keys())
        changed = index_needs_cleanup or mode == 'full' or any(counts[key] for key in ('added','updated','removed')) or not INDEX.exists()
        if changed:
            temporary = INDEX.with_suffix(".tmp")
            temporary.write_text(json.dumps(list(result.values()), ensure_ascii=False), encoding="utf-8")
            temporary.replace(INDEX)
            index_needs_cleanup = False
        with lock:
            if changed:
                items = result
            status.update(scanned=True)
        # Never remove associations after an incomplete scan or before index commit.
        if not skipped:
            cleanup_orphan_tags(set(result))
        if changed:
            keep = {f"{row['version']}{suffix}.jpg" for row in result.values() for suffix in ("-thumb-v2", "-preview", "-full")}
            # Same fixed lock ordering everywhere avoids cleanup/generation races.
            with ExitStack() as stack:
                for stripe in thumb_locks:
                    stack.enter_context(stripe)
                for cached in THUMBS.glob("*.jpg"):
                    if cached.name not in keep or mode == "full":
                        cached.unlink(missing_ok=True)
    except Exception:
        logging.exception("Gallery scan failed")
        with lock:
            status["error"] = "扫描失败，请检查图片目录的访问权限及缓存目录的可写权限。"
    finally:
        with lock:
            status.update(running=False, found=len(result), skipped=skipped,
                          elapsed_seconds=round(time.perf_counter()-started, 3), workers=scan_workers, **counts)
        if 'duplicates' in app.extensions:
            app.extensions['duplicates'].schedule()


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.get("/api/status")
def get_status():
    with lock:
        return jsonify(dict(status, total=len(items)))


@app.post("/api/scan")
def start_scan():
    # A JSON-only request prevents ordinary cross-site HTML forms triggering scans.
    if not request.is_json:
        abort(415)
    with lock:
        if status["running"]:
            return jsonify(error="扫描正在进行"), 409
        status.update(running=True, found=0, skipped=0, error=None,
                      added=0, updated=0, reused=0, removed=0)
    mode = get_scan_mode() if g.user['admin'] else 'incremental'
    threading.Thread(target=scan, args=(mode,), daemon=True).start()
    return jsonify(started=True), 202


@app.get("/api/images")
@app.post('/api/images/folders')
@app.post("/api/images/random")
def list_images():
    try:
        offset = max(0, int(request.args.get("offset", 0)))
        limit = min(100, max(1, int(request.args.get("limit", 48))))
    except ValueError:
        abort(400)
    query = request.args.get("q", "").casefold()
    tag_search = request.args.get('search_type') == 'tags'
    matching_ids = None
    if tag_search:
        wanted = {t.strip().casefold() for t in query.replace('，', ',').split(',') if t.strip()}
        if wanted:
            with closing(sqlite3.connect(TAG_DB)) as con:
                matching_ids = {row[0] for row in con.execute(
                    'SELECT image_id FROM tags WHERE tag_key IN (' + ','.join('?' for _ in wanted) +
                    ') GROUP BY image_id HAVING COUNT(DISTINCT tag_key)=?', [*wanted, len(wanted)])}
    sort = request.args.get("sort", "name")
    random_mode = request.path.endswith('/random') or (request.path.endswith('/folders') and sort == 'random')
    excluded = set()
    folders = None
    exact_folders = False
    excluded_folders = []
    if request.path.endswith('/folders'):
        payload = request.get_json()
        folders = payload.get('folders') if isinstance(payload, dict) else None
        if not isinstance(folders, list) or not folders or not all(isinstance(f, str) for f in folders):
            abort(400)
        excluded_folders = payload.get('excluded_folders', [])
        exact_folders = payload.get('exact_folders', False)
        if type(exact_folders) is not bool:
            abort(400)
        if not isinstance(excluded_folders, list) or not all(isinstance(f, str) for f in excluded_folders):
            abort(400)
        for folder in folders + excluded_folders:
            if folder.startswith('/') or '..' in folder.split('/') or '\\' in folder or any(excluded_directory(part) for part in folder.split('/')):
                abort(400)
    if random_mode:
        payload = request.get_json()
        if not isinstance(payload, dict) or not isinstance(payload.get('exclude', []), list):
            abort(400)
        values = payload.get('exclude', [])
        if not all(isinstance(value, str) for value in values):
            abort(400)
        excluded = set(values)
    # Immutable snapshots are reused until scan/import/delete replaces the catalog.
    global list_cache_source, list_cache
    ordering = 'random' if random_mode else sort if sort in ('date', 'size') else 'name'
    def natural(value):
        return tuple((1, int(part)) if part.isdecimal() else (0, part) for part in re.split(r'(\d+)', value.casefold()))
    key = (lambda row: row.get('scanned_at', 0)) if ordering == 'date' else (lambda row: row.get('size', 0)) if ordering == 'size' else (lambda row: (natural(row['name']), row['path'].casefold(), row['path']))
    filtered = bool(excluded_folders) or exact_folders or matching_ids is not None or (query and not tag_search) or (folders is not None and '' not in folders)
    with lock:
        snapshot = items
        if list_cache_source is not snapshot:
            list_cache_source = snapshot
            list_cache = {'random': tuple(snapshot.values()), 'revision': uuid.uuid4().hex}
        revision = list_cache['revision']
        cached = list_cache.get(ordering)
        base = list_cache['random']
    # Expensive filtering/sorting stays outside the shared catalog lock.
    if cached is not None:
        rows = cached
        if matching_ids is not None:
            rows = [row for row in rows if row['id'] in matching_ids]
    elif matching_ids is not None:
        rows = [snapshot[identity] for identity in matching_ids if identity in snapshot]
    else:
        if not random_mode:
            cached = tuple(sorted(base, key=key, reverse=ordering in ('date', 'size')))
            with lock:
                if list_cache_source is snapshot and items is snapshot:
                    list_cache[ordering] = cached
        rows = cached if cached is not None else base
    if query and not tag_search:
        rows = [row for row in rows if query in row['path'].casefold()]
    if folders is not None and exact_folders:
        selected = set(folders)
        rows = [row for row in rows if row['path'].rpartition('/')[0] in selected]
    elif folders is not None and '' not in folders:
        prefixes = tuple(folder.rstrip('/') + '/' for folder in folders)
        rows = [row for row in rows if row['path'].startswith(prefixes)]
    if excluded_folders:
        prefixes = tuple(folder.rstrip('/') + '/' for folder in excluded_folders)
        rows = [] if '' in excluded_folders else [row for row in rows if not row['path'].startswith(prefixes)]
    if not random_mode and cached is None:
        rows = tuple(sorted(rows, key=key, reverse=ordering in ('date','size')))
        if not filtered:
            with lock:
                # Never install an old sort into a newer catalog's cache.
                if list_cache_source is snapshot and items is snapshot:
                    list_cache[ordering] = rows
    total = len(rows)
    adjacent = request.args.get('adjacent')
    if adjacent is not None:
        if ordering != 'name' or request.args.get('direction') not in ('previous', 'next'):
            return jsonify(error='无效切图请求'), 400
        current = snapshot.get(adjacent)
        if current is None:
            return jsonify(item=None)
        position = bisect_left(rows, key(current), key=key)
        if position >= total or rows[position]['id'] != adjacent:
            return jsonify(item=None)
        position += -1 if request.args['direction'] == 'previous' else 1
        return jsonify(item=with_tags([rows[position]])[0] if 0 <= position < total else None)
    if random_mode:
        import random
        if excluded and not exact_folders and not excluded_folders and matching_ids is None and (not query or tag_search) and (folders is None or '' in folders):
            # For an unfiltered catalog, count exclusions via hash lookup rather
            # than rebuilding a library-sized list on every 50-image page.
            remaining = total - sum(identity in snapshot for identity in excluded)
            if remaining > total // 4 and remaining >= 50:
                chosen = set()
                selected = []
                attempts = 0
                # Never let unlucky rejection sampling monopolize a worker.
                while len(selected) < 50 and attempts < 1000:
                    attempts += 1
                    row = rows[random.randrange(total)]
                    if row['id'] not in excluded and row['id'] not in chosen:
                        chosen.add(row['id'])
                        selected.append(row)
                if len(selected) < 50:
                    available = [row for row in rows if row['id'] not in excluded and row['id'] not in chosen]
                    selected.extend(random.sample(available, min(50-len(selected), len(available))))
            else:
                available = [row for row in rows if row['id'] not in excluded]
                selected = random.sample(available, min(50, remaining))
        else:
            if excluded:
                rows = [row for row in rows if row['id'] not in excluded]
            remaining = len(rows)
            selected = random.sample(rows, min(50, remaining))
        return jsonify(items=with_tags(selected), total=total, remaining=remaining-len(selected), revision=revision)
    return jsonify(items=with_tags(rows[offset:offset + limit]), total=len(rows), revision=revision)


@app.get('/api/folders')
def folder_tree():
    directories = {''}
    inaccessible = []
    def walk_error(error):
        inaccessible.append(True)
    if not PHOTO_DIR.is_dir():
        return jsonify(error='图片目录不可用，请检查挂载'), 409
    for directory, children, _ in os.walk(PHOTO_DIR, followlinks=False, onerror=walk_error):
        children[:] = [name for name in children if not excluded_directory(name) and not (Path(directory)/name).is_symlink()]
        for name in children:
            directories.add((Path(directory)/name).relative_to(PHOTO_DIR).as_posix())
    counts = {}
    with lock:
        paths = [row['path'] for row in items.values() if not excluded_image_path(row['path'])]
    # Aggregate direct parents first; walk ancestors once per distinct folder.
    for folder, count in Counter(path.rpartition('/')[0] for path in paths).items():
        while True:
            counts[folder] = counts.get(folder, 0) + count
            directories.add(folder)
            if not folder:
                break
            folder = folder.rpartition('/')[0]
    return jsonify(folders=[dict(path=p, count=counts.get(p,0)) for p in sorted(directories)], partial=bool(inaccessible))


@app.get("/api/image/<identity>/<kind>")
def image_file(identity, kind):
    if kind not in ("thumb", "preview", "original", "full"):
        abort(404)
    with lock:
        row = items.get(identity)
    if not row:
        abort(404)
    try:
        path = safe_path(row["path"])
        if not path.is_file():
            abort(404)
        if kind == "original":
            return send_file(path, conditional=True, as_attachment=True, download_name=path.name)
        if kind == 'full':
            if path.suffix.lower() in ('.jpg','.jpeg','.png','.webp','.gif','.bmp'):
                return send_file(path, conditional=True)
            target = THUMBS / f"{row['version']}-full.jpg"
            with thumb_locks[int(row['version'][:8], 16) % len(thumb_locks)]:
                if not target.exists():
                    temporary = THUMBS / f"{uuid.uuid4().hex}.tmp"
                    try:
                        with thumb_slots, Image.open(path) as photo:
                            photo = ImageOps.exif_transpose(photo)
                            photo.convert('RGB').save(temporary, 'JPEG', quality=92)
                        temporary.replace(target)
                    finally:
                        temporary.unlink(missing_ok=True)
                return send_file(target, mimetype='image/jpeg', conditional=True)
        # Browser-friendly JPEG thumbnails also support TIFF/BMP originals.
        size = 480 if kind == "thumb" else 1920
        target = THUMBS / f"{row['version']}{'-preview' if kind == 'preview' else '-thumb-v2'}.jpg"
        with thumb_locks[int(row['version'][:8], 16) % len(thumb_locks)]:
            if not target.exists():
                with thumb_slots, Image.open(path) as photo:
                    # Shrink before transpose so JPEG draft decoding can avoid full-size pixels.
                    bounds = (size, size)
                    if kind == 'thumb':
                        rotated = photo.getexif().get(274) in (5, 6, 7, 8)
                        width, height = photo.size[::-1] if rotated else photo.size
                        scale = min(1, 480 / width, 8192 / height, (2_000_000 / (width * height)) ** .5)
                        bounds = (max(1, int(width * scale)), max(1, int(height * scale)))
                        if rotated:
                            bounds = bounds[::-1]
                    photo.thumbnail(bounds, Image.Resampling.LANCZOS)
                    photo = ImageOps.exif_transpose(photo)
                    if 'A' in photo.getbands() or 'transparency' in photo.info:
                        rgba = photo.convert("RGBA")
                        background = Image.new("RGB", rgba.size, "#f2f3f5")
                        background.paste(rgba, mask=rgba.getchannel("A"))
                    else:
                        background = photo if photo.mode == 'RGB' else photo.convert('RGB')
                    temporary = THUMBS / f"{uuid.uuid4().hex}.tmp"
                    try:
                        background.save(temporary, format="JPEG", quality=85)
                        temporary.replace(target)
                    finally:
                        temporary.unlink(missing_ok=True)
            return send_file(target, mimetype="image/jpeg", conditional=True)
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError, SyntaxError):
        abort(404)


@app.get('/api/image/<identity>/metadata')
def image_metadata(identity):
    from metadata import read_metadata
    with lock:
        row = items.get(identity)
    if not row:
        abort(404)
    try:
        return jsonify(read_metadata(safe_path(row['path'])))
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return jsonify(error='无法读取元数据，请确认原图存在且文件完整'), 409

def trash_root():
    root = PHOTO_DIR / TRASH_NAME
    if root.is_symlink():
        abort(400)
    return root


def trash_entry(key):
    if len(key) != 32 or any(c not in '0123456789abcdef' for c in key):
        abort(404)
    entry = trash_root() / key
    if entry.is_symlink():
        abort(400)
    return entry


def require_admin():
    if not g.user['admin']:
        abort(403)


def purge_trash_entry(entry, row):
    """Shared permanent deletion, called under the gallery lock."""
    image = entry/'image'
    if entry.is_symlink() or image.is_symlink() or (entry/'meta.json').is_symlink():
        raise ValueError('Unsafe trash entry')
    # Validate metadata before deleting any file.
    path = safe_path(row['path'])
    identity = row['id']
    image.unlink(missing_ok=True)
    (entry/'meta.json').unlink()
    entry.rmdir()
    try:
        retained = retained_trash_ids()
    except OSError:
        logging.exception('Trash item deleted; tag cleanup skipped due to unreadable remaining metadata')
        return
    if identity not in items and identity not in retained and not path.exists():
        with closing(sqlite3.connect(TAG_DB, timeout=15)) as con:
            con.execute('DELETE FROM tags WHERE image_id=?', (identity,))
            con.commit()


def cleanup_expired_trash(now=None):
    from werkzeug.exceptions import HTTPException
    cutoff = (time.time() if now is None else now) - app.extensions['trash_retention_days']() * 86400
    removed = 0
    root = PHOTO_DIR / TRASH_NAME
    if root.is_symlink() or not root.exists():
        return removed
    for entry in list(root.iterdir()):
        with lock:
            if status['running']:
                break
            try:
                if (len(entry.name) != 32 or any(c not in '0123456789abcdef' for c in entry.name)
                        or entry.is_symlink() or not entry.is_dir() or (entry/'meta.json').is_symlink()
                        or (entry/'image').is_symlink()):
                    continue
                row = json.loads((entry/'meta.json').read_text(encoding='utf-8'))
                deleted = row.get('deleted_at') if isinstance(row, dict) else None
                if type(deleted) not in (int, float) or not math.isfinite(deleted) or deleted <= 0 or deleted >= cutoff:
                    continue
                purge_trash_entry(entry, row)
                removed += 1
            except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, HTTPException):
                logging.exception('Automatic trash cleanup skipped an invalid or inaccessible entry')
    return removed


def trash_cleanup_worker():
    while True:
        try:
            with app.app_context():
                cleanup_expired_trash()
        except Exception:
            logging.exception('Automatic trash cleanup failed; will retry in one day')
        threading.Event().wait(86400)


@app.post('/api/image/<identity>/trash')
def move_to_trash(identity):
    global items
    require_admin()
    with lock:
        if status['running']:
            return jsonify(error='扫描进行中，请结束后再删除'), 409
        row = items.get(identity)
        if not row:
            abort(404)
        expected = (request.get_json(silent=True) or {}).get('version')
        if expected is not None and row['version'] != expected:
            return jsonify(error='图片已发生变化，请刷新查重结果后重试'),409
        entry = None
        moved = False
        try:
            source = safe_path(row['path'])
            if not source.is_file():
                return jsonify(error='原图已不存在，请重新扫描'), 404
            key = uuid.uuid4().hex
            entry = trash_entry(key)
            entry.mkdir(parents=True)
            (entry / 'meta.json').write_text(json.dumps(dict(row, deleted_at=time.time()),ensure_ascii=False),encoding='utf-8')
            source.rename(entry / 'image')
            moved = True
            remaining = {k:v for k,v in items.items() if k != identity}
            temp = INDEX.with_suffix('.delete.tmp')
            temp.write_text(json.dumps(list(remaining.values()),ensure_ascii=False),encoding='utf-8')
            temp.replace(INDEX)
            items = remaining
            return jsonify(ok=True)
        except (OSError, ValueError):
            if moved:
                try:
                    (entry / 'image').rename(source)
                except OSError:
                    logging.exception('Trash rollback failed; image remains in trash')
            if entry and entry.exists() and not (entry / 'image').exists():
                (entry / 'meta.json').unlink(missing_ok=True)
                entry.rmdir()
            return jsonify(error='无法移入回收站：请确认 /photos 可写、原图存在且目录权限正确'), 409


@app.get('/api/trash')
def list_trash():
    require_admin()
    rows=[]
    root=trash_root()
    try:
        for entry in root.iterdir() if root.exists() else []:
            if entry.is_symlink() or not entry.is_dir() or (entry/'meta.json').is_symlink():
                continue
            try:
                row=json.loads((entry/'meta.json').read_text(encoding='utf-8'))
                if (entry/'image').is_file() and not (entry/'image').is_symlink():
                    rows.append(dict(row, trash_id=entry.name))
            except (OSError, ValueError):
                continue
    except OSError:
        return jsonify(error='无法读取回收站'),403
    rows.sort(key=lambda r:r['deleted_at'],reverse=True)
    return jsonify(items=rows)


@app.get('/api/trash/<key>/preview')
def trash_preview(key):
    require_admin()
    from io import BytesIO
    path=trash_entry(key)/'image'
    if path.is_symlink():
        abort(400)
    try:
        with Image.open(path) as photo:
            photo=ImageOps.exif_transpose(photo)
            photo.thumbnail((1600,1600))
            buffer=BytesIO()
            photo.convert('RGB').save(buffer,'JPEG',quality=85)
            buffer.seek(0)
        return send_file(buffer,mimetype='image/jpeg')
    except (OSError, ValueError, Image.DecompressionBombError):
        abort(404)


@app.post('/api/trash/<key>/<action>')
def trash_action(key,action):
    require_admin()
    if action not in ('restore','purge'):
        abort(404)
    with lock:
        if status['running']:
            return jsonify(error='扫描进行中，请稍后再操作'),409
        entry=trash_entry(key)
        image=entry/'image'
        if image.is_symlink() or (entry/'meta.json').is_symlink():
            abort(400)
        try:
            row=json.loads((entry/'meta.json').read_text(encoding='utf-8'))
            if action=='restore':
                target=safe_path(row['path'])
                if target.exists():
                    return jsonify(error='原位置已有同名文件，恢复不会覆盖它'),409
                target.parent.mkdir(parents=True,exist_ok=True)
                image.rename(target)
            else:
                if request.get_json().get('confirm') != key:
                    return jsonify(error='请确认永久删除'),400
                purge_trash_entry(entry, row)
                return jsonify(ok=True)
            (entry/'meta.json').unlink()
            entry.rmdir()
            return jsonify(ok=True)
        except (OSError,ValueError):
            return jsonify(error='操作失败，请检查回收站及图片目录权限'),409


@app.get('/api/extension/package')
def extension_package():
    from io import BytesIO
    from zipfile import ZipFile, ZIP_DEFLATED
    buffer = BytesIO()
    root = Path(__file__).parent / 'extension'
    with ZipFile(buffer, 'w', ZIP_DEFLATED) as archive:
        for path in sorted(root.iterdir()):
            if path.is_file() and path.suffix in ('.json', '.js', '.html', '.png', '.md'):
                archive.write(path, path.name)
    buffer.seek(0)
    return send_file(buffer, mimetype='application/zip', as_attachment=True, download_name='palm-world-chrome.zip')

from backup import install_backup
from moving import install_moving
install_moving(app, globals())
install_backup(app, globals())

from duplicates import install_duplicates
install_duplicates(app, globals())

from scraper import install_scraper
install_scraper(app, globals())

if __name__ == "__main__":
    app.extensions['duplicates'].start()
    threading.Thread(target=trash_cleanup_worker, name='trash-cleanup', daemon=True).start()
    serve(app, host="0.0.0.0", port=8080, threads=8)
