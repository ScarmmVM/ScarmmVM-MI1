#!/usr/bin/env python3
"""Dump object images of rooms: one PNG per object plus an 'all on' composite (debug view).
   dumpobjects.py <extracted-amiga-dir> <outdir> room [room ...]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scumm.v4 import Game
from scumm.png import write_indexed

game = Game(sys.argv[1])
out = sys.argv[2]
for num in map(int, sys.argv[3:]):
    r = game.room(num)
    pal = r.palette()
    d = os.path.join(out, f'room{num:03d}')
    os.makedirs(d, exist_ok=True)
    objs = r.objects()
    allon = r.composite({ob.id: 1 for ob in objs})
    write_indexed(os.path.join(d, 'all_on.png'), r.width, r.height, allon, pal)
    n = 0
    for ob in objs:
        img = ob.image()
        if img is None:
            continue
        write_indexed(os.path.join(d, f'obj{ob.id}_{ob.x}_{ob.y}.png'), ob.width, ob.height, img, pal)
        n += 1
    print(f'room {num}: {len(objs)} objects, {n} with images')
