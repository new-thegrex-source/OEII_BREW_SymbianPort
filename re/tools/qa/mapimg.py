#!/usr/bin/env python3
"""mapimg.py MAP [OUT.png] [--scale K] : top-down picture of a map, 8 px per tile (default
build/qa/maps/mapNN.png). Walls white, doors red; entities as dots: monsters red, NPCs green, pickups yellow,
breakables/containers orange, decoration grey, others by type; tile events = short blue bar; player start
cyan square. Grid line every tile, brighter every 4 tiles (tile x = column, y = row, as in the status line)."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from bsp import Map, LINE_DOOR

COLOURS = {2: (255, 0, 0), 3: (0, 255, 0), 6: (255, 255, 0), 7: (150, 150, 150), 9: (180, 0, 180),
           10: (255, 140, 0), 11: (255, 140, 0), 5: (255, 0, 255), 8: (120, 60, 0), 12: (0, 160, 160),
           13: (0, 160, 160)}
SCONCE = 0x96

ap = argparse.ArgumentParser()
ap.add_argument('map', type=int); ap.add_argument('out', nargs='?')
ap.add_argument('--scale', type=int, default=1)
a = ap.parse_args()
mp = Map(a.map)
S = 8
W = 32 * S + 1
img = bytearray(b'\x10\x10\x18' * (W * W))


def put(x, y, c):
    if 0 <= x < W and 0 <= y < W:
        img[(y * W + x) * 3:(y * W + x) * 3 + 3] = bytes(c)


for t in range(33):
    for k in range(W):
        c = (60, 60, 70) if t % 4 == 0 else (32, 32, 40)
        put(t * S, k, c); put(k, t * S, c)
for (t, ev) in mp.events:
    if 0 <= t < 1024:
        for dx in range(2, 7):
            put((t % 32) * S + dx, (t // 32) * S + 7, (60, 120, 255))
for (x1, y1, x2, y2, t1, t2, fl) in mp.lines:
    c = (255, 40, 40) if fl & LINE_DOOR else (230, 230, 230)
    steps = max(abs(x2 - x1), abs(y2 - y1)) or 1
    for s in range(steps + 1):
        put(round((x1 + (x2 - x1) * s / steps) * S / 64), round((y1 + (y2 - y1) * s / steps) * S / 64), c)
defs_tiles = {e[2]: e[3] for e in mp.entities()}
for (x, y, z, info) in mp.sprites:
    tile = info & 0xff
    if tile not in defs_tiles or info & 0x40000 or tile == SCONCE:
        continue
    c = COLOURS.get(defs_tiles[tile]['type'], (255, 255, 255))
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            put(x * S // 64 + dx, y * S // 64 + dy, c)
sx, sy = mp.start
for dy in range(2, 7):
    for dx in range(2, 7):
        put(sx * S + dx, sy * S + dy, (0, 255, 255))
out = a.out or common.out_path(f'maps/map{a.map:02d}.png')
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
if a.scale > 1:
    k = a.scale
    big = bytearray()
    for y in range(W * k):
        row = img[(y // k) * W * 3:(y // k + 1) * W * 3]
        big += b''.join(row[x * 3:x * 3 + 3] * k for x in range(W))
    common.write_png(out, W * k, W * k, big)
else:
    common.write_png(out, W, W, img)
print(out)
