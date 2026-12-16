#!/usr/bin/env python3
"""Regression: from the Caverns save (god mode), walk to the level exit and leave through the normal ending:
exit dialog -> autosave -> "Caverns Statistics" -> travel map -> Dwarkar (map 2) in the playing state.

  tests/caverns_exit.py [--asan] [--out NAME] [--seed N]

Screenshots at every state change go to build/qa/NAME (sheet.png). Exit status 0 = pass."""
import argparse, glob, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common
from drv import Game, MapGrid, route

ap = argparse.ArgumentParser()
ap.add_argument('--asan', action='store_true')
ap.add_argument('--out', default='test_caverns_exit')
ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args()

g = Game(a.out, asan=a.asan, seed=a.seed)
g.load_continue(); g.settle(); g.cmd('god')
grid = MapGrid(1)
g.tick('7'); g.wait(30)    # key 7 = next weapon (as in the original bot runs)
ok = route(g, grid, [(5, 21), (8, 20), (9, 19), (12, 18), (14, 16), (17, 17), (19, 16), (21, 18), (24, 21), (27, 23),
                     (29, 19)])
g.face(256); g.tick('up'); g.wait(20); g.tick('select')
last, arrived, states = None, False, []
for i in range(1500):
    g.tick('select' if g.s['st'] in (7, 2, 0xb) and i % 25 == 24 else '')
    sig = (g.s['st'], g.s['map'], g.s['menu'])
    if sig != last or i % 50 == 0:
        g.shot('z%04d' % i)
        if sig != last:
            states.append(sig)
            print(i, sig, (g.s['x'], g.s['y']), repr(g.s['msg']), flush=True)
        last = sig
    if g.s['map'] == 2 and g.s['st'] == 3 and i > 200:
        g.wait(20); g.shot('zend'); arrived = True
        break
print('messages:', g.log[-10:])
bad = common.sanitizer_errors(g.quit())
common.contact_sheet(os.path.join(g.out, 'sheet.png'), sorted(glob.glob(os.path.join(g.out, 'z*.ppm')))[-25:], cols=5)
stats = any(s[0] == 2 and s[1] == 1 for s in states)  # menu state on map 1 = Caverns Statistics
print(f'route {ok}, statistics screen {stats}, arrived in Dwarkar {arrived}, sanitizer {bad[:3]}')
print('sheet', os.path.join(g.out, 'sheet.png'))
sys.exit(0 if ok and stats and arrived and not bad else 1)
