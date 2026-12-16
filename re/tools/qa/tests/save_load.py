#!/usr/bin/env python3
"""Regression: play into Caverns (god mode; kills the first skeleton, pushes past the boulder), save from the
in-game menu, quit, start again from that save and check position, XP, gold and level are restored; then walk
back to the start and look at the corpse / moved boulder (screenshots).

  tests/save_load.py [--asan] [--out NAME] [--seed N]       exit status 0 = pass"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common
from drv import Game, MapGrid, route

ap = argparse.ArgumentParser()
ap.add_argument('--asan', action='store_true')
ap.add_argument('--out', default='test_save_load')
ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args()
KEEP = ('map', 'x', 'y', 'xp', 'gold', 'lvl')

g = Game(a.out + '/a', asan=a.asan, seed=a.seed)
g.load_continue(); g.settle(); g.cmd('god')
grid = MapGrid(1)
g.tick('7'); g.wait(30)
ok = route(g, grid, [(5, 21), (8, 20), (9, 19)])
before = {k: g.s[k] for k in KEEP}
g.shot('pre')
g.tick('soft1'); g.wait(10)
g.menu_pick(3)               # Save Game
g.wait(50)
saved = 'Game Saved' in g.log[-2:]
g.shot('saved')
bad = common.sanitizer_errors(g.quit())
save = os.path.join(g.out, 'save')
common.make_data_dir(save, os.path.join(g.out, 'data'))

g = Game(a.out + '/b', save=save, asan=a.asan, seed=a.seed)
g.load_continue(); g.settle()
after = {k: g.s[k] for k in KEEP}
g.shot('post')
g.cmd('god')
route(g, MapGrid(1), [(8, 20), (5, 21), (5, 23)])
g.face(256); g.shot('look')
bad += common.sanitizer_errors(g.quit())
print('before save', before)
print('after load ', after)
print(f'route {ok}, saved {saved}, sanitizer {bad[:3]}')
sys.exit(0 if ok and saved and before == after and not bad else 1)
