"""Independent ADFS new-map reader (E/F) used to verify images written by adfs.py.
Follows the format as FileCore uses it: disc record in zone 0, fragments found by id."""
import struct

def bits(zone):
    return [(zone[i >> 3] >> (i & 7)) & 1 for i in range(len(zone) * 8)]

class Reader:
    def __init__(self, data):
        self.d = data
        # the map is wherever the root says; find the disc record by trying both formats
        for map_addr in (0, 0xC6800):
            dr = data[map_addr + 4:map_addr + 64]
            if dr[0] == 10 and dr[4] == 15:
                break
        (self.log2sec, self.spt, self.heads, self.density, self.idlen, self.log2bpmb, _, _, _,
         self.nzones, self.zone_spare, self.root) = struct.unpack_from('<BBBBBBBBBBHI', dr, 0)
        self.secsize = 1 << self.log2sec
        self.bpmb = 1 << self.log2bpmb
        self.map_addr = map_addr
        self.zone_bits = self.secsize * 8 - self.zone_spare
        self.zones = [bits(data[map_addr + z * self.secsize:map_addr + (z + 1) * self.secsize])
                      for z in range(self.nzones)]

    def fragments(self, frag_id):
        """(address, length) of every fragment with frag_id, in FileCore search order."""
        ids_per_zone = self.zone_bits // (self.idlen + 1)
        start_zone = self.nzones // 2 if frag_id == 2 else frag_id // ids_per_zone
        out = []
        for k in range(self.nzones):
            z = (start_zone + k) % self.nzones
            zb = self.zones[z]
            b = 32 + (480 if z == 0 else 0)
            end = 32 + self.zone_bits
            while b < end:
                fid = sum(zb[b + i] << i for i in range(self.idlen))
                e = b + self.idlen
                while e < end and not zb[e]:
                    e += 1
                length = e + 1 - b
                if fid == frag_id:
                    addr = (z * self.zone_bits - 480 + (b - 32)) * self.bpmb
                    out.append((addr, length * self.bpmb))
                b = e + 1
        return out

    def object(self, indaddr, length):
        frags = self.fragments(indaddr >> 8)
        off = ((indaddr & 0xFF) - 1) * self.secsize if indaddr & 0xFF else 0
        data = b''.join(self.d[a:a + n] for a, n in frags)
        return data[off:off + length]

    def listdir(self, indaddr):
        raw = self.object(indaddr, 2048)
        assert raw[1:5] == b'Nick', f'not a Nick directory at {indaddr:#x}'
        p, out = 5, []
        while raw[p]:
            name = raw[p:p + 10].split(b'\r')[0].split(b'\0')[0].decode('latin-1')
            load, exe, length = struct.unpack_from('<III', raw, p + 10)
            ind = raw[p + 22] | raw[p + 23] << 8 | raw[p + 24] << 16
            out.append((name, load, exe, length, ind, raw[p + 25]))
            p += 26
        return out

    def walk(self, indaddr=None, path=()):
        for name, load, exe, length, ind, attr in self.listdir(indaddr or self.root):
            if attr & 8:
                yield from self.walk(ind, path + (name,))
            else:
                yield path + (name,), (load >> 8) & 0xFFF, self.object(ind, length)
