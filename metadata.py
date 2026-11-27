import json
from PIL import Image, ExifTags
from png_metadata import open_png_metadata


def read_metadata(path):
    fields = []
    remaining = 4 * 1024 * 1024
    truncated = False

    def add(name, value):
        nonlocal remaining, truncated
        if isinstance(value, bytes):
            if value.startswith(b'ASCII\x00\x00\x00'):
                value = value[8:].decode('ascii', errors='replace').rstrip('\x00')
            elif value.startswith(b'UNICODE\x00'):
                value = value[8:].decode('utf-16', errors='replace').rstrip('\x00')
            else:
                try:
                    value = value.decode('utf-8').rstrip('\x00')
                except UnicodeError:
                    return
                if any(ord(c) < 32 and c not in '\r\n\t' for c in value):
                    return
        if not isinstance(value, str):
            value = str(value)
        if not value.strip():
            return
        if remaining <= 0:
            truncated = True
            return
        if len(value) > min(remaining, 1024 * 1024):
            value = value[:min(remaining, 1024 * 1024)] + '\n[内容过长，已截断]'
            truncated = True
        remaining -= len(value)
        try:
            parsed = json.loads(value)
            if isinstance(parsed, (dict, list)):
                value = json.dumps(parsed, ensure_ascii=False, indent=2)
        except (ValueError, RecursionError):
            pass
        fields.append(dict(name=str(name), value=value))

    with Image.open(path) as probe:
        is_png = probe.format == 'PNG'
    with (open_png_metadata(path) if is_png else Image.open(path)) as picture:
        info = dict(picture.info)
        for key, value in info.items():
            if key not in ('exif', 'icc_profile', 'transparency') and isinstance(value, (str, bytes)):
                add(key, value)
        exif = picture.getexif()
        for key, value in exif.items():
            if key not in (34665, 34853):
                add('EXIF · ' + ExifTags.TAGS.get(key, str(key)), value)
        for ifd, label, names in ((34665, 'EXIF', ExifTags.TAGS), (34853, 'GPS', ExifTags.GPSTAGS)):
            if ifd in exif:
                for key, value in exif.get_ifd(ifd).items():
                    add(label + ' · ' + names.get(key, str(key)), value)
    fields.sort(key=lambda field: (field['name'].casefold() not in ('comment', 'parameters', 'prompt'), field['name']))
    return dict(fields=fields, truncated=truncated)
