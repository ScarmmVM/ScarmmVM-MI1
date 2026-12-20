#!/usr/bin/env python3
"""Compare room colours: the Amiga original next to what the A3020 shows with our palette fit.

  compare.py <extracted-amiga-dir> <outdir> [--lifts 3,0] [room|name ...]

For each room writes <outdir>/cmpNNN_<name>.png with panels left to right:
  Amiga original | A3020 with lift L1 | A3020 with lift L2 ...
(the A3020 panels are the colours VIDC1 outputs, i.e. what a monitor with a normal black
level shows), and prints the room's most used colours with their Amiga and A3020 values.
Rooms can be given by number or by (part of) their name, e.g. "bar" or "voodoo".
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scumm.v4 import Game
from scumm.png import write_indexed
from acorn import vidc
from mkrooms import convert, lift as lift_fn

GAP = 4


def acorn_colours(room, lift_level):
    """SCUMM colour index -> 8-bit RGB as VIDC shows it, for this room's fit at this lift."""
    pix, pal, patterns, lut, exact, used = convert(room, lift_level)
    return [tuple(c * 17 for c in vidc.displayed(lut[i], patterns)) for i in range(32)], pix


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('amiga'); ap.add_argument('out')
    ap.add_argument('--lifts', default='3,0')
    ap.add_argument('rooms', nargs='*')
    a = ap.parse_args()
    lifts = [int(x) for x in a.lifts.split(',')]
    game = Game(a.amiga)
    names = game.room_names()
    nums = []
    for r in a.rooms or [str(n) for n in sorted(game.rooms)]:
        if r.isdigit():
            nums.append(int(r))
        else:
            nums += [n for n, nm in sorted(names.items()) if r.lower() in nm.lower() and n in game.rooms]
    os.makedirs(a.out, exist_ok=True)
    for num in nums:
        room = game.room(num)
        try:
            amiga = [tuple(room.palette()[i]) for i in range(32)]
            panels = [acorn_colours(room, L) for L in lifts]
        except Exception as e:
            print(f'room {num}: skipped ({e})')
            continue
        pix = panels[0][1]
        w, h = room.width, room.height
        # one indexed image: palette = Amiga 32 + each lift's 32 + grey gap colour
        palette = amiga + [c for cols, _ in panels for c in cols] + [(64, 64, 64)]
        gapc = len(palette) - 1
        n = 1 + len(panels)
        W = n * w + (n - 1) * GAP
        out = bytearray()
        for y in range(h):
            row = pix[y * w:(y + 1) * w]
            for k in range(n):
                if k:
                    out += bytes([gapc]) * GAP
                out += bytes(p + 32 * k for p in row)
        name = names.get(num, '').strip() or 'room'
        path = os.path.join(a.out, f'cmp{num:03d}_{name}.png')
        write_indexed(path, W, h, out, palette)
        # colour table, most used first
        counts = [0] * 32
        for p in pix:
            counts[p] += 1
        print(f'room {num} ({name}) -> {path}')
        print('   col  pixels   amiga(4-bit)  ' + '  '.join(f'lift{L}(4-bit)' for L in lifts))
        for i in sorted(range(32), key=lambda i: -counts[i]):
            if not counts[i]:
                break
            am = tuple(c // 17 for c in amiga[i])
            ac = ['%2d,%2d,%2d' % tuple(c // 17 for c in cols[i]) + ('  ' if tuple(c // 17 for c in cols[i]) == tuple(lift_fn(v, L) for v in am) else ' ~')
                  for (cols, _), L in zip(panels, lifts)]
            print(f'   {i:3d} {counts[i]:7d}   {am[0]:2d},{am[1]:2d},{am[2]:2d}     ' + '    '.join(ac))


if __name__ == '__main__':
    main()
