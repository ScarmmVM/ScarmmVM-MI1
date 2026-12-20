#!/usr/bin/env python3
"""Contact sheet of every frame picture in a costume (debug view).
   dumpcostume.py <extracted-amiga-dir> <out.png> costume [room-for-palette]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scumm.v4 import Game
from scumm.png import write_indexed

game = Game(sys.argv[1])
c = game.costume(int(sys.argv[3]))
pal_room = game.room(int(sys.argv[4]) if len(sys.argv) > 4 else 38)
print(f'costume {c.num}: {c.num_anims} anims, format {c.format:#x}, palette {c.palette}')
# Frame codes used: every command byte (& 0x7F, < 0x79) in the anim command table.
codes = sorted({b & 0x7f for b in c.d[c.anim_cmds:c.base + c.size] if (b & 0x7f) < 0x79})
pics, seen = [], set()
for limb in range(16):
    fp = c.limb_frame_ptr(limb)
    if fp in seen:
        continue
    seen.add(fp)
    for code in codes:
        try:
            pics.append((limb, code, c.picture(limb, code)))
        except Exception:
            pass
print(f'{len(pics)} pictures from limbs {sorted({l for l, _, _ in pics})}')
# Pack into a sheet, 8 px gaps, background colour 1 (dark blue) so transparency shows.
W = 640; x = y = rowh = 0; placed = []
for limb, code, (w, h, *_ , px) in pics:
    if x + w > W:
        x, y, rowh = 0, y + rowh + 8, 0
    placed.append((x, y, w, h, px)); x += w + 8; rowh = max(rowh, h)
H = y + rowh
sheet = bytearray([1]) * (W * H)
for x, y, w, h, px in placed:
    for yy in range(h):
        for xx in range(w):
            v = px[yy * w + xx]
            if v:
                sheet[(y + yy) * W + x + xx] = c.palette[v]
write_indexed(sys.argv[2], W, H, sheet, pal_room.palette())
