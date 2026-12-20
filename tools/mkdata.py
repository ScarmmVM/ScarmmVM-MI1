#!/usr/bin/env python3
"""Pack the extracted Amiga Monkey Island files into the ScarmmVM engine data directory.

  mkdata.py <extracted-amiga-dir> <outdir> [--lift N]

Output (all little-endian; names use '/', the RISC OS backend maps them to '.'):
  Index           000.LFL as-is (plaintext SCUMM v4 index)
  Rooms/dD/rNNN   room NNN's LF block, decrypted (8-byte LF header, RO block at offset 8), grouped by
                  decade D = NNN // 10 because RISC OS 3.10 directories hold at most 77 entries.
                  Index offsets for scripts/costumes/sounds are relative to the RO block.
  Charsets/cN     90N.LFL as-is (charset N)
  Music/mdat      music.dat as-is (TFMX module), Music/smpl  sample.dat as-is (8-bit Amiga samples)
  Palettes        100 x 80 bytes: 16 VIDC registers (r,g,b bytes, value*17) + 32-byte SCUMM colour -> pixel byte
                  map, from the per-room palette fit (see mkrooms.py). Rooms without data are zero.
No game data is ever stored in the repository; this is generated from the user's own disks.
"""
import argparse, os, shutil, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scumm.v4 import Game
from acorn import vidc
from mkrooms import convert, DEFAULT_LIFT


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('amiga'); ap.add_argument('out')
    ap.add_argument('--lift', type=int, default=DEFAULT_LIFT)
    a = ap.parse_args(argv)
    game = Game(a.amiga)
    os.makedirs(os.path.join(a.out, 'Rooms'), exist_ok=True)
    os.makedirs(os.path.join(a.out, 'Charsets'), exist_ok=True)
    shutil.copyfile(os.path.join(a.amiga, 'disk1/Rooms/000.LFL'), os.path.join(a.out, 'Index'))
    for n in range(1, 5):
        src = os.path.join(a.amiga, f'disk1/Rooms/90{n}.LFL')
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(a.out, 'Charsets', f'c{n}'))
    os.makedirs(os.path.join(a.out, 'Music'), exist_ok=True)
    shutil.copyfile(os.path.join(a.amiga, 'disk1/Rooms/music.dat'), os.path.join(a.out, 'Music', 'mdat'))
    shutil.copyfile(os.path.join(a.amiga, 'disk1/Rooms/sample.dat'), os.path.join(a.out, 'Music', 'smpl'))
    pals = bytearray(100 * 80)
    total = 0
    for num, (disk, d, ro) in sorted(game.rooms.items()):
        lf = ro - 8
        size = struct.unpack_from('<I', d, lf)[0]
        os.makedirs(os.path.join(a.out, 'Rooms', f'd{num // 10}'), exist_ok=True)
        with open(os.path.join(a.out, 'Rooms', f'd{num // 10}', f'r{num:03d}'), 'wb') as f:
            f.write(d[lf:lf + size])
        total += size
        room = game.room(num)
        try:
            pix, pal, patterns, lut, exact, used = convert(room, a.lift)
        except Exception:                       # e.g. room 88 has no background: palette only
            pal = [tuple(c // 17 for c in rgb) for rgb in room.palette()]
            patterns, _ = vidc.fit(pal, [1] * 32)
            lut = bytes(b for b, _ in vidc.mapping(pal, patterns))
        regs = b''.join(bytes(c * 17 for c in vidc.register_rgb(p)) for p in patterns)
        pals[num * 80:num * 80 + 80] = regs + lut
    with open(os.path.join(a.out, 'Palettes'), 'wb') as f:
        f.write(pals)
    print(f'{len(game.rooms)} rooms ({total // 1024} KB), charsets, palettes -> {a.out}')


if __name__ == '__main__':
    main()
