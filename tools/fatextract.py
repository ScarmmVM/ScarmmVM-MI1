#!/usr/bin/env python3
"""Minimal FAT12 floppy extractor (with subdirectories): fatextract.py image.img outdir"""
import struct, sys, os

d = open(sys.argv[1], 'rb').read()
out = sys.argv[2]
S = struct.unpack_from('<H', d, 11)[0]
spc, res, nfat, nroot = d[13], struct.unpack_from('<H', d, 14)[0], d[16], struct.unpack_from('<H', d, 17)[0]
spf = struct.unpack_from('<H', d, 22)[0]
fat = d[res*S:(res+spf)*S]
root = res + nfat*spf
data = root + (nroot*32 + S - 1)//S

def nxt(c):
    v = struct.unpack_from('<H', fat, c*3//2)[0]
    return v >> 4 if c & 1 else v & 0xfff

def chain(c):
    buf = bytearray()
    while 2 <= c < 0xff8:
        o = (data + (c-2)*spc)*S
        buf += d[o:o+spc*S]
        c = nxt(c)
    return bytes(buf)

def walk(raw, path):
    for i in range(0, len(raw), 32):
        e = raw[i:i+32]
        if e[0] == 0: break
        if e[0] == 0xe5 or e[11] == 0x0f or e[11] & 0x08: continue
        name = e[:8].decode('latin-1').rstrip()
        ext = e[8:11].decode('latin-1').rstrip()
        if name in ('.', '..'): continue
        full = os.path.join(path, name + ('.' + ext if ext else ''))
        c = struct.unpack_from('<H', e, 26)[0]
        if e[11] & 0x10:
            os.makedirs(os.path.join(out, full), exist_ok=True)
            walk(chain(c), full)
        else:
            sz = struct.unpack_from('<I', e, 28)[0]
            open(os.path.join(out, full), 'wb').write(chain(c)[:sz])
            print(f'{sz:8d}  {full}')

os.makedirs(out, exist_ok=True)
walk(d[root*S:data*S], '')
