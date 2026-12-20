#!/usr/bin/env python3
"""Disassemble Monkey Island (Amiga, SCUMM v4) scripts.
   disasm.py <extracted-amiga-dir> global <n>       global script
   disasm.py <extracted-amiga-dir> room <n>         a room's entry/exit/local scripts and object verbs
   disasm.py <extracted-amiga-dir> stats            decode everything, report errors and opcode usage
   disasm.py <extracted-amiga-dir> all <outdir>     write global.txt and roomNNN.txt listings"""
import os, struct, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scumm.v4 import Game
from scumm import disasm

HERE = os.path.dirname(os.path.abspath(__file__))
disasm.load_table(os.path.join(HERE, 'scumm', 'opcodes_v5.txt'))


def listing(title, code, out=sys.stdout, stats=None, start=0):
    if out:
        print(f'\n; ===== {title} ({len(code)} bytes)', file=out)
    for pc, name, text, raw in disasm.disassemble(code, start):
        if stats is not None:
            stats['ops'][name] += 1
            if name == 'ERROR':
                stats['errors'].append(f'{title} @{pc:04x}: {text}')
        if out:
            print(f'  {pc:04x}: {name:18s} {text}', file=out)


def room_scripts(game, num):
    """Yields (title, code, start) for a room's EN, EX, LS blocks and object verb entries."""
    r = game.room(num)
    d = r.d
    for tag in ('EN', 'EX'):
        for o, size in r.chunks.get(tag, []):
            yield f'room {num} {"entry" if tag == "EN" else "exit"}', d[o + 6:o + size], 0
    for o, size in r.chunks.get('LS', []):
        yield f'room {num} local script {d[o + 6]}', d[o + 7:o + size], 0
    for o, size in r.chunks.get('OC', []):
        oc = d[o:o + size]
        oid = struct.unpack_from('<H', oc, 6)[0]
        name = oc[oc[18]:].split(b'\0')[0].decode('latin-1')
        p, entries = 19, []
        while oc[p]:
            entries.append((oc[p], struct.unpack_from('<H', oc, p + 1)[0])); p += 3
        for verb, off in entries:
            yield f'room {num} object {oid} "{name}" verb {verb}', oc, off


def main():
    game = Game(sys.argv[1])
    what = sys.argv[2]
    if what == 'global':
        listing(f'global script {sys.argv[3]}', game.script(int(sys.argv[3])))
    elif what == 'room':
        for title, code, start in room_scripts(game, int(sys.argv[3])):
            listing(title, code, start=start)
    elif what == 'all':
        out = sys.argv[3]
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, 'global.txt'), 'w') as f:
            for i in range(len(game._index_list('0S'))):
                try:
                    listing(f'global script {i}', game.script(i), f)
                except (KeyError, ValueError):
                    pass
        for rnum in sorted(game.rooms):
            with open(os.path.join(out, f'room{rnum:03d}.txt'), 'w') as f:
                for title, code, start in room_scripts(game, rnum):
                    listing(title, code, f, start=start)
    elif what == 'stats':
        stats = {'ops': Counter(), 'errors': []}
        n = 0
        for i in range(len(game._index_list('0S'))):
            try:
                code = game.script(i)
            except (KeyError, ValueError):
                continue
            listing(f'global {i}', code, None, stats); n += 1
        for rnum in sorted(game.rooms):
            for title, code, start in room_scripts(game, rnum):
                listing(title, code, None, stats, start); n += 1
        print(f'{n} scripts/entry points, {sum(stats["ops"].values())} instructions decoded')
        print(f'{len(stats["errors"])} decode errors')
        for e in stats['errors'][:25]:
            print('  ' + e)
        print('opcode usage:', ', '.join(f'{k}:{v}' for k, v in stats['ops'].most_common()))


main()
