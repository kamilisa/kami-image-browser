import hashlib
import json
import logging
import os
import threading
import uuid
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_file, g
from PIL import Image, ImageOps, UnidentifiedImageError
from waitress import serve
from accounts import install_accounts

app = Flask(__name__, static_folder="static")
PHOTO_DIR = Path(os.environ.get("PHOTO_DIR", "/photos")).resolve()
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
get_scan_mode = install_accounts(app, DATA_DIR)
THUMBS = DATA_DIR / "thumbnails"
THUMBS.mkdir(exist_ok=True)
INDEX = DATA_DIR / "index.json"
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
lock = threading.Lock()
thumb_lock = threading.Lock()
items = {}
status = {"running": False, "found": 0, "skipped": 0, "error": None, "scanned": False,
          "added": 0, "updated": 0, "reused": 0, "removed": 0}
try:
    saved = json.loads(INDEX.read_text(encoding="utf-8"))
    items = {row["id"]: row for row in saved}
    status.update(found=len(items), scanned=True)
except (OSError, ValueError, KeyError, TypeError):
    pass


def safe_path(relative):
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


def scan(mode="incremental"):
    global items
    result = {}
    skipped = 0
    counts = dict(added=0, updated=0, reused=0, removed=0)
    with lock:
        previous = dict(items)
    try:
        if not PHOTO_DIR.is_dir():
            raise OSError("图片目录不存在，请检查部署时的目录映射。")
        def walk_error(error):
            nonlocal skipped
            skipped += 1
        for directory, folders, files in os.walk(PHOTO_DIR, followlinks=False, onerror=walk_error):
            folders[:] = sorted(f for f in folders if not (Path(directory) / f).is_symlink())
            for name in sorted(files):
                path = Path(directory) / name
                if path.suffix.lower() not in EXTENSIONS:
                    continue
                try:
                    relative = path.relative_to(PHOTO_DIR).as_posix()
                    path = safe_path(relative)
                    stat = path.stat()
                    identity = hashlib.sha256(relative.encode()).hexdigest()
                    version = hashlib.sha256(f"{relative}:{stat.st_size}:{stat.st_mtime_ns}".encode()).hexdigest()[:24]
                    old = previous.get(identity)
                    if mode != "full" and old and old.get("version") == version:
                        result[identity] = old
                        counts["reused"] += 1
                    else:
                        with Image.open(path) as picture:
                            width, height = picture.size
                            if picture.getexif().get(274) in (5, 6, 7, 8):
                                width, height = height, width
                        result[identity] = dict(id=identity, name=name, path=relative, width=width, height=height, size=stat.st_size, version=version)
                        counts["updated" if old else "added"] += 1
                except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError, SyntaxError):
                    skipped += 1
                with lock:
                    status.update(found=len(result), skipped=skipped, **counts)
        temporary = INDEX.with_suffix(".tmp")
        temporary.write_text(json.dumps(list(result.values()), ensure_ascii=False), encoding="utf-8")
        temporary.replace(INDEX)
        with lock:
            items = result
            counts["removed"] = len(previous.keys() - result.keys())
            status.update(scanned=True)
        # Remove only obsolete generated thumbnails, never source photos.
        keep = {f"{row['version']}{suffix}.jpg" for row in result.values() for suffix in ("", "-preview")}
        with thumb_lock:
            for cached in THUMBS.glob("*.jpg"):
                if cached.name not in keep:
                    cached.unlink(missing_ok=True)
                elif mode == "full":
                    cached.unlink(missing_ok=True)
    except Exception:
        logging.exception("Gallery scan failed")
        with lock:
            status["error"] = "扫描失败，请检查图片目录的访问权限及缓存目录的可写权限。"
    finally:
        with lock:
            status.update(running=False, found=len(result), skipped=skipped, **counts)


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
def list_images():
    try:
        offset = max(0, int(request.args.get("offset", 0)))
        limit = min(100, max(1, int(request.args.get("limit", 48))))
    except ValueError:
        abort(400)
    query = request.args.get("q", "").casefold()
    with lock:
        rows = [row for row in items.values() if query in row["path"].casefold()]
    rows.sort(key=lambda row: row["path"].casefold())
    return jsonify(items=rows[offset:offset + limit], total=len(rows))


@app.get("/api/image/<identity>/<kind>")
def image_file(identity, kind):
    if kind not in ("thumb", "preview", "original"):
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
        # Browser-friendly JPEG thumbnails also support TIFF/BMP originals.
        size = 480 if kind == "thumb" else 1920
        target = THUMBS / f"{row['version']}{'-preview' if kind == 'preview' else ''}.jpg"
        with thumb_lock:
            if not target.exists():
                with Image.open(path) as photo:
                    photo = ImageOps.exif_transpose(photo)
                    photo.thumbnail((size, size))
                    rgba = photo.convert("RGBA")
                    background = Image.new("RGB", rgba.size, "#f2f3f5")
                    background.paste(rgba, mask=rgba.getchannel("A"))
                    temporary = THUMBS / f"{uuid.uuid4().hex}.tmp"
                    background.save(temporary, format="JPEG", quality=85)
                    temporary.replace(target)
        return send_file(target, mimetype="image/jpeg", conditional=True)
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError, SyntaxError):
        abort(404)


if __name__ == "__main__":
    serve(app, host="0.0.0.0", port=8080, threads=8)
