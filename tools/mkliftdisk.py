#!/usr/bin/env python3
"""Comparison floppy for tuning black-level compensation on real hardware.
   mkliftdisk.py <extracted-amiga-dir> <roomview,ff8> <out.adf> [room ...]
For each room, shows lift levels 0,1,2,3 in turn (room file number = lift*100 + slot)."""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from acorn import adfs
from scumm.v4 import Game
from mkrooms import room_file

amiga, viewer, out = sys.argv[1:4]
rooms = [int(a) for a in sys.argv[4:]] or [28, 38]
game = Game(amiga)
img = adfs.ADFSImage('LiftTest', fmt=adfs.FORMAT_E)
img.add_file(['roomview'], open(viewer, 'rb').read(), 0xFF8)
img.add_file(['!RunRooms'], b'Run <Obey$Dir>.roomview <Obey$Dir>\n', 0xFEB)
order = []
for slot, num in enumerate(rooms, 1):
    for lift in range(4):
        n = lift * 100 + slot
        data, _, exact, used = room_file(game.room(num), n, lift)
        img.add_file(['Rooms', f'r{n:03d}'], data)
        order.append(n)
        print(f'room {num} lift {lift}: {exact}/{used} exact')
img.add_file(['Index'], struct.pack('<H', len(order)) + b''.join(struct.pack('<H', n) for n in order))
open(out, 'wb').write(img.build())
print('order:', ', '.join(f'room {rooms[(n % 100) - 1]} lift {n // 100}' for n in order))
