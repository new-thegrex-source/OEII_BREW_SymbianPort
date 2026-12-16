"""Readers for the unpacked level data: maps (NNNN_m_*.bsp, map 1..14 = resource 2000..2013), entity defs
(1000_entities.bin) and their names (1002_strings.bin group 1). Tile coordinates are world/64 (32x32 grid)."""
import glob, os, struct
from common import assets_dir

LINE_DOOR = 8          # line flag: door (passable when open)
SPRITE_WALLTEX = 0x40000  # sprite info flag: wall-textured decal, not an entity


def strings_group(g):
    S = open(os.path.join(assets_dir(), '1002_strings.bin'), 'rb').read()
    cnt = struct.unpack_from('<i', S, 0)[0]
    offs = struct.unpack_from(f'<{cnt}i', S, 4)
    return S[offs[g] + 4:offs[g + 1] + 4].split(b'\0')


def entity_defs():
    """List of defs: dict(tile, sub, type, subtype, parm, name). Several defs may share a tile."""
    names = strings_group(1)
    E = open(os.path.join(assets_dir(), '1000_entities.bin'), 'rb').read()
    n = struct.unpack_from('<h', E, 0)[0]
    out = []
    for i in range(n):
        tile, sub, et, est, parm, nm, ln, ds = struct.unpack_from('<hbbbhhhh', E, 2 + 13 * i)
        name = names[nm].decode('latin1').replace('-', '') if 0 <= nm < len(names) else '?'
        out.append(dict(tile=tile & 0xffff, sub=sub, type=et, subtype=est, parm=parm, name=name))
    return out


def defs_by_tile():
    """tile -> first def with that tile (what the map tools label sprites with)."""
    res = {}
    for d in entity_defs():
        res.setdefault(d['tile'], d)
    return res


class Map:
    def __init__(self, m):
        files = glob.glob(os.path.join(assets_dir(), f'{1999 + m}_*.bsp'))
        if not files:
            raise SystemExit(f'no map {m} (1..14)')
        self.m = m
        self.name = os.path.basename(files[0])
        d = self.raw = open(files[0], 'rb').read()
        pt = struct.unpack_from('<H', d, 0x11)[0]
        self.start = (pt % 32, pt // 32)
        self.start_dir = d[0x13]
        p = 25

        def u8():
            nonlocal p; p += 1; return d[p - 1]

        def s16():
            nonlocal p; p += 2; return struct.unpack_from('<h', d, p - 2)[0]

        def u32():
            nonlocal p; p += 4; return struct.unpack_from('<I', d, p - 4)[0]
        nn = s16(); p += nn * 10
        nl = s16()
        self.lines = []          # (x1, y1, x2, y2, tex1, tex2, flags) in world units
        for i in range(nl):
            x1, y1, x2, y2 = u8() * 8, u8() * 8, u8() * 8, u8() * 8
            t1, t2 = u8(), u8()
            self.lines.append((x1, y1, x2, y2, t1, t2, u32()))
        ns = s16(); npl = s16()
        self.sprites = []        # (x, y, z, info) in world units; tile = info & 0xff
        for i in range(ns + npl):
            if i < ns:
                x, y = u8() * 8, u8() * 8; z = 0x20; info = u8()
            else:
                x, y = u8() * 8, u8() * 8; z = u8() - 0x20; info = u8(); info |= u8() << 8
            info |= (s16() & 0xffff) << 16
            self.sprites.append((x, y, z, info))
        nev = s16()
        evt = [s16() for _ in range(nev)]
        self.events = [(t, u32()) for t in evt]   # (tile index y*32+x, event word)

    def entities(self):
        """Sprites that have an entity def: list of (tx, ty, tile, def, info)."""
        defs = defs_by_tile()
        res = []
        for (x, y, z, info) in self.sprites:
            t = info & 0xff
            if info & SPRITE_WALLTEX or t not in defs:
                continue
            res.append((x // 64, y // 64, t, defs[t], info))
        return res
