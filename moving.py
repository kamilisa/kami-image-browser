"""Move a catalog image and migrate its path-based tag identity."""
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from flask import request, jsonify, abort


def install_moving(app, state):
    @app.post('/api/image/<identity>/move')
    def move(identity):
        state['require_admin']()
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get('folder'), str):
            return jsonify(error='请选择目标目录'), 400
        with state['lock']:
            if state['status']['running']:
                return jsonify(error='扫描进行中，请稍后移动'), 409
            row = state['items'].get(identity)
            if not row:
                abort(404)
            if data.get('version') != row['version']:
                return jsonify(error='图片信息已变化，请刷新后重试'), 409
            try:
                folder = data['folder']
                if '\\' in folder or any(state['excluded_directory'](p) for p in folder.split('/')):
                    raise ValueError()
                directory = state['safe_path'](folder)
                source = state['safe_path'](row['path'])
                if not directory.is_dir() or not source.is_file():
                    raise ValueError()
                target = directory / source.name
                if target == source:
                    return jsonify(error='图片已经位于该目录'), 409
                relative = target.relative_to(state['PHOTO_DIR']).as_posix()
                new_id = hashlib.sha256(relative.encode()).hexdigest()
                if target.exists() or new_id in state['items']:
                    return jsonify(error='目标目录有同名图片，请选择其他目录；不会覆盖文件'), 409
                stat = source.stat()
                version = hashlib.sha256(f"{row['path']}:{stat.st_size}:{stat.st_mtime_ns}".encode()).hexdigest()[:24]
                if version != row['version']:
                    return jsonify(error='原图已被外部修改，请重新扫描'), 409
            except (OSError, ValueError):
                return jsonify(error='目录或原图不可用'), 409
            new = dict(row, id=new_id, path=relative, version=hashlib.sha256(f'{relative}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()[:24])
            catalog = dict(state['items'])
            del catalog[identity]
            catalog[new_id] = new
            temp = state['INDEX'].with_suffix('.move.tmp')
            linked = removed = indexed = False
            try:
                # Exclusive hard-link creation prevents overwriting files created concurrently.
                # Unsupported/cross-device moves fail without changing the source.
                with closing(sqlite3.connect(state['TAG_DB'], timeout=15)) as db:
                    with db:
                        db.execute('BEGIN IMMEDIATE')
                        db.execute('DELETE FROM tags WHERE image_id=?', (new_id,))
                        db.execute('UPDATE tags SET image_id=? WHERE image_id=?', (new_id, identity))
                        temp.write_text(json.dumps(list(catalog.values()), ensure_ascii=False), encoding='utf-8')
                        os.link(source, target)
                        linked = True
                        source.unlink()
                        removed = True
                        temp.replace(state['INDEX'])
                        indexed = True
                state['items'] = catalog
            except (OSError, sqlite3.Error):
                if removed:
                    os.link(target, source)
                if linked:
                    target.unlink()
                if indexed:
                    temp.write_text(json.dumps(list(state['items'].values()), ensure_ascii=False), encoding='utf-8')
                    temp.replace(state['INDEX'])
                temp.unlink(missing_ok=True)
                return jsonify(error='移动失败，已回滚；请检查权限及目录是否位于同一文件系统'), 409
        app.extensions['duplicates'].schedule()
        return jsonify(item=state['with_tags']([new])[0])
