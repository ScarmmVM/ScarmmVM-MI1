#!/usr/bin/env python3
"""Convert Monkey Island (Amiga) room backgrounds into A3020 mode-13 room files.

  mkrooms.py <extracted-amiga-dir> <outdir> [--preview <pngdir>] [room ...]

Writes <outdir>/Rooms/rNNN,ffd and <outdir>/Index,ffd for test/roomview.c.
Room file (little-endian):
  'SRM1'  u16 width  u16 height  u16 room  u16 exact_colours
  16 x (u8 r, u8 g, u8 b)        VIDC palette registers, 8-bit per gun (value*17)
  32 x u8                        SCUMM colour -> pixel byte
  width*height bytes             pixel bytes, ready for mode 13 screen memory
"""
import argparse, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scumm.v4 import Game
from scumm.png import write_indexed
from acorn import vidc

FIXED_WEIGHT = 0.02
DEFAULT_LIFT = 0      # black-level compensation (0 = none, true colours). 3 suits Arculator, which shows levels 0-3 as black

def lift(v, a):
    """Raise dark gun levels to compensate for VIDC1's black level: level L -> a + (15-a)*L/15,
    0 stays 0. a=3 matches Arculator's model (levels 0-3 show as black); real monitors vary."""
    if a == 0:
        return v
    return 0 if v == 0 else min(15, round(a + v * (15 - a) / 15))   # share of the room's pixel count given to each fixed (UI/actor) colour

def convert(room, lift_level=DEFAULT_LIFT):
    pix = room.background()
    pal = [tuple(c // 17 for c in rgb) for rgb in room.palette()]     # 4-bit guns
    pal = [tuple(lift(c, lift_level) for c in rgb) for rgb in pal]
    counts = [0] * 32
    for p in pix:
        counts[p] += 1
    # Object images count too: some rooms (the forest) are built entirely from objects
    # over a black background, and objects like doors are on screen most of the time.
    for o in room.objects():
        try:
            img = o.image()
        except Exception:
            img = None
        for p in img or ():
            counts[p] += 1
    total = max(len(pix), sum(counts))
    weights = [FIXED_WEIGHT * total if i < 16 else counts[i] for i in range(32)]
    patterns, err = vidc.fit(pal, weights)
    m = vidc.mapping(pal, patterns)
    exact = sum(1 for i in range(32) if m[i][1] == pal[i] and (i < 16 or counts[i]))
    used = sum(1 for i in range(32) if i < 16 or counts[i])
    lut = bytes(b for b, _ in m)
    return pix, pal, patterns, lut, exact, used


def room_file(room, num=None, lift_level=DEFAULT_LIFT):
    """The converted room file (see module docstring) and its exact/used colour counts."""
    pix, pal, patterns, lut, exact, used = convert(room, lift_level)
    hdr = b'SRM1' + struct.pack('<HHHH', room.width, room.height, room.num if num is None else num, exact)
    regs = b''.join(bytes(c * 17 for c in vidc.register_rgb(p)) for p in patterns)
    return hdr + regs + lut + bytes(lut[p] for p in pix), patterns, exact, used

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('amiga'); ap.add_argument('out')
    ap.add_argument('--preview'); ap.add_argument('--lift', type=int, default=DEFAULT_LIFT)
    ap.add_argument('rooms', nargs='*', type=int)
    a = ap.parse_args()
    game = Game(a.amiga)
    os.makedirs(os.path.join(a.out, 'Rooms'), exist_ok=True)
    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
    nums = []
    for num in a.rooms or sorted(game.rooms):
        room = game.room(num)
        try:
            data, patterns, exact, used = room_file(room, lift_level=a.lift)
        except Exception as e:
            print(f'room {num}: skipped ({e})')
            continue
        body = data[12 + 48 + 32:]
        with open(os.path.join(a.out, 'Rooms', f'r{num:03d},ffd'), 'wb') as f:
            f.write(data)
        if a.preview:
            shown = [tuple(c * 17 for c in vidc.displayed(b, patterns)) for b in range(256)]
            write_indexed(os.path.join(a.preview, f'r{num:03d}_vidc.png'), room.width, room.height, body, shown)
        nums.append(num)
        print(f'room {num:3d} {room.width}x{room.height}: {exact}/{used} colours exact')
    with open(os.path.join(a.out, f'Index,ffd'), 'wb') as f:
        f.write(struct.pack('<H', len(nums)) + b''.join(struct.pack('<H', n) for n in nums))

if __name__ == '__main__':
    main()
