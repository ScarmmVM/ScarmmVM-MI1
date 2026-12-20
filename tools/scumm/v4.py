"""SCUMM v4 resource reader for the Amiga release of Monkey Island 1.

Format notes (verified against ScummVM engines/scumm and the data):
- 000.LFL: plaintext index, 6-byte block headers (u32le size incl. header, 2-char tag).
- DISKnn.LEC: every byte XOR 0x69. LE -> FO (room offsets) + LF (u16 room number, then RO).
- RO children: HD (u16 width, height, numObjects), CC, SP, BX, PA, SA, BM, OI, NL, SL, OC, EX, EN, LC, LS.
- PA: u16 byte count (96), then 32 RGB triples (VGA 6-bit*4+3). The Amiga shows the top nibble; entries 0-15 are ignored
  and replaced by a fixed hardware palette (AMIGA_MI_PALETTE); the room uses 16-31.
- BM (after the 6-byte header): u32le smapLen, then u32le strip offsets (one per 8-px column,
  relative to the start of smapLen), then strips; Z-planes follow at smapLen.
  Each strip: 1 codec byte (10 = BMCOMP_PIX32) + column-major RLE of 4-bit colours, +16.
"""
import struct, os

AMIGA_MI_PALETTE = [
    (0x00,0x00,0x00),(0x00,0x00,0xAA),(0x00,0x88,0x22),(0x00,0x66,0x77),
    (0xBB,0x66,0x66),(0xAA,0x22,0xAA),(0x88,0x55,0x22),(0x77,0x77,0x77),
    (0x33,0x33,0x33),(0x22,0x55,0xDD),(0x22,0xDD,0x44),(0x00,0xCC,0xFF),
    (0xFF,0x99,0x99),(0xFF,0x55,0xFF),(0xFF,0xFF,0x77),(0xFF,0xFF,0xFF),
]

def blocks(d, o, end):
    while o + 6 <= end:
        size, tag = struct.unpack_from('<I2s', d, o)
        if size < 6 or o + size > end:
            raise ValueError(f'bad block {tag!r} size {size} at {o:#x}')
        yield o, size, tag.decode('latin-1')
        o += size

class Object:
    """A room object (OC code block + optional OI image). Fields per ScummEngine_v4::resetRoomObject."""
    def __init__(self, d, oc, oi):
        self.id = struct.unpack_from('<H', d, oc + 6)[0]
        self.x = d[oc + 9] * 8
        self.y = (d[oc + 10] & 0x7f) * 8
        self.parentstate = 1 if d[oc + 10] & 0x80 else 0
        self.width = d[oc + 11] * 8
        self.parent = d[oc + 12]                     # local slot (1-based), 0 = none
        self.walk_x, self.walk_y = struct.unpack_from('<hh', d, oc + 13)
        self.dir = d[oc + 17] & 7
        self.height = d[oc + 17] & 0xf8
        self.d, self.oi = d, oi                      # oi = (offset, size) or None

    def image(self):
        """Decoded image as palette indices (width*height), or None if the object has none."""
        if not self.oi or self.oi[1] <= 8 or not self.width or not self.height:
            return None
        o, size = self.oi
        smap = self.d[o + 8:o + size]
        out = bytearray(self.width * self.height)
        for strip in range(self.width // 8):
            off = struct.unpack_from('<I', smap, 4 + strip * 4)[0]
            if smap[off] != 10:
                raise ValueError(f'object {self.id}: codec {smap[off]}')
            decode_pix32(smap, off + 1, out, self.width, self.height, strip * 8)
        return out


class Room:
    def __init__(self, num, d, ro):
        self.num, self.d = num, d
        self.chunks = {}
        rsize = struct.unpack_from('<I', d, ro)[0]
        for o, size, tag in blocks(d, ro + 6, ro + rsize):
            self.chunks.setdefault(tag, []).append((o, size))
        o, _ = self.chunks['HD'][0]
        self.width, self.height, self.num_objects = struct.unpack_from('<HHH', d, o + 6)

    def chunk(self, tag, i=0):
        o, size = self.chunks[tag][i]
        return self.d[o + 6:o + size]

    def objects(self):
        """Objects in local slot order (slot = index + 1), images matched by id."""
        images = {}
        for o, size in self.chunks.get('OI', []):
            images.setdefault(struct.unpack_from('<H', self.d, o + 6)[0], (o, size))
        return [Object(self.d, o, images.get(struct.unpack_from('<H', self.d, o + 6)[0]))
                for o, size in self.chunks.get('OC', [])]

    def composite(self, states):
        """Background with objects drawn as ScummVM's drawRoomObjects would at room entry.
        states: dict object id -> state (from Game.object_states())."""
        pix = self.background()
        objs = self.objects()
        st = [states.get(ob.id, 0) for ob in objs]
        for i in range(len(objs) - 1, -1, -1):               # reverse slot order
            ob = objs[i]
            if not st[i] & 0xF:
                continue
            k, draw = i, False
            while True:                                      # parent chain must agree
                a = objs[k].parentstate
                if not objs[k].parent:
                    draw = True; break
                k = objs[k].parent - 1
                if not (0 <= k < len(objs)) or (st[k] & 0xF) != a:
                    break
            img = ob.image() if draw else None
            if img is None:
                continue
            for y in range(min(ob.height, self.height - ob.y)):
                row = img[y * ob.width:(y + 1) * ob.width]
                w = min(ob.width, self.width - ob.x)
                pix[(ob.y + y) * self.width + ob.x:(ob.y + y) * self.width + ob.x + w] = row[:w]
        return pix

    def palette(self):
        """32 entries as the Amiga displays them (4 bits per gun)."""
        pa = self.chunk('PA')
        assert struct.unpack_from('<H', pa, 0)[0] == 96, 'PA should hold 32 RGB triples'
        pa = pa[2:]                      # skip the u16 byte count
        room = [tuple((pa[k*3 + j] >> 4) * 0x11 for j in range(3)) for k in range(16, 32)]
        return AMIGA_MI_PALETTE + room

    def background(self):
        """Background as a bytearray of palette indices (width*height)."""
        bm = self.chunk('BM')
        w, h = self.width, self.height
        out = bytearray(w * h)
        for strip in range(w // 8):
            off = struct.unpack_from('<I', bm, 4 + strip * 4)[0]
            codec = bm[off]
            if codec != 10:
                raise ValueError(f'room {self.num} strip {strip}: unsupported codec {codec}')
            decode_pix32(bm, off + 1, out, w, h, strip * 8)
        return out

def decode_pix32(src, p, out, pitch, height, x0):
    """BMCOMP_PIX32 / drawStripEGA: column-major RLE over an 8-pixel-wide strip."""
    x = y = 0
    def put(c):
        nonlocal x, y
        out[y * pitch + x0 + x] = c
        y += 1
        if y >= height:
            y = 0; x += 1
    while x < 8:
        color = src[p]; p += 1
        if color & 0x80:
            run = color & 0x3f
            if color & 0x40:            # dithered pair run
                color = src[p]; p += 1
                if run == 0:
                    run = src[p]; p += 1
                for z in range(run):
                    if x >= 8: break
                    put(16 + ((color & 0xf) if z & 1 else (color >> 4)))
            else:                       # copy from the pixel to the left
                if run == 0:
                    run = src[p]; p += 1
                for z in range(run):
                    if x >= 8: break
                    left = out[y * pitch + x0 + x - 1] if x0 + x > 0 else 0
                    put(left)
        else:
            run = color >> 4
            if run == 0:
                run = src[p]; p += 1
            for z in range(run):
                if x >= 8: break
                put(16 + (color & 0xf))
    return p

class Costume:
    """Classic SCUMM costume (format 0x58 = 16 colours). Offsets are relative to the CO block start
    (GF_SMALL_HEADER: ClassicCostumeLoader uses the block itself as _baseptr)."""
    def __init__(self, num, d, base):
        self.num, self.d, self.base = num, d, base
        self.size = struct.unpack_from('<I', d, base)[0]
        self.num_anims = d[base + 6]
        self.format = d[base + 7] & 0x7f
        self.mirror = bool(d[base + 7] & 0x80)
        if self.format not in (0x58, 0x59):
            raise ValueError(f'costume {num}: format {self.format:#x}')
        self.num_colors = 16 if self.format == 0x58 else 32
        self.palette = list(d[base + 8:base + 8 + self.num_colors])
        p = base + 8 + self.num_colors
        self.anim_cmds = base + struct.unpack_from('<H', d, p)[0]
        self.frame_offsets = p + 2                    # 16 limbs x u16
        self.data_offsets = p + 34                    # num_anims x u16

    def limb_frame_ptr(self, limb):
        return self.base + struct.unpack_from('<H', self.d, self.frame_offsets + limb * 2)[0]

    def picture(self, limb, code):
        """Decode frame `code` of `limb`: (w, h, relx, rely, movex, movey, pixels as costume colour 0-15)."""
        d = self.d
        src = self.base + struct.unpack_from('<H', d, self.limb_frame_ptr(limb) + code * 2)[0]
        w, h, rx, ry, mx, my = struct.unpack_from('<HHhhhh', d, src)
        if not (0 < w <= 320 and 0 < h <= 200):
            raise ValueError('bad picture header')
        shr, mask = (4, 15) if self.num_colors == 16 else (3, 7)
        out = bytearray(w * h)
        p, x, y = src + 12, 0, 0
        while x < w:                                  # column-major runs (BaseCostumeRenderer::byleRLEDecode)
            b = d[p]; p += 1
            color, n = b >> shr, b & mask
            if n == 0:
                n = d[p]; p += 1
            for _ in range(n):
                if x >= w:
                    break
                out[y * w + x] = color
                y += 1
                if y >= h:
                    y = 0; x += 1
        return w, h, rx, ry, mx, my, out


def costume_pose(c, facing, frames=(1, 3)):
    """Limb frame codes for an actor showing `frames` in order (default init then stand),
    facing 0=W 1=E 2=S 3=N (ClassicCostumeLoader::costumeDecodeData, usemask 0xFFFF).
    Returns {limb: frame code}."""
    d, cur = c.d, {}
    for frame in frames:
        anim = facing + frame * 4
        if anim > c.num_anims:
            continue
        off = struct.unpack_from('<H', d, c.data_offsets + anim * 2)[0]
        if off == 0:
            continue
        r = c.base + off
        mask = struct.unpack_from('<H', d, r)[0]; r += 2
        for limb in range(16):
            if mask & (0x8000 >> limb):
                j = struct.unpack_from('<H', d, r)[0]; r += 2
                if j == 0xFFFF:
                    cur.pop(limb, None)
                    continue
                r += 1                                # extra: length / no-loop flag
                cmd = d[c.anim_cmds + j]
                if cmd in (0x79, 0x7A):               # stop / start limb
                    continue
                cur[limb] = cmd & 0x7f
    return cur


def draw_actor(dst, dw, dh, c, x, y, facing, frames=(1, 3)):
    """Draw costume `c` with feet at (x, y) into dst (palette indices). Mirrors as BaseCostumeRenderer."""
    to_right = facing != 0 or c.mirror
    xmove = ymove = 0
    for limb, code in sorted(costume_pose(c, facing, frames).items()):
        if code == 0x7B:
            continue
        w, h, rx, ry, mx, my, px = c.picture(limb, code)
        xc, yc = xmove + rx, ymove + ry
        xmove += mx; ymove -= my
        if not to_right:
            xc = -xc
        left = x + xc if to_right else x + xc - w
        top = y + yc
        for yy in range(h):
            ty = top + yy
            if not 0 <= ty < dh:
                continue
            for xx in range(w):
                v = px[yy * w + xx]
                if not v:
                    continue
                tx = left + xx if to_right else left + w - 1 - xx
                if 0 <= tx < dw:
                    dst[ty * dw + tx] = c.palette[v]


class Game:
    """Opens the extracted Amiga disks (References/Amiga/extracted)."""
    DISKS = ['disk1/Rooms/disk01.lec', 'disk2/disk02.lec', 'disk3/DISK03.LEC', 'disk4/DISK04.LEC']

    def __init__(self, root):
        self.rooms = {}
        for n, rel in enumerate(self.DISKS, 1):
            d = bytes(b ^ 0x69 for b in open(os.path.join(root, rel), 'rb').read())
            for o, size, tag in blocks(d, 0, len(d)):
                if tag != 'LE':
                    continue
                for o2, size2, tag2 in blocks(d, o + 6, o + size):
                    if tag2 == 'LF':
                        num = struct.unpack_from('<H', d, o2 + 6)[0]
                        self.rooms[num] = (n, d, o2 + 8)
        self.index = open(os.path.join(root, 'disk1/Rooms/000.LFL'), 'rb').read()

    def room_names(self):
        o, size, tag = next(blocks(self.index, 0, len(self.index)))
        assert tag == 'RN'
        names, p = {}, o + 6
        while self.index[p] != 0:
            num = self.index[p]
            raw = bytes(c ^ 0xff for c in self.index[p+1:p+10]).split(b'\0')[0]
            names[num] = raw.decode('latin-1')
            p += 10
        return names

    def object_states(self):
        """Initial object states from the index '0O' block: id -> state (owner is the low nibble)."""
        for o, size, tag in blocks(self.index, 0, len(self.index)):
            if tag == '0O':
                n = struct.unpack_from('<H', self.index, o + 6)[0]
                return {i: self.index[o + 8 + i * 4 + 3] >> 4 for i in range(n)}
        return {}

    def _index_list(self, tag):
        for o, size, t in blocks(self.index, 0, len(self.index)):
            if t == tag:
                n = struct.unpack_from('<H', self.index, o + 6)[0]
                return [(self.index[o + 8 + i * 5], struct.unpack_from('<I', self.index, o + 9 + i * 5)[0])
                        for i in range(n)]
        return []

    def script(self, num):
        """Global script `num` code bytes ('0S': room, offset from the room's RO block; SC block)."""
        room, off = self._index_list('0S')[num]
        if not room or room not in self.rooms:
            raise KeyError(f'script {num} not present')
        disk, d, ro = self.rooms[room]
        p = ro + off
        if d[p + 4:p + 6] != b'SC':
            raise ValueError(f'script {num}: no SC block at room {room}+{off}')
        size = struct.unpack_from('<I', d, p)[0]
        return d[p + 6:p + size]

    def costume(self, num):
        """Costume `num`; index '0C' gives (room, offset relative to the room's RO block)."""
        room, off = self._index_list('0C')[num]
        if not room or room not in self.rooms:
            raise KeyError(f'costume {num} not present')
        disk, d, ro = self.rooms[room]
        if d[ro + off + 4:ro + off + 6] != b'CO':
            raise ValueError(f'costume {num}: no CO block at room {room}+{off}')
        return Costume(num, d, ro + off)

    def room(self, num):
        disk, d, ro = self.rooms[num]
        return Room(num, d, ro)
