#!/usr/bin/env python3
"""Dump every Monkey Island (Amiga) room background as a PNG.
   dumprooms.py <extracted-amiga-dir> <outdir> [room ...]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scumm.v4 import Game
from scumm.png import write_indexed

game = Game(sys.argv[1])
out = sys.argv[2]
os.makedirs(out, exist_ok=True)
names = game.room_names()
states = game.object_states()
wanted = [int(a) for a in sys.argv[3:]] or sorted(game.rooms)
for num in wanted:
    try:
        r = game.room(num)
        pix = r.composite(states)
        fn = os.path.join(out, f'room{num:03d}_{names.get(num, "")}.png')
        write_indexed(fn, r.width, r.height, pix, r.palette())
        print(f'room {num:3d} {names.get(num, ""):10s} {r.width}x{r.height} disk{game.rooms[num][0]}')
    except Exception as e:
        print(f'room {num:3d}: ERROR {e}')
