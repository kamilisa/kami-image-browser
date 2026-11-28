"""Portable tag and attribution relationships, without generated caches or authentication data."""
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from flask import abort, g, jsonify, request


def install_backup(app, state):
    @app.route('/api/backup/tags', methods=['GET', 'POST'])
    def tag_backup():
        with state['lock']:
            if request.method == 'POST' and state.get('status', {}).get('running'):
                return jsonify(error='扫描进行中，请稍后导入'), 409
            return perform_backup()

    def perform_backup():
        if not g.user['admin']:
            abort(403)
        paths = {key: row['path'] for key, row in state['items'].items()}
        if request.method == 'GET':
            records = {}
            with closing(sqlite3.connect(state['TAG_DB'], timeout=15)) as db:
                for identity, tag in db.execute('SELECT image_id,tag FROM tags ORDER BY image_id,tag'):
                    records.setdefault(identity, {'image_id': identity, 'path': paths.get(identity), 'tags': []})['tags'].append(tag)
            for identity, item in state['items'].items():
                if item.get('source') or item.get('page_url'):
                    row = records.setdefault(identity, {'image_id': identity, 'path': item['path'], 'tags': []})
                    row['source'] = item.get('source')
                    row['page_url'] = item.get('page_url')
            response = app.response_class(json.dumps({
                'format': 'kami-image-browser-tags', 'version': 2,
                'exported_at': datetime.now(timezone.utc).isoformat(),
                'images': list(records.values()),
            }, ensure_ascii=False, indent=2), mimetype='application/json')
            response.headers['Content-Disposition'] = 'attachment; filename="gallery-tags.json"'
            return response

        request.max_content_length = 32 * 1024 * 1024
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or data.get('format') != 'kami-image-browser-tags' or type(data.get('version')) is not int or data['version'] not in (1, 2) or not isinstance(data.get('images'), list):
            return jsonify(error='不是受支持的标签备份文件'), 400
        merged = {}
        attributions = {}
        for row in data['images']:
            if not isinstance(row, dict):
                return jsonify(error='图片记录格式无效'), 400
            identity, path, tags = row.get('image_id'), row.get('path'), row.get('tags')
            if not isinstance(identity, str) or not re.fullmatch('[0-9a-f]{64}', identity):
                return jsonify(error='图片标识无效'), 400
            if path is not None:
                if not isinstance(path, str) or not path or '\\' in path or ':' in path or any(p in ('', '.', '..') for p in path.split('/')) or hashlib.sha256(path.encode()).hexdigest() != identity:
                    return jsonify(error='图片相对路径与标识不匹配'), 400
            if not isinstance(tags, list) or any(not isinstance(t, str) or not 1 <= len(t.strip()) <= 40 for t in tags):
                return jsonify(error='标签需为 1–40 个字符'), 400
            merged.setdefault(identity, set()).update(t.strip() for t in tags)
            source, page_url = row.get('source'), row.get('page_url')
            for label, value in (('来源', source), ('原页面地址', page_url)):
                if value is not None and (not isinstance(value, str) or len(value) > 4096 or not re.fullmatch(r'https?://[^\s]+', value)):
                    return jsonify(error=f'{label}地址无效'), 400
            if source or page_url:
                attributions[identity] = dict(source=source, page_url=page_url)
        added = updated = 0
        original = state['items']
        catalog = {key: dict(row) for key, row in original.items()}
        for identity, values in attributions.items():
            item = catalog.get(identity)
            if item:
                changed = False
                for key, value in values.items():
                    if value and item.get(key) != value:
                        item[key] = value
                        changed = True
                updated += changed
        temp = state['INDEX'].with_suffix('.backup.tmp') if updated else None
        replaced = False
        try:
            with closing(sqlite3.connect(state['TAG_DB'], timeout=15)) as db:
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    for identity, tags in merged.items():
                        existing = {r[0] for r in db.execute('SELECT tag FROM tags WHERE image_id=?', (identity,))}
                        if len(existing | tags) > 20:
                            raise ValueError('合并后有图片超过 20 个标签，未导入任何数据')
                        new = tags - existing
                        db.executemany('INSERT INTO tags(image_id,tag,tag_key) VALUES(?,?,?)',
                                       [(identity, tag, tag.casefold()) for tag in sorted(new)])
                        added += len(new)
                    if updated:
                        temp.write_text(json.dumps(list(catalog.values()), ensure_ascii=False), encoding='utf-8')
                        temp.replace(state['INDEX'])
                        replaced = True
            if updated:
                state['items'] = catalog
        except (OSError, sqlite3.Error, ValueError) as error:
            if replaced:
                temp.write_text(json.dumps(list(original.values()), ensure_ascii=False), encoding='utf-8')
                temp.replace(state['INDEX'])
            return jsonify(error=str(error) if isinstance(error, ValueError) else '备份写入失败，未完成导入'), 400
        finally:
            if temp:
                temp.unlink(missing_ok=True)
        missing = {key for key in merged if key not in paths}
        pending_paths = list(dict.fromkeys(row.get('path') or ('未知路径 · '+row['image_id']) for row in data['images'] if row['image_id'] in missing))
        return jsonify(images=len(merged), added=added, updated=updated, pending=len(missing), pending_paths=pending_paths)
