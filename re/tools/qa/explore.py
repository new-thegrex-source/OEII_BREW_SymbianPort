#!/usr/bin/env python3
"""Explorer bot: load a save and visit every NPC / pickup / container / breakable of the current map (nearest
reachable first, BFS over the .bsp walls). Walks onto pickups, faces and uses the others (select x3), solves
lock picking, skips dialogs, fights whatever blocks the way. Screenshot after each target.

  explore.py OUT MAP [--save DIR] [--asan] [--god] [--seed N]

OUT is under build/qa/ when relative; --save defaults to the Caverns save (build/qa/saves/l1, see mksave.py);
for maps 2..14 make a save with `mksave.py MAP` and pass --save build/qa/saves/mMAP.
Writes OUT/shots.txt (screenshot -> target and HUD messages) and OUT/sheet.png."""
import argparse, glob, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from bsp import Map
from drv import Game, MapGrid, goto, solve_lock

TARGET_TYPES = (3, 6, 10, 11)      # entity def types: NPC, pickup, container, breakable
TARGET_TILES = (0x8e, 0x8f)        # chests

ap = argparse.ArgumentParser()
ap.add_argument('out'); ap.add_argument('map', type=int)
ap.add_argument('--save', default=common.DEFAULT_SAVE)
ap.add_argument('--asan', action='store_true'); ap.add_argument('--god', action='store_true')
ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args()

g = Game(a.out, save=a.save, asan=a.asan, seed=a.seed)
g.load_continue(); g.settle()
if a.god:
    g.cmd('god')
if g.s['map'] != a.map:
    raise SystemExit(f'save is on map {g.s["map"]}, not {a.map}')
grid = MapGrid(a.map)
g.tick('7'); g.wait(30)
pts = [(x, y, t, d['type']) for (x, y, t, d, info) in Map(a.map).entities()
       if d['type'] in TARGET_TYPES or t in TARGET_TILES]
seen = set()
shotlog = open(os.path.join(g.out, 'shots.txt'), 'w')
last_log = 0
while True:
    pos = (g.s['x'], g.s['y'])
    best = None
    for (x, y, t, et) in pts:
        if (x, y) in seen:
            continue
        pth = grid.path(pos, (x, y))
        if pth is not None and (best is None or len(pth) < best[0]):
            best = (len(pth), x, y, t, et)
    if best is None:
        break
    _, x, y, t, et = best
    seen.add((x, y))
    walk_on = et == 6
    ok = goto(g, grid, x, y, maxsteps=120, stop_adjacent=not walk_on)
    print(f'target ({x},{y}) tile {t:#x} type {et} ok {ok} at ({g.s["x"]},{g.s["y"]}) hp {g.s["hp"]} xp {g.s["xp"]} '
          f'gold {g.s["gold"]} face {g.s["face"]!r} tick {g.s["tick"]}', flush=True)
    if not walk_on and ok:
        for _ in range(3):
            g.tick('select'); g.wait(30)
            if g.s['st'] == 7:
                path = g.shot(); shotlog.write(f'{path} dialog at ({x},{y})\n')
            g.skip_dialogs()
            if g.s['st'] == 19:
                print('lock solved', solve_lock(g)); g.wait(40); g.skip_dialogs()
    path = g.shot()
    shotlog.write(f'{path} target ({x},{y}) {t:#x} msgs {g.log[last_log:]}\n'); shotlog.flush()
    last_log = len(g.log)
    if g.s['hp'] <= 0 or g.s['st'] not in (3, 7, 17, 4, 18):
        print('stopped in state', g.s); break
    if g.s['map'] != a.map:
        print('left the level to map', g.s['map']); break
print('targets visited', len(seen), 'of', len(pts))
print('messages', g.log)
bad = common.sanitizer_errors(g.quit())
shots = sorted(glob.glob(os.path.join(g.out, 's*.ppm')))
if shots:
    print('sheet', common.contact_sheet(os.path.join(g.out, 'sheet.png'), shots[-40:], cols=8))
print('sanitizer', bad[:5])
sys.exit(1 if bad else 0)
