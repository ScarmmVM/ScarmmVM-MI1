"""Write Acorn ADFS E (800 KB) and F (1.6 MB) format floppy images (new map, "Nick" directories).

E has one zone, 128 bytes per map bit, no boot block; the two map copies start at
address 0 and the root directory follows at 0x800 (indirect address 0x203).

Layout of a blank F disc as RISC OS 3.10 formats it (verified byte-for-byte against
`*Format 0 F`, see selftest()):
  0x000-0xFFF   boot area, map fragment id 2. Boot block at 0xC00 (defect list, disc record
                at +0x1C0, checksum at +0x1FF)
  zone 2 start  two copies of the 4-sector map, then the 2 KB root directory (fragment id 2,
                root indirect address 0x209 = id 2, sector 8 of the fragment)
Map: 4 zones of 6592 bits (1 bit = 64 bytes); zone 0's first 480 bits hold the disc record.
A fragment is: 15-bit id, zeros, a terminating 1 bit (minimum 16 bits = 1 KB).
Free fragments are chained through their id fields (bit offsets); FreeLink at zone byte 1.

Every file and directory gets its own fragment id (no sharing), chosen in the id range
of the zone where its data starts, as FileCore searches from that zone.
"""
import struct, time

SECSIZE = 1024
IDLEN = 15
DIR_SIZE = 2048
DIR_MAX_ENTRIES = (DIR_SIZE - 5 - 41) // 26          # 77


class Format:
    """Geometry of an ADFS new-map floppy format (values as RISC OS 3.10 formats them)."""
    def __init__(self, name, secspertrack, density, log2bpmb, nzones, zone_spare, boot_block):
        self.name, self.secspertrack, self.density = name, secspertrack, density
        self.log2bpmb, self.bpmb = log2bpmb, 1 << log2bpmb
        self.nzones, self.zone_spare, self.boot_block = nzones, zone_spare, boot_block
        self.disc_size = 80 * 2 * secspertrack * SECSIZE
        self.zone_bits = 8 * SECSIZE - zone_spare
        self.ids_per_zone = self.zone_bits // (IDLEN + 1)
        self.disc_units = self.disc_size // self.bpmb
        self.map_zone = nzones // 2
        self.root_indaddr = (2 << 8) | (2 * nzones + 1)  # fragment 2, just after the 2 map copies

    def zone_start_unit(self, z):
        """Disc address (in map-bit units) of zone z's first map bit."""
        return z * self.zone_bits - 480


FORMAT_E = Format('E', 5, 2, 7, 1, 1312, boot_block=False)    # 800 KB, double density
FORMAT_F = Format('F', 10, 4, 6, 4, 1600, boot_block=True)    # 1.6 MB, high density
ROOT_ID = 2


def ror13(v):
    return ((v >> 13) | (v << 19)) & 0xFFFFFFFF


def zone_check(m):
    """FileCore ZoneCheck over one map sector (byte 0 is the result)."""
    v0 = v1 = v2 = v3 = 0
    for i in range(len(m) - 4, 0, -4):
        v0 += m[i] + (v3 >> 8); v3 &= 0xff
        v1 += m[i + 1] + (v0 >> 8); v0 &= 0xff
        v2 += m[i + 2] + (v1 >> 8); v1 &= 0xff
        v3 += m[i + 3] + (v2 >> 8); v2 &= 0xff
    v0 += v3 >> 8
    v1 += m[1] + (v0 >> 8)
    v2 += m[2] + (v1 >> 8)
    v3 += m[3] + (v2 >> 8)
    return (v0 ^ v1 ^ v2 ^ v3) & 0xff


def boot_checksum(b):
    r = 0
    for i in range(510, -1, -1):
        r = (r & 0xff) + (r >> 8) + b[i]
    return r & 0xff


def dir_checkbyte(d, nentries):
    """Directory check byte (as in Linux fs/adfs dir_f.c) for a 2 KB Nick directory."""
    last = 5 + 26 * nentries                        # offset of the terminating 0 byte
    chk, p = 0, 0
    while p + 4 <= (last & ~3):
        chk = struct.unpack_from('<I', d, p)[0] ^ ror13(chk); p += 4
    while p < last:
        chk = d[p] ^ ror13(chk); p += 1
    for p in range(2008, 2044, 4):
        chk = struct.unpack_from('<I', d, p)[0] ^ ror13(chk)
    return (chk ^ (chk >> 8) ^ (chk >> 16) ^ (chk >> 24)) & 0xff


def disc_record(f, name=b'', disc_id=0):
    return struct.pack('<BBBBBBBBBBHIIH10sIIBBBBI',
                       10, f.secspertrack, 2, f.density, IDLEN, f.log2bpmb, 1, 0, 0, f.nzones, f.zone_spare,
                       f.root_indaddr, f.disc_size, disc_id, name, 0, 0, 0, 0, 0, 0, 0) + bytes(12)   # 60 bytes


def riscos_time(t=None):
    """Centiseconds since 1900-01-01 as a 40-bit value."""
    t = time.time() if t is None else t
    return int((t + 2208988800) * 100) & 0xFFFFFFFFFF


class _Dir:
    def __init__(self, name, parent):
        self.name, self.parent = name, parent
        self.entries = {}                           # lower-case name -> (name, object)
        self.indaddr = None


class _File:
    def __init__(self, data, filetype, stamp):
        self.data, self.filetype, self.stamp = data, filetype, stamp
        self.indaddr = None


class ADFSImage:
    def __init__(self, disc_name='Disc', disc_id=0x1234, stamp=None, fmt=None):
        self.f = fmt or FORMAT_F
        self.disc_name = disc_name.encode('latin-1')[:10]
        self.disc_id = disc_id & 0xffff
        self.stamp = riscos_time() if stamp is None else stamp
        self.root = _Dir(self.disc_name, None)

    # ---------------------------------------------------------------- building
    def _dir_for(self, path, create=True):
        d = self.root
        for part in path:
            key = part.lower()
            if key not in d.entries:
                if not create:
                    raise KeyError(part)
                d.entries[key] = (part, _Dir(part.encode('latin-1'), d))
            d = d.entries[key][1]
            if not isinstance(d, _Dir):
                raise ValueError(f'{part} is a file')
        return d

    def add_file(self, path, data, filetype=0xFFD, stamp=None):
        """path: RISC OS path components, e.g. ['Rooms', 'r033']."""
        for p in path:
            if not (0 < len(p) <= 10) or any(c in p for c in ' .:*#$&@^%\\"|'):
                raise ValueError(f'bad RISC OS name {p!r}')
        d = self._dir_for(path[:-1])
        if len(d.entries) >= DIR_MAX_ENTRIES and path[-1].lower() not in d.entries:
            raise ValueError(f'directory {"/".join(path[:-1]) or "$"} is full ({DIR_MAX_ENTRIES} entries)')
        d.entries[path[-1].lower()] = (path[-1], _File(bytes(data), filetype, self.stamp if stamp is None else stamp))

    def add_dir(self, path):
        self._dir_for(path)

    # ---------------------------------------------------------------- output
    def build(self):
        f = self.f
        DISC_SIZE, NZONES, ZONE_BITS, BPMB = f.disc_size, f.nzones, f.zone_bits, f.bpmb
        IDS_PER_ZONE, DISC_UNITS, MAP_ZONE = f.ids_per_zone, f.disc_units, f.map_zone
        ROOT_INDADDR, zone_start_unit = f.root_indaddr, f.zone_start_unit
        img = bytearray(DISC_SIZE)
        zones = [bytearray(SECSIZE) for _ in range(NZONES)]
        used = [[False] * ZONE_BITS for _ in range(NZONES)]   # per zone, relative bit 0 = first map bit

        def mark(z, start, length, frag_id):
            """Write fragment (start/length in bits relative to the zone's first map bit)."""
            base = 32 + start
            for k in range(length):
                used[z][start + k] = True
            for k in range(IDLEN):
                if frag_id >> k & 1:
                    zones[z][(base + k) >> 3] |= 1 << ((base + k) & 7)
            e = base + length - 1
            zones[z][e >> 3] |= 1 << (e & 7)

        # Zone 0: disc record occupies relative bits 0..479.
        for k in range(480):
            used[0][k] = True
        if f.boot_block:
            mark(0, 480, 4096 // BPMB, ROOT_ID)              # boot area 0-0xFFF (boot block at 0xC00)
        # Map + root: 2 map copies + root dir, at the first free bit of the map zone.
        map_rel = 480 if MAP_ZONE == 0 and not f.boot_block else 0
        map_bits = (2 * NZONES * SECSIZE + DIR_SIZE) // BPMB
        mark(MAP_ZONE, map_rel, map_bits, ROOT_ID)
        # Area past the end of the disc in the last zone: id 1 (unusable).
        z = NZONES - 1
        end_rel = DISC_UNITS - zone_start_unit(z)
        if end_rel < ZONE_BITS:
            mark(z, end_rel, ZONE_BITS - end_rel, 1)

        next_id = [max(3, zz * IDS_PER_ZONE) for zz in range(NZONES)]
        cursor = [0, 0]                                      # zone, relative bit

        def alloc(nbytes):
            """Allocate whole 1 KB blocks for nbytes; returns indirect address, writes map."""
            units = max(IDLEN + 1, -(-max(nbytes, 1) // SECSIZE) * (SECSIZE // BPMB))
            frags = []
            while units:
                z, b = cursor
                if z >= NZONES:
                    raise ValueError('disc full')
                while b < ZONE_BITS and used[z][b]:
                    b += 1
                run = 0
                while b + run < ZONE_BITS and not used[z][b + run] and run < units:
                    run += 1
                if run < IDLEN + 1 or (units - run and units - run < IDLEN + 1):
                    # too small to hold a fragment (or would leave an unusable tail): move on
                    if run >= IDLEN + 1 and units - run < IDLEN + 1:
                        run -= (IDLEN + 1)                   # leave room so the remainder is >= 16
                        if run >= IDLEN + 1:
                            frags.append((z, b, run)); units -= run
                            for k in range(run): used[z][b + k] = True
                            cursor[:] = [z, b + run]
                            continue
                    cursor[:] = [z, b + max(run, 1)] if b < ZONE_BITS else [z + 1, 0]
                    if cursor[1] >= ZONE_BITS:
                        cursor[:] = [z + 1, 0]
                    continue
                frags.append((z, b, run)); units -= run
                for k in range(run): used[z][b + k] = True
                cursor[:] = [z, b + run] if b + run < ZONE_BITS else [z + 1, 0]
            fz = frags[0][0]
            fid = next_id[fz]; next_id[fz] += 1
            if fid >= (fz + 1) * IDS_PER_ZONE or fid >= 1 << IDLEN:
                raise ValueError('out of fragment ids in zone')
            for z, b, n in frags:
                for k in range(n): used[z][b + k] = False   # mark() sets them again
                mark(z, b, n, fid)
            return fid << 8, frags

        def write_frags(frags, data):
            pos = 0
            for z, b, n in frags:
                addr = (zone_start_unit(z) + b) * BPMB
                chunk = data[pos:pos + n * BPMB]
                img[addr:addr + len(chunk)] = chunk
                pos += n * BPMB

        # Allocate everything (directories first, breadth-first), then write directories.
        order, queue = [], [self.root]
        while queue:
            d = queue.pop(0)
            order.append(d)
            for _, obj in sorted(d.entries.values(), key=lambda e: e[0].lower()):
                if isinstance(obj, _Dir):
                    queue.append(obj)
        dir_frags = {}
        self.root.indaddr = f.root_indaddr
        for d in order[1:]:
            d.indaddr, dir_frags[id(d)] = alloc(DIR_SIZE)
        for d in order:
            for _, obj in d.entries.values():
                if isinstance(obj, _File):
                    obj.indaddr, frags = alloc(len(obj.data))
                    write_frags(frags, obj.data)

        map_addr = (zone_start_unit(MAP_ZONE) + map_rel) * BPMB
        root_addr = map_addr + 2 * NZONES * SECSIZE
        for d in order:
            raw = self._dir_bytes(d)
            if d is self.root:
                img[root_addr:root_addr + DIR_SIZE] = raw
            else:
                write_frags(dir_frags[id(d)], raw)

        # Free space chains, then zone headers and checks.
        for z in range(NZONES):
            frees, b = [], 0
            while b < ZONE_BITS:
                if used[z][b]:
                    b += 1; continue
                s = b
                while b < ZONE_BITS and not used[z][b]:
                    b += 1
                if b - s >= IDLEN + 1:
                    frees.append((s, b - s))
                else:
                    raise AssertionError('unusable free gap')
            for k, (s, n) in enumerate(frees):
                nxt = frees[k + 1][0] - s if k + 1 < len(frees) else 0
                mark(z, s, n, nxt)
                for j in range(n): used[z][s + j] = False
            link = (32 + frees[0][0] - 8) if frees else 0
            struct.pack_into('<H', zones[z], 1, 0x8000 | link)
        zones[0][4:64] = disc_record(f, self.disc_name.ljust(10, b' '), self.disc_id)
        for z in range(NZONES):
            zones[z][3] = 0xff if z == NZONES - 1 else 0
            zones[z][0] = zone_check(zones[z])
        m = b''.join(bytes(z) for z in zones)
        img[map_addr:map_addr + len(m)] = m
        img[map_addr + len(m):map_addr + 2 * len(m)] = m

        if f.boot_block:
            bb = bytearray(512)
            struct.pack_into('<I', bb, 0, 0x20000000)        # empty defect list
            bb[0x1c0:0x1c0 + 60] = disc_record(f)
            bb[0x1ff] = boot_checksum(bb)
            img[0xc00:0xe00] = bb
        return bytes(img)

    def _dir_bytes(self, d):
        raw = bytearray(DIR_SIZE)
        raw[1:5] = b'Nick'
        p = 5
        items = sorted(d.entries.values(), key=lambda e: e[0].lower())
        for name, obj in items:
            nm = name.encode('latin-1')
            raw[p:p + 10] = (nm + b'\r' if len(nm) < 10 else nm).ljust(10, b'\0')
            if isinstance(obj, _Dir):
                load = 0xFFFFFD00 | (self.stamp >> 32)
                exec_ = self.stamp & 0xFFFFFFFF
                length, attr = DIR_SIZE, 0x08
            else:
                load = 0xFFF00000 | (obj.filetype << 8) | (obj.stamp >> 32)
                exec_ = obj.stamp & 0xFFFFFFFF
                length, attr = len(obj.data), 0x03
            struct.pack_into('<III', raw, p + 10, load, exec_, length)
            raw[p + 22:p + 25] = obj.indaddr.to_bytes(3, 'little')
            raw[p + 25] = attr
            p += 26
        tail = 2007
        parent = d.parent.indaddr if d.parent else self.f.root_indaddr
        raw[tail + 3:tail + 6] = parent.to_bytes(3, 'little')
        title = d.name[:18] + b'\r'
        raw[tail + 6:tail + 6 + len(title)] = title
        nm = d.name[:9] + b'\r' if len(d.name) < 10 else d.name[:10]
        raw[tail + 25:tail + 25 + len(nm)] = nm
        raw[tail + 36:tail + 40] = b'Nick'
        raw[DIR_SIZE - 1] = dir_checkbyte(raw, len(items))
        return bytes(raw)


def selftest(reference_path, fmt, disc_id):
    """Our blank disc must equal RISC OS's `*Format 0 <fmt> Scarm Y` output."""
    ref = open(reference_path, 'rb').read()
    ours = ADFSImage('Scarm', disc_id, fmt=fmt).build()
    return [i for i in range(fmt.disc_size) if ours[i] != ref[i]]
