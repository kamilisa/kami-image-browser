import hashlib
import logging
import sqlite3
import json
import re
import shutil
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path
from urllib.parse import urlsplit
from flask import request, jsonify, g, abort, send_file
from duplicates import similarity
from PIL import Image
from werkzeug.exceptions import RequestEntityTooLarge

MAX_BYTES = 32 * 1024 * 1024
FORMATS = {'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp', 'GIF': '.gif', 'BMP': '.bmp', 'TIFF': '.tif'}

def page_source(page_url):
    try:
        if not isinstance(page_url, str) or len(page_url) > 4096 or any(c.isspace() or ord(c) < 32 for c in page_url):
            return None
        parsed = urlsplit(page_url)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
            return None
        return page_url
    except ValueError:
        return None

def install_scraper(app, state):
    staging = state['DATA_DIR'] / 'imports'
    staging.mkdir(exist_ok=True)
    pending = {}
    previews = OrderedDict()
    preview_bytes = 0
    for manifest in staging.glob('*.json'):
        try:
            row = json.loads(manifest.read_text(encoding='utf-8'))
            row['fingerprint']['sample'] = bytes.fromhex(row['fingerprint']['sample'])
            token = manifest.stem
            if not re.fullmatch('[0-9a-f]{32}', token):
                continue
            row['file'] = staging / (token + '.part')
            if row['file'].is_file() and row['expires'] > time.time():
                pending[token] = row
            else:
                manifest.unlink(missing_ok=True)
                row['file'].unlink(missing_ok=True)
        except (OSError, ValueError, KeyError, TypeError):
            logging.warning('Ignoring invalid staged image manifest')
    for old in staging.glob('*.part'):
        if old.stem not in pending:
            old.unlink(missing_ok=True)
    dedup = app.extensions['duplicates']
    guard = threading.Lock()
    slots = threading.BoundedSemaphore(2)

    def release_preview(token):
        nonlocal preview_bytes
        cached = previews.pop(token, None)
        if cached is not None:
            preview_bytes -= len(cached)

    def cleanup():
        for token, row in list(pending.items()):
            if row['expires'] < time.time():
                row['file'].unlink(missing_ok=True)
                (staging / (token + '.json')).unlink(missing_ok=True)
                del pending[token]
        for token in list(previews):
            if token not in pending:
                release_preview(token)

    def body():
        value = request.get_json(silent=True)
        if not isinstance(value, dict):
            abort(400)
        return value

    @app.get('/api/scrape/pending')
    def pending_images():
        with guard:
            cleanup()
            return jsonify(items=[dict(token=token, name=row['name'], width=row['width'], height=row['height'])
                                  for token, row in pending.items() if row['owner'] == g.user['username']])

    @app.post('/api/scrape/upload')
    @app.post('/api/extension/upload')
    def fetch_image():
        request.max_content_length = MAX_BYTES + 65536
        if not slots.acquire(blocking=False):
            return jsonify(error='下载繁忙，请稍后重试'), 429
        token = uuid.uuid4().hex
        target = staging / (token + '.part')
        try:
            with guard:
                cleanup()
                if len(pending) >= 100 or sum(r['owner'] == g.user['username'] for r in pending.values()) >= 20:
                    raise ValueError('待保存图片已达上限，请先保存或取消')
            uploads = request.files.getlist('image')
            if len(uploads) != 1 or not uploads[0]:
                raise ValueError('每次请求请上传一张图片文件')
            upload = uploads[0]
            page_url = page_source(request.form.get('page_url', ''))
            # Prefer the captured page; accept source-only uploads from old clients.
            source = page_url or page_source(request.form.get('source', ''))
            with target.open('wb') as output:
                size = 0
                while chunk := upload.stream.read(65536):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise ValueError('单张图片不能超过 32 MB')
                    output.write(chunk)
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
            name = Path(upload.filename or 'image').stem
            name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).strip(' .')[:80] or 'image'
            name += extension
            fp = dedup.compute(target)
            with guard:
                cleanup()
                if len(pending) >= 100 or sum(r['owner'] == g.user['username'] for r in pending.values()) >= 20:
                    raise ValueError('待保存图片已达上限，请先保存或取消')
                row = dict(file=target, owner=g.user['username'], expires=time.time()+7*86400, name=name, width=width, height=height, fingerprint=fp, source=source, page_url=page_url)
                serialized = dict(row, file=str(target), fingerprint=dict(fp, sample=fp['sample'].hex()))
                (staging / (token + '.json')).write_text(json.dumps(serialized), encoding='utf-8')
                pending[token] = row
            return jsonify(token=token, name=name, width=width, height=height)
        except Exception as error:
            target.unlink(missing_ok=True)
            (staging / (token + '.json')).unlink(missing_ok=True)
            if isinstance(error, RequestEntityTooLarge):
                return jsonify(error='上传请求过大，单张图片不能超过 32 MB'), 413
            return jsonify(error=str(error) if isinstance(error, ValueError) else '图片上传或校验失败'), 400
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
                    (staging / (token + '.json')).unlink(missing_ok=True)
                    del pending[token]
                    release_preview(token)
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
        nonlocal preview_bytes
        from io import BytesIO
        with guard:
            cleanup()
            row=pending.get(token)
            if not row or row['owner']!=g.user['username']:
                abort(404)
            etag = 'scrape-preview-v1-' + token
            if request.if_none_match.contains(etag):
                response = app.response_class(status=304)
                response.set_etag(etag)
                response.headers['Cache-Control'] = 'private, no-cache'
                return response
            try:
                cached = previews.get(token)
                if cached is None:
                    with state['thumb_slots'], Image.open(row['file']) as image:
                        from PIL import ImageOps
                        image.thumbnail((480,480))
                        image=ImageOps.exif_transpose(image)
                        buffer=BytesIO()
                        image.convert('RGB').save(buffer,'JPEG',quality=85)
                        cached = buffer.getvalue()
                    previews[token] = cached
                    preview_bytes += len(cached)
                    while len(previews) > 32 or preview_bytes > 8*1024*1024:
                        _, removed = previews.popitem(last=False)
                        preview_bytes -= len(removed)
                else:
                    previews.move_to_end(token)
                response = send_file(BytesIO(cached),mimetype='image/jpeg',etag=etag)
                response.headers['Cache-Control'] = 'private, no-cache'
                return response
            except (OSError,ValueError):
                abort(404)

    def selected_tags(data, tokens):
        values = data.get('tags', {})
        if not isinstance(values, dict) or any(token not in tokens for token in values):
            raise ValueError('无效图片标签')
        cleaned = {}
        for token, tags in values.items():
            if (not isinstance(tags, list) or len(tags) > 20
                    or any(not isinstance(tag, str) or not 1 <= len(tag.strip()) <= 40 for tag in tags)):
                raise ValueError('每张图片最多 20 个标签，每个标签需为 1–40 个字符')
            cleaned[token] = list(dict.fromkeys(tag.strip() for tag in tags))
        return cleaned

    def save_batch(tokens, folder, confirmations, tags):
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
                    if row.get('page_url'):
                        item['page_url'] = row['page_url']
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
                tag_con = None
                index_replaced = False
                previous_index = None
                try:
                    previous_index = state['INDEX'].read_bytes() if state['INDEX'].exists() else None
                    tag_con = sqlite3.connect(state['TAG_DB'], timeout=15)
                    tag_con.execute('BEGIN IMMEDIATE')
                    for result in results:
                        if 'item' in result:
                            identity = result['item']['id']
                            for tag in tags.get(result['token'], []):
                                tag_con.execute('INSERT OR IGNORE INTO tags(image_id,tag,tag_key) VALUES(?,?,?)',
                                                (identity, tag, tag.casefold()))
                    temp.write_text(json.dumps(list(updated.values()), ensure_ascii=False), encoding='utf-8')
                    temp.replace(state['INDEX'])
                    index_replaced = True
                    tag_con.commit()
                except (OSError, sqlite3.Error):
                    if tag_con is not None:
                        tag_con.rollback()
                    failed = rollback([path for _, path in created])
                    if index_replaced:
                        try:
                            if previous_index is None:
                                state['INDEX'].unlink(missing_ok=True)
                            else:
                                temp.write_bytes(previous_index)
                                temp.replace(state['INDEX'])
                        except OSError:
                            failed = True
                    rollback([temp])
                    error = '索引或标签写入失败，本批未提交，请检查 /data 空间及权限后重试'
                    if failed:
                        error += '；部分文件无法回滚，请检查图片目录后重新扫描'
                    for result in results:
                        if 'item' in result:
                            del result['item']
                            result.update(error=error, status=409)
                else:
                    state['items'] = updated
                    state['status'].update(scanned=True, found=len(updated))
                    try:
                        save_path = directory.relative_to(state['PHOTO_DIR']).as_posix()
                        app.extensions['record_save_folder']('' if save_path == '.' else save_path, len(created))
                    except sqlite3.Error:
                        # History is optional; a committed save must stay successful.
                        logging.exception('Could not record frequent save folder')
                    for token, _ in created:
                        row = pending.pop(token)
                        release_preview(token)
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
                        rollback([staging / (token + '.json')])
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
                finally:
                    if tag_con is not None:
                        tag_con.close()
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
        try:
            tags = selected_tags(data, tokens)
        except ValueError as error:
            return jsonify(error=str(error)), 400
        results, error, status = save_batch(tokens, folder, confirmations, tags)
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
        try:
            tags = selected_tags(data, [token])
        except ValueError as error:
            return jsonify(error=str(error)), 400
        results, error, status = save_batch([token], folder, confirmations, tags)
        if error:
            return jsonify(error=error), status
        result = results[0]
        if 'error' in result:
            return jsonify(error=result['error']), result['status']
        return jsonify(item=result['item'])
