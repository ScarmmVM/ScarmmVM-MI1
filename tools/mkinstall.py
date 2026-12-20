#!/usr/bin/env python3
"""Package the converted game for RISC OS: an application folder and/or floppy install disks.

  mkinstall.py <datadir from mkdata.py> <engine dir with scarmmvm,ff8 and Installer,ff8> <outdir> [E|F]

Application: <outdir>/!Monkey, ready to copy to a hard disc or into an emulator's HostFS
(filetypes are given the ",xxx" filename suffixes that HostFS and most transfer tools use).

Floppies: Disk 1 holds !Install (Obey), Installer and Install.<app files...>; following disks
hold Install.<more data>. Each disk has 'Disk' (its label) and, except the last, 'Next' (the
next disk's label). The installer copies Install.* from each disk into the destination
(default ADFS::4.$.!Monkey). F = 1.6 MB HD disks, E = 800K DD disks.
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from acorn import adfs
from acorn.adfs_read import Reader

APP = '!Monkey'

DISPLAYS = ('4:3', '5:4', 'Letterbox', '13')


def run_file(display='4:3'):
    """The application's !Run (an Obey file)."""
    return ('| Monkey Island for the A3020, running on ScarmmVM. F5 = save/load menu, Ctrl-Q quits.\n'
            '| Screen on VGA monitors and LCDs: 4:3 fills the screen; 5:4 is the right shape on\n'
            '| 1280x1024 panels; Letterbox doubles every line; 13 uses mode 13 (TV monitors always do).\n'
            f'Set ScarmmVM$Display {display}\n'
            'Set Monkey$Dir <Obey$Dir>\n'
            'WimpSlot -min 2500K -max 2500K\n'
            'Run <Monkey$Dir>.scarmmvm <Monkey$Dir>.Data %*0\n').encode()
INSTALL = (b'| Install Monkey Island (ScarmmVM) onto the hard disc. Optional argument: destination.\n'
           b'WimpSlot -min 600K -max 600K\n'
           b'Run <Obey$Dir>.Installer %*0\n')


# Start-up jump codes (the LucasArts testers' codes; see the README), as Obey files in
# !Monkey.Jumps. Names fit RISC OS 3.10's 10-character limit.
JUMPS = [
    ('Bar',        666,  'Part I, the SCUMM Bar'),
    ('Kitchen',    41,   'Part I, the SCUMM Bar kitchen (room 41)'),
    ('Bridge',     555,  'Part I, the bridge'),
    ('Forest',     901,  'Part I, the first forest screen'),
    ('Treasure',   800,  'Part I, the treasure'),
    ('Ship',       2222, 'Part II, on the ship'),
    ('Galley',     2221, "Part II, the ship's galley"),
    ('Jungle',     4444, 'Part III, the jungle on Monkey Island'),
    ('Hut',        5555, "Part III, the cannibals' hut"),
    ('Beach',      7777, 'Part III, the beach'),
    ('MonkeyHead', 6666, 'Part III, the giant monkey head'),
    ('Cliffs',     8888, 'Part IV, the cliffs'),
    ('Church',     8989, 'Part IV, the church'),
]


def jump_file(code, what):
    return (f'| Start Monkey Island at {what} (start-up code {code}).\n'
            '| Only what that point needs is set up: save before experimenting.\n'
            f'Run <Obey$Dir>.^.!Run {code}\n').encode()


def app_items(datadir, enginedir, display='4:3', jumps=False):
    """Everything inside the application: (path components, bytes, filetype), app files first."""
    def rd(*p): return open(os.path.join(*p), 'rb').read()
    items = [(['!Run'], run_file(display), 0xFEB), (['scarmmvm'], rd(enginedir, 'scarmmvm,ff8'), 0xFF8)]
    for name in ('Index', 'Palettes'):
        items.append((['Data', name], rd(datadir, name), 0xFFD))
    for sub in ('Charsets', 'Music'):
        for name in sorted(os.listdir(os.path.join(datadir, sub))):
            items.append((['Data', sub, name], rd(datadir, sub, name), 0xFFD))
    for dec in sorted(os.listdir(os.path.join(datadir, 'Rooms')), key=lambda d: int(d[1:])):
        for name in sorted(os.listdir(os.path.join(datadir, 'Rooms', dec))):
            items.append((['Data', 'Rooms', dec, name], rd(datadir, 'Rooms', dec, name), 0xFFD))
    if jumps:       # last, so they fill the space left on the final install floppy
        items += [(['Jumps', name], jump_file(code, what), 0xFEB) for name, code, what in JUMPS]
    return items


def write_app(items, outdir):
    """Write the application folder with ,xxx filetype suffixes (data files left plain)."""
    root = os.path.join(outdir, APP)
    for path, data, ftype in items:
        full = os.path.join(root, *path)
        if ftype != 0xFFD:
            full += f',{ftype:03x}'
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, 'wb') as f:
            f.write(data)
    return root


def build_disks(items, installer, outdir, fmt=adfs.FORMAT_F):
    capacity = fmt.disc_size - 64 * 1024          # leave room for maps, directories, rounding
    disks, cur, used = [], [], len(installer) + 4096
    for it in items:
        size = (len(it[1]) + 1023) // 1024 * 1024
        if used + size > capacity:
            disks.append(cur); cur, used = [], 4096
        cur.append(it); used += size
    disks.append(cur)

    os.makedirs(outdir, exist_ok=True)
    # A fresh disc ID per build: FileCore caches directories by disc ID, so a rebuilt disc with
    # the old ID would be read through stale cached maps.
    build_id = int(time.time()) & 0xFFF0
    outs = []
    for n, content in enumerate(disks, 1):
        label = f'Monkey{n}'
        img = adfs.ADFSImage(label, disc_id=(build_id + n) & 0xFFFF, fmt=fmt)
        if n == 1:
            img.add_file(['!Install'], INSTALL, 0xFEB)
            img.add_file(['Installer'], installer, 0xFF8)
        img.add_file(['Disk'], label.encode() + b'\n', 0xFFF)
        if n < len(disks):
            img.add_file(['Next'], f'Monkey{n + 1}\n'.encode(), 0xFFF)
        img.add_dir(['Install'])
        for path, data, ftype in content:
            img.add_file(['Install'] + path, data, ftype)
        out = os.path.join(outdir, f'monkey{n}_{fmt.name.lower()}.adf')
        data = img.build()
        # Verify: every file must read back identically through the independent reader.
        expect = {('Install',) + tuple(p): d for p, d, _ in content}
        got = {path: d for path, _, d in Reader(data).walk() if path[0] == 'Install'}
        assert got == expect, f'disk {n}: read-back mismatch'
        open(out, 'wb').write(data)
        print(f'  {out}: {len(content)} files, {sum(len(d) for _, d, _ in content) // 1024} KB')
        outs.append(out)
    return outs


def main():
    datadir, enginedir, outdir = sys.argv[1:4]
    fmt = adfs.FORMAT_E if len(sys.argv) > 4 and sys.argv[4] == 'E' else adfs.FORMAT_F
    items = app_items(datadir, enginedir)
    installer = open(os.path.join(enginedir, 'Installer,ff8'), 'rb').read()
    print('application:', write_app(items, outdir))
    build_disks(items, installer, os.path.join(outdir, 'disks'), fmt)


if __name__ == '__main__':
    main()
