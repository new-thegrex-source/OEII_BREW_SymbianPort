#!/usr/bin/env python3
"""defs.py [PATTERN] [--maps] : list entity defs whose name contains PATTERN (or whose type number equals it);
with --maps also list which maps place them and where (tile x,y), e.g. `defs.py Lever --maps`."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bsp import Map, entity_defs

args = [a for a in sys.argv[1:] if a != '--maps']
pat = args[0] if args else ''
hits = [d for d in entity_defs() if pat.lower() in d['name'].lower() or pat == str(d['type'])]
for d in hits:
    print('tile {tile:#x} sub {sub} type {type} subtype {subtype} parm {parm} {name}'.format(**d))
if '--maps' in sys.argv:
    tiles = {d['tile'] for d in hits}
    for m in range(1, 15):
        where = [(x, y, hex(t)) for (x, y, t, d, info) in Map(m).entities() if t in tiles]
        if where:
            print('map', m, len(where), where[:12])
