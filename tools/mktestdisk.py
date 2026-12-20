#!/usr/bin/env python3
"""Build an ADFS test floppy with roomview and a selection of converted rooms.
   mktestdisk.py <roomsdir from mkrooms.py> <roomview,ff8> <out.adf> [E|F] [room ...]"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from acorn import adfs

rooms_dir, viewer, out = sys.argv[1:4]
fmt = adfs.FORMAT_F if len(sys.argv) > 4 and sys.argv[4] == 'F' else adfs.FORMAT_E
rooms = [int(a) for a in sys.argv[5:]] or [38, 33, 28, 1, 3, 25, 10]

img = adfs.ADFSImage('ScarmTest', fmt=fmt)
img.add_file(['roomview'], open(viewer, 'rb').read(), 0xFF8)
img.add_file(['!RunRooms'], b'| Show Monkey Island rooms (ScarmmVM test disc)\n'
                            b'Run <Obey$Dir>.roomview <Obey$Dir>\n', 0xFEB)
for n in rooms:
    img.add_file(['Rooms', f'r{n:03d}'], open(os.path.join(rooms_dir, 'Rooms', f'r{n:03d},ffd'), 'rb').read())
img.add_file(['Index'], struct.pack('<H', len(rooms)) + b''.join(struct.pack('<H', n) for n in rooms))
data = img.build()
open(out, 'wb').write(data)
print(f'{out}: ADFS {fmt.name}, {len(rooms)} rooms')
