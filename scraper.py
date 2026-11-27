import hashlib
import logging
import sqlite3
import http.client
import ipaddress
import json
import re
import shutil
import socket
import ssl
import threading
import time
import uuid
import base64
from pathlib import Path
from urllib.parse import urlsplit, urljoin, unquote
from flask import request, jsonify, g, abort, send_file
from duplicates import similarity
from PIL import Image

MAX_BYTES = 32 * 1024 * 1024
FORMATS = {'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp', 'GIF': '.gif', 'BMP': '.bmp', 'TIFF': '.tif'}

def source_homepage(url):
    parts = urlsplit(url)
    host = (parts.hostname or '').lower()
    path = [unquote(p) for p in parts.path.split('/') if p]
    if host in ('twitter.com', 'www.twitter.com', 'x.com', 'www.x.com') and path:
        user = path[0].lstrip('@')
        if user not in ('home', 'i', 'explore', 'search', 'hashtag'):
            return f'https://x.com/{user}'
    if host in ('pixiv.net', 'www.pixiv.net'):
        if len(path) >= 2 and path[0] == 'users' and path[1].isdigit():
            return f'https://www.pixiv.net/users/{path[1]}'
        if len(path) >= 2 and path[0] == 'artworks' and path[1].isdigit():
            return f'https://www.pixiv.net/artworks/{path[1]}'
    return None


def download(url, target):
    deadline = time.monotonic() + 60
    for _ in range(6):
        parts = urlsplit(url)
        if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username or parts.password:
            raise ValueError('仅支持 HTTP / HTTPS 图片直链')
        port = parts.port or (443 if parts.scheme == 'https' else 80)
        addresses = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise ValueError('请使用公网图片地址，不支持本机或内网地址')
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ValueError('下载超时')
        conn = http.client.HTTPConnection(parts.hostname, port, timeout=min(15, remaining))
        try:
            # Connect to the validated IP, retaining the hostname for TLS and Host.
            sock = socket.create_connection((addresses[0][4][0], port), timeout=min(15, remaining))
            conn.sock = sock
            if parts.scheme == 'https':
                conn.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=parts.hostname)
            path = parts.path or '/'
            if parts.query:
                path += '?' + parts.query
            conn.request('GET', path, headers={'User-Agent': 'GalleryImageImporter/1.0', 'Accept': 'image/*', 'Accept-Encoding': 'identity'})
            response = conn.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                location = response.getheader('Location')
                if not location:
                    raise ValueError('图片地址跳转无效')
                url = urljoin(url, location)
                continue
            if response.status != 200:
                raise ValueError(f'图片服务器返回 HTTP {response.status}')
            if int(response.getheader('Content-Length', '0')) > MAX_BYTES:
                raise ValueError('单张图片不能超过 32 MB')
            size = 0
            with target.open('wb') as output:
                while True:
                    if time.monotonic() > deadline:
                        raise ValueError('下载超时')
                    chunk = response.read(65536)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise ValueError('单张图片不能超过 32 MB')
                    output.write(chunk)
            return url
        finally:
            conn.close()
    raise ValueError('图片地址跳转过多')


def install_scraper(app, state):
    staging = state['DATA_DIR'] / 'imports'
    staging.mkdir(exist_ok=True)
    for old in staging.glob('*.part'):
        old.unlink(missing_ok=True)
    pending = {}
    dedup = app.extensions['duplicates']
    guard = threading.Lock()
    slots = threading.BoundedSemaphore(2)

    def cleanup():
        for token, row in list(pending.items()):
            if row['expires'] < time.time():
                row['file'].unlink(missing_ok=True)
                del pending[token]

    def body():
        value = request.get_json(silent=True)
        if not isinstance(value, dict):
            abort(400)
        return value

    @app.post('/api/scrape/download')
    def fetch_image():
        data = body()
        url = data.get('url')
        if not isinstance(url, str) or not 1 <= len(url.strip()) <= 4096:
            return jsonify(error='请输入有效图片地址'), 400
        if not slots.acquire(blocking=False):
            return jsonify(error='下载繁忙，请稍后重试'), 429
        token = uuid.uuid4().hex
        target = staging / (token + '.part')
        try:
            with guard:
                cleanup()
                if len(pending) >= 100 or sum(r['owner'] == g.user['username'] for r in pending.values()) >= 20:
                    raise ValueError('待保存图片已达上限，请先保存或取消')
            source = source_homepage(url.strip())
            final_url = download(url.strip(), target)
            with Image.open(target) as pic:
                extension = FORMATS.get(pic.format)
                if not extension:
                    raise ValueError('图片格式不受支持')
                width, height = pic.size
                if width * height > 40_000_000:
                    raise ValueError('图片不能超过 4000 万像素')
                pic.verify()
            with Image.open(target) as pic:
                if pic.getexif().get(274) in (5, 6, 7, 8):
                    width, height = height, width
                pic.load()
            name = Path(unquote(urlsplit(final_url).path)).stem
            name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip(' .')[:80] or 'image'
            name += extension
            fp = dedup.compute(target)
            with guard:
                pending[token] = dict(file=target, owner=g.user['username'], expires=time.time()+1800, name=name, width=width, height=height, fingerprint=fp, source=source)
            return jsonify(token=token, name=name, width=width, height=height)
        except Exception as error:
            target.unlink(missing_ok=True)
            return jsonify(error=str(error) if isinstance(error, ValueError) else '下载或图片校验失败，请检查直链是否有效'), 400
        finally:
            slots.release()

    @app.post('/api/scrape/discard')
    def discard():
        data = body()
        tokens = data.get('tokens', [])
        if not isinstance(tokens, list) or not all(isinstance(t, str) for t in tokens):
            return jsonify(error='无效请求'), 400
        with guard:
            cleanup()
            for token in tokens:
                row = pending.get(token)
                if row and row['owner'] == g.user['username']:
                    row['file'].unlink(missing_ok=True)
                    del pending[token]
        return jsonify(ok=True)

    def duplicate_info(token, catalog):
        row = pending[token]
        matches, limited = dedup.matches(row['fingerprint'], catalog)
        visible = [dict(kind=m['kind'], item=m['item']) for m in matches]
        for other_token, other in pending.items():
            if other_token == token or other['owner'] != row['owner']:
                continue
            match = similarity(row['fingerprint'], other['fingerprint'])
            if match:
                visible.append(dict(kind=match[0], pending_token=other_token,
                                    name=other['name'], width=other['width'],height=other['height']))
        proof = sorted((m['item']['id'],m['item']['version']) if 'item' in m else ('pending',m['pending_token']) for m in visible)
        signature = hashlib.sha256(json.dumps([token, proof]).encode()).hexdigest()
        return dict(token=token,matches=visible,signature=signature,limited=limited)

    @app.post('/api/scrape/check')
    def check_duplicates():
        data=body()
        tokens=data.get('tokens')
        if not isinstance(tokens,list) or not 1<=len(tokens)<=20 or not all(isinstance(t,str) for t in tokens):
            return jsonify(error='无效下载列表'),400
        with guard, state['lock']:
            cleanup()
            if any(t not in pending or pending[t]['owner']!=g.user['username'] for t in tokens):
                return jsonify(error='下载已过期，请重新刮削'),404
            catalog=state['items']
            return jsonify(results=[duplicate_info(t,catalog) for t in tokens],coverage=dedup.coverage(catalog))

    @app.get('/api/scrape/<token>/preview')
    def downloaded_preview(token):
        from io import BytesIO
        with guard:
            cleanup()
            row=pending.get(token)
            if not row or row['owner']!=g.user['username']:
                abort(404)
            try:
                with state['thumb_slots'], Image.open(row['file']) as image:
                    from PIL import ImageOps
                    image.thumbnail((480,480))
                    image=ImageOps.exif_transpose(image)
                    buffer=BytesIO()
                    image.convert('RGB').save(buffer,'JPEG',quality=85)
                    buffer.seek(0)
                return send_file(buffer,mimetype='image/jpeg')
            except (OSError,ValueError):
                abort(404)

    def save_batch(tokens, folder, confirmations):
        with guard, state['lock']:
            cleanup()
            if state['status']['running']:
                return None, '扫描正在进行，请稍后保存', 409
            try:
                if '\\' in folder or any(state['excluded_directory'](part) for part in Path(folder).parts):
                    raise ValueError('无效目录')
                directory = state['safe_path'](folder)
                if not directory.is_dir():
                    raise ValueError('保存目录不存在')
            except (OSError, ValueError):
                return None, '保存目录不可用，请检查目录和权限', 409
            results = []
            created = []
            accepted = {}
            updated = dict(state['items'])

            def rollback(paths):
                failed = False
                for path in paths:
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        failed = True
                return failed

            for token in tokens:
                row = pending.get(token)
                if not row or row['owner'] != g.user['username']:
                    results.append(dict(token=token, error='下载已过期，请重新刮削', status=404))
                    continue
                info = duplicate_info(token, state['items'])
                if info['matches'] and confirmations.get(token) != info['signature']:
                    results.append(dict(token=token,error='发现重复或比对结果已变化，请先确认是否保留',status=409,needs_confirmation=True))
                    continue
                accepted[token] = info['matches']
                target = None
                owns_target = False
                try:
                    stem, suffix = Path(row['name']).stem, Path(row['name']).suffix
                    for n in range(10000):
                        target = directory / (row['name'] if n == 0 else f'{stem} ({n}){suffix}')
                        try:
                            output = target.open('xb')
                            owns_target = True
                            break
                        except FileExistsError:
                            continue
                    else:
                        raise ValueError('同名文件过多')
                    with output, row['file'].open('rb') as source:
                        shutil.copyfileobj(source, output)
                    relative = target.relative_to(state['PHOTO_DIR']).as_posix()
                    stat = target.stat()
                    identity = hashlib.sha256(relative.encode()).hexdigest()
                    version = hashlib.sha256(f'{relative}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()[:24]
                    item = dict(id=identity, name=target.name, path=relative, width=row['width'], height=row['height'], size=stat.st_size, version=version, scanned_at=time.time())
                    if row.get('source'):
                        item['source'] = row['source']
                    updated[identity] = item
                    created.append((token, target))
                    results.append(dict(token=token, item=item))
                except (OSError, ValueError):
                    failed = rollback([target]) if owns_target else False
                    error = '保存失败，请检查 /photos 的读写权限后重试'
                    if failed:
                        error += '；未能清除未入库文件，请检查目录后重新扫描'
                    results.append(dict(token=token, error=error, status=409))
            if created:
                temp = state['INDEX'].with_suffix('.import.tmp')
                try:
                    temp.write_text(json.dumps(list(updated.values()), ensure_ascii=False), encoding='utf-8')
                    temp.replace(state['INDEX'])
                except OSError:
                    failed = rollback([path for _, path in created])
                    rollback([temp])
                    error = '索引写入失败，本批未提交，请检查 /data 空间及权限后重试'
                    if failed:
                        error += '；部分文件无法回滚，请检查图片目录后重新扫描'
                    for result in results:
                        if 'item' in result:
                            del result['item']
                            result.update(error=error, status=409)
                else:
                    state['items'] = updated
                    state['status'].update(scanned=True, found=len(updated))
                    for token, _ in created:
                        row = pending.pop(token)
                        item = next(r['item'] for r in results if r['token']==token)
                        try:
                            fp = dict(row['fingerprint'])
                            target = state['safe_path'](item['path'])
                            stat = target.stat()
                            fp.update(size=stat.st_size,mtime=stat.st_mtime_ns)
                            dedup.register(item,fp)
                        except (OSError,sqlite3.Error):
                            logging.exception('Fingerprint persistence deferred to background')
                        # The commit is complete; temporary cleanup must not turn it into a failure.
                        rollback([row['file']])
                    saved_items = {r['token']:r['item'] for r in results if 'item' in r}
                    for token,item in saved_items.items():
                        kept = []
                        for match in accepted.get(token,[]):
                            other = match.get('item') or saved_items.get(match.get('pending_token'))
                            if other and other['id'] in updated:
                                kept.append(dict(item=other,kind=match['kind'],distance=0 if match['kind']=='exact' else None))
                        try:
                            dedup.remember_pairs(item,kept,keep_user=g.user['id'])
                        except sqlite3.Error:
                            logging.exception('Could not persist duplicate keep decision')
                    dedup.schedule()
            return results, None, 200

    @app.post('/api/scrape/save-batch')
    def save_many():
        data = body()
        tokens, folder = data.get('tokens'), data.get('folder')
        if (not isinstance(tokens, list) or not 1 <= len(tokens) <= 20
                or not all(isinstance(token, str) for token in tokens)
                or len(set(tokens)) != len(tokens) or not isinstance(folder, str)):
            return jsonify(error='请选择 1–20 张不重复的图片和保存目录'), 400
        confirmations = data.get('confirmations', {})
        if not isinstance(confirmations,dict):
            return jsonify(error='无效确认结果'),400
        results, error, status = save_batch(tokens, folder, confirmations)
        if error:
            return jsonify(error=error), status
        return jsonify(results=results)

    @app.post('/api/scrape/save')
    def save():
        data = body()
        token, folder = data.get('token'), data.get('folder')
        if not isinstance(token, str) or not isinstance(folder, str):
            return jsonify(error='请选择保存目录'), 400
        confirmations = data.get('confirmations', {})
        if not isinstance(confirmations,dict):
            return jsonify(error='无效确认结果'),400
        results, error, status = save_batch([token], folder, confirmations)
        if error:
            return jsonify(error=error), status
        result = results[0]
        if 'error' in result:
            return jsonify(error=result['error']), result['status']
        return jsonify(item=result['item'])
