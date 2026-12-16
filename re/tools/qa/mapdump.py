#!/usr/bin/env python3
"""Text dump of a map (.bsp) on the 32x32 tile grid, for planning bot routes and tp targets.

  mapdump.py MAP [X0 Y0 X1 Y1]   ASCII plan: | - walls, D doors, letters = entities (legend below),
                                 % player start, . tiles with tile events. Columns x, rows y (north up).
  mapdump.py MAP -l              list every entity (tile, def name, type, info) and every tile event

Coordinates are the ones in the OE2_PIPE status line (x, y) and the "tp X Y" command."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bsp import Map, LINE_DOOR, defs_by_tile

args = [a for a in sys.argv[1:] if a != '-l']
if not args:
    raise SystemExit(__doc__)
mp = Map(int(args[0]))
defs = defs_by_tile()
ents = mp.entities()

if '-l' in sys.argv:
    for (tx, ty, tile, d, info) in sorted(ents, key=lambda e: (e[1], e[0])):
        print(f'({tx},{ty}) tile {tile:#x} {d["name"]} type {d["type"]} info {info:#x}')
    for (t, ev) in mp.events:
        print('event tile', (t % 32, t // 32), hex(ev))
    sys.exit()

grid = [[' '] * 65 for _ in range(65)]
for (x1, y1, x2, y2, t1, t2, fl) in mp.lines:
    door = fl & LINE_DOOR
    if x1 == x2:
        gx = round(x1 / 64) * 2
        for y in range(min(y1, y2), max(y1, y2)):
            gy = (y // 64) * 2 + 1
            if 0 <= gx < 65 and gy < 65:
                grid[gy][gx] = 'D' if door else '|'
    elif y1 == y2:
        gy = round(y1 / 64) * 2
        for x in range(min(x1, x2), max(x1, x2)):
            gx = (x // 64) * 2 + 1
            if gy < 65 and gx < 65:
                grid[gy][gx] = 'D' if door else '-'
legend = {}
codes = 'abcdefghijklmnopqrstuvwxyzABCEFGHIJKLMNOPQRSTUVWXYZ0123456789@$&*+=?!'
for (tx, ty, tile, d, info) in ents:
    if d['type'] in (0, 7) and not d['name']:   # unnamed decoration
        continue
    key = (tile, d['name'])
    if key not in legend:
        legend[key] = codes[len(legend) % len(codes)]
    grid[ty * 2 + 1][tx * 2 + 1] = legend[key]
sx, sy = mp.start
grid[sy * 2 + 1][sx * 2 + 1] = '%'
for (t, ev) in mp.events:
    if 0 <= t < 1024 and grid[(t // 32) * 2 + 1][(t % 32) * 2 + 1] == ' ':
        grid[(t // 32) * 2 + 1][(t % 32) * 2 + 1] = '.'
x0, y0, x1, y1 = (int(v) for v in args[1:5]) if len(args) >= 5 else (0, 0, 31, 31)
print(mp.name)
print('    ' + ''.join(f'{x % 10} ' for x in range(x0, x1 + 1)))
for gy in range(y0 * 2, y1 * 2 + 2):
    print((f'{gy // 2:2d}  ' if gy % 2 else '    ') + ''.join(grid[gy][x0 * 2:x1 * 2 + 2]))
print('player start', mp.start, 'dir byte', mp.start_dir)
for (tile, nm), c in sorted(legend.items(), key=lambda kv: kv[1]):
    print(f'{c}: tile {tile:#x} type {defs[tile]["type"]} {nm}')
