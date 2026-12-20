"""Tiny dependency-free PNG writer (RGB or 8-bit palettised)."""
import struct, zlib

def _chunk(t, data):
    return struct.pack('>I', len(data)) + t + data + struct.pack('>I', zlib.crc32(t + data) & 0xffffffff)

def write_indexed(path, w, h, pixels, palette, scale_y=1):
    """pixels: bytes/bytearray of w*h palette indices; palette: list of (r,g,b) (<=256).
    scale_y duplicates rows (e.g. 2 to show 2:1 pixel aspect)."""
    raw = bytearray()
    for y in range(h):
        row = pixels[y*w:(y+1)*w]
        for _ in range(scale_y):
            raw += b'\0' + bytes(row)
    plte = b''.join(bytes(c) for c in palette)
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n')
        f.write(_chunk(b'IHDR', struct.pack('>IIBBBBB', w, h * scale_y, 8, 3, 0, 0, 0)))
        f.write(_chunk(b'PLTE', plte))
        f.write(_chunk(b'IDAT', zlib.compress(bytes(raw), 9)))
        f.write(_chunk(b'IEND', b''))
