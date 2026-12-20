#!/usr/bin/env python3
"""Minimal AmigaDOS OFS/FFS ADF extractor.

  adfextract.py disk.adf outdir      (or import read_adf() for {path: bytes})
"""
import struct, sys, os

BS = 512
def blk(d, n): return d[n*BS:(n+1)*BS]
def u32(b, o): return struct.unpack_from('>I', b, o)[0]
def s32(b, o): return struct.unpack_from('>i', b, o)[0]
def name(b):
    l = b[BS-80]; return b[BS-79:BS-79+l].decode('latin-1')

def extract(d, ffs, hdrn, out):
    h = blk(d, hdrn)
    size = u32(h, BS-188)
    data = bytearray()
    while True:
        # data block pointers are stored in reverse order at 24..(BS-200)
        nptr = u32(h, 8)
        for i in range(nptr):
            p = u32(h, BS-204-4*i)
            b = blk(d, p)
            data += b if ffs else b[24:24+u32(b, 12)]
        ext = u32(h, BS-8)
        if not ext: break
        h = blk(d, ext)
    with open(out, 'wb') as f: f.write(data[:size])
    return size

def walk(d, ffs, n, path, outdir):
    b = blk(d, n)
    for i in range(72):
        p = u32(b, 24+4*i)
        while p:
            e = blk(d, p)
            nm = name(e); st = s32(e, BS-4)
            full = os.path.join(path, nm)
            if st == 2:
                os.makedirs(os.path.join(outdir, full), exist_ok=True)
                walk(d, ffs, p, full, outdir)
            elif st == -3:
                sz = extract(d, ffs, p, os.path.join(outdir, full))
                print(f'{sz:8d}  {full}')
            p = u32(e, BS-16)

def volume_name(d):
    return name(blk(d, 880))


def read_adf(path):
    """Return (volume name, {relative path: bytes}) for every file on the disk."""
    import tempfile
    d = open(path, 'rb').read()
    if len(d) != 901120:
        raise ValueError(f'{path}: not an 880K Amiga ADF ({len(d)} bytes)')
    files = {}
    with tempfile.TemporaryDirectory() as tmp:
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            walk(d, d[3] & 1, 880, '', tmp)
        for dp, _, fns in os.walk(tmp):
            for fn in fns:
                full = os.path.join(dp, fn)
                files[os.path.relpath(full, tmp)] = open(full, 'rb').read()
    return volume_name(d), files


if __name__ == '__main__':
    d = open(sys.argv[1], 'rb').read()
    ffs = d[3] & 1
    print('Volume:', volume_name(d), 'FFS' if ffs else 'OFS')
    os.makedirs(sys.argv[2], exist_ok=True)
    walk(d, ffs, 880, '', sys.argv[2])
