"""Read PNG metadata chunks without decompressing image pixels."""
import io
import struct
import zlib
from PIL import Image

SIGNATURE = b'\x89PNG\r\n\x1a\n'
METADATA = {b'tEXt', b'zTXt', b'iTXt', b'eXIf'}


def chunk(kind, data):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)


def open_png_metadata(path):
    # Pillow still handles text decompression limits, encodings, CRCs and EXIF.
    # Supply a metadata-only PNG so its getexif/text accessors cannot decode pixels.
    pieces = [SIGNATURE]
    total = 0
    with open(path, 'rb') as source:
        source.seek(0, 2)
        file_size = source.tell()
        source.seek(0)
        if source.read(8) != SIGNATURE:
            raise ValueError('Invalid PNG signature')
        first = True
        while True:
            header = source.read(8)
            if len(header) != 8:
                raise ValueError('Incomplete PNG metadata')
            size, kind = struct.unpack('>I4s', header)
            if first and (kind != b'IHDR' or size != 13):
                raise ValueError('Invalid PNG header')
            first = False
            if source.tell() + size + 4 > file_size:
                raise ValueError('Truncated PNG chunk')
            if kind == b'IHDR' or kind in METADATA:
                total += size
                if size > 4 * 1024 * 1024 or total > 16 * 1024 * 1024:
                    raise ValueError('PNG metadata is too large')
                pieces.append(header + source.read(size + 4))
            else:
                source.seek(size + 4, 1)
            if kind == b'IEND':
                break
    pieces.extend((chunk(b'IDAT', b''), chunk(b'IEND', b'')))
    picture = Image.open(io.BytesIO(b''.join(pieces)))
    # Prevent the PNG override from loading pixels when EXIF is absent.
    picture.info.setdefault('exif', b'')
    return picture
