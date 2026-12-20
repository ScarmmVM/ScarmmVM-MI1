#!/usr/bin/env python3
"""Compare an arcctl screenshot of roomview with the colours the converter predicts.
   checkshot.py <shot.png> <room file> [scroll_x]"""
import os, struct, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from acorn import vidc

def read_rgb_png(p):
    d = open(p, 'rb').read(); i = 8; idat = b''
    while i < len(d):
        n, t = struct.unpack('>I4s', d[i:i+8])
        if t == b'IHDR': w, h = struct.unpack('>II', d[i+8:i+16])
        if t == b'IDAT': idat += d[i+8:i+8+n]
        i += 12 + n
    raw = zlib.decompress(idat)
    return w, h, [raw[y*(w*3+1)+1:(y+1)*(w*3+1)] for y in range(h)]

def level(v):
    # Arculator's default 'Acorn black level' (vidc.c vidc_make_colour): models the real
    # VIDC1 output, where gun levels 0-3 are black and 3..15 span the full range.
    return max(v - 3, 0) * 255 // 12

shot, room = sys.argv[1], open(sys.argv[2], 'rb').read()
sx = int(sys.argv[3]) if len(sys.argv) > 3 else 0
w, h = struct.unpack_from('<HH', room, 4)
regs = room[12:60]
patterns = [tuple(regs[k*3 + j] // 17 for j in range(3)) for k in range(16)]
pix = room[12 + 48 + 32:]
sw, sh, rows = read_rgb_png(shot)
xs = sw // 320                                     # horizontal pixel doubling
top = (256 - 200) // 2 + ((200 - h) // 2 if h < 200 else 0)
bad = 0
for y in range(h):
    for x in range(320):
        want = tuple(level(c) for c in vidc.displayed(pix[y*w + sx + x], patterns))
        got = tuple(rows[top + y][x*xs*3:x*xs*3 + 3])
        if want != got:
            bad += 1
print(f'{320*h - bad}/{320*h} pixels match the predicted colours')
sys.exit(1 if bad else 0)
