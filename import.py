#!/usr/bin/env python3
"""Import Monkey Island 1 from your own Amiga disk images and package it for ScarmmVM on RISC OS.

  python3 import.py --engine DIR [--out DIR] [--format F|E] disk1.adf disk2.adf disk3.adf disk4.adf

  --engine  folder holding the scarmmvm engine binaries scarmmvm,ff8 and Installer,ff8
            (a ScarmmVM release, or the build/ folder of a scarmmvm checkout)
  --out     where to write everything (default: ./out)
  --format  F = 1.6 MB HD install floppies (default), E = 800K DD floppies
  --display 4:3|5:4|Letterbox|13  screen shape on VGA monitors and LCDs (default 4:3; use 5:4
            for 1280x1024 panels). Written into !Monkey.!Run, where it can be changed later.
  --jumps   add !Monkey.Jumps, Obey files that start the game at later points (for testing)
  --lift N  brighten dark colours (N = 0-3). Default 0 = true colours, for real machines;
            use 3 for Arculator, which shows the darkest colour levels as black

The disk images may be given in any order; each is recognised by its contents.
Writes:
  out/!Monkey      the ready-to-run application (copy to a hard disc or an emulator's HostFS)
  out/disks/*.adf  ADFS floppy images that install !Monkey onto a hard disc
  out/Data         the converted game data (the engine's own format; for the Mac build)
No game data is ever stored in this repository: everything comes from the images you supply.
"""
import argparse, hashlib, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))
from adfextract import read_adf
import mkdata, mkinstall
from acorn import adfs

# The files the importer needs, by lowercase name, and where the converter expects them.
WANTED = {
    1: {'000.lfl': 'disk1/Rooms/000.LFL', '901.lfl': 'disk1/Rooms/901.LFL',
        '902.lfl': 'disk1/Rooms/902.LFL', '903.lfl': 'disk1/Rooms/903.LFL',
        '904.lfl': 'disk1/Rooms/904.LFL', 'disk01.lec': 'disk1/Rooms/disk01.lec',
        'music.dat': 'disk1/Rooms/music.dat', 'sample.dat': 'disk1/Rooms/sample.dat'},
    2: {'disk02.lec': 'disk2/disk02.lec'},
    3: {'disk03.lec': 'disk3/DISK03.LEC'},
    4: {'disk04.lec': 'disk4/DISK04.LEC'},
}

# Disk images this importer has been tested with (English Amiga release, version 1.2).
KNOWN_MD5 = {
    'eae21eb9c9379df62e9e7cd03d193f3e': 1, '3bdaa6f51a0a3db87978c71dde8cd713': 2,
    'cb8b201e075c87c7e4a830d743c35d7d': 3, '52cfd2ffaf311b6e83a86438f8dc1269': 4,
}


def gather(adf_paths, dest):
    """Extract the game files from the four images into the layout the converter reads."""
    found = {}
    for path in adf_paths:
        md5 = hashlib.md5(open(path, 'rb').read()).hexdigest()
        vol, files = read_adf(path)
        by_name = {os.path.basename(k).lower(): v for k, v in files.items()}
        disk = next((n for n, want in WANTED.items() if f'disk0{n}.lec' in by_name), None)
        if disk is None:
            sys.exit(f'{path}: volume "{vol}" does not look like a Monkey Island Amiga disk')
        note = '' if KNOWN_MD5.get(md5) == disk else '  (not a tested image; trying anyway)'
        print(f'  {os.path.basename(path)}: disk {disk} ("{vol}"){note}')
        for name, rel in WANTED[disk].items():
            if name not in by_name:
                sys.exit(f'{path}: {name} is missing from disk {disk}')
            out = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            open(out, 'wb').write(by_name[name])
        found[disk] = path
    missing = sorted(set(WANTED) - set(found))
    if missing:
        sys.exit('missing disk image(s): ' + ', '.join(f'disk {n}' for n in missing))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('adf', nargs=4, help='the four Amiga disk images (.adf), any order')
    ap.add_argument('--engine', required=True, help='folder with scarmmvm,ff8 and Installer,ff8')
    ap.add_argument('--out', default='out')
    ap.add_argument('--format', choices=['F', 'E'], default='F')
    ap.add_argument('--display', default='4:3', choices=mkinstall.DISPLAYS,
                    help="screen shape on VGA monitors and LCDs (default 4:3; 5:4 for 1280x1024 panels); "
                         "sets ScarmmVM$Display in !Run")
    ap.add_argument('--jumps', action='store_true',
                    help='add !Monkey.Jumps: double-click to start at the SCUMM Bar, the ship, the jungle... (for testing)')
    ap.add_argument('--lift', type=int, default=None, choices=range(4),
                    help='brighten dark colours for Arculator, which shows the darkest levels as black (3 suits it); default 0 = true colours, for real hardware')
    a = ap.parse_args()
    for f in ('scarmmvm,ff8', 'Installer,ff8'):
        if not os.path.exists(os.path.join(a.engine, f)):
            sys.exit(f'{a.engine}: {f} not found (build ScarmmVM or download a release first)')

    print('Reading disk images')
    with tempfile.TemporaryDirectory() as tmp:
        gather(a.adf, tmp)
        print('Converting game data')
        data = os.path.join(a.out, 'Data')
        argv = [tmp, data] + (['--lift', str(a.lift)] if a.lift is not None else [])
        mkdata.main(argv)

    print('Packaging for RISC OS')
    items = mkinstall.app_items(data, a.engine, a.display, a.jumps)
    print('  application:', mkinstall.write_app(items, a.out))
    installer = open(os.path.join(a.engine, 'Installer,ff8'), 'rb').read()
    fmt = adfs.FORMAT_E if a.format == 'E' else adfs.FORMAT_F
    disks = mkinstall.build_disks(items, installer, os.path.join(a.out, 'disks'), fmt)
    print(f'Done: {len(disks)} install floppies in {os.path.join(a.out, "disks")}')


if __name__ == '__main__':
    main()
