#!/usr/bin/env python3
"""Make save dirs for the bot and the fuzzers (Config + SD_n files; links to gamedata/ bar+mod).

  mksave.py new [OUTDIR]          new game, through the intro to the start of Caverns, save
                                  (default OUTDIR build/qa/saves/l1 = the default save of drv.py/fuzz.py)
  mksave.py MAP [OUTDIR] [--no-equip] [--from SAVE]
                                  from the Caverns save, warp to MAP (1..14) with the debug menu (3666 ->
                                  Change Map), give "Equip for map" items unless --no-equip, save
                                  (default OUTDIR build/qa/saves/mMAP)

Relative OUTDIRs are under build/qa/. Work dirs are build/qa/mksave_*."""
import argparse, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from drv import Game

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('map', help="'new' or a map number 1..14")
ap.add_argument('outdir', nargs='?')
ap.add_argument('--no-equip', action='store_true')
ap.add_argument('--from', dest='save', default=common.DEFAULT_SAVE)
ap.add_argument('--asan', action='store_true')
a = ap.parse_args()


def save_game(g):
    g.tick('soft1'); g.wait(10)
    g.menu_pick(3)            # in-game menu: Save Game
    g.wait(50)
    print('saved:', g.log[-2:], 'st', g.s['st'], 'map', g.s['map'], 'at', (g.s['x'], g.s['y']))


if a.map == 'new':
    out = common.out_path(a.outdir or 'saves/l1')
    g = Game('mksave_new', save=None, asan=a.asan)
    if not g.new_game():
        raise SystemExit(f'did not reach Caverns: {g.s}')
    print('in Caverns', g.s)
    save_game(g)
else:
    m = int(a.map)
    out = common.out_path(a.outdir or f'saves/m{m}')
    g = Game(f'mksave_m{m}', save=a.save, asan=a.asan)
    g.load_continue(); g.settle()
    g.menu_cheat('3666')
    g.menu_pick(3)            # debug menu: Change Map
    for _ in range(m + 1):    # map list: map m is m+1 downs from the top
        g.tick('down'); g.wait(3)
    g.tick('select'); g.wait(10)
    for i in range(200):
        if g.s['st'] == 3:
            break
        g.wait(10)
        if g.s['st'] in (0xb, 7, 17):
            g.tick('select')
    g.skip_dialogs(2000)
    g.settle()
    print('arrived', g.s)
    if g.s['map'] != m:
        raise SystemExit(f'warp to map {m} failed: {g.s}')
    g.shot('arrive')
    if not a.no_equip:
        g.menu_cheat('3666')
        g.menu_pick(2)        # debug menu: Cheats
        g.menu_pick(5)        # Equip for map
        g.menu_pick(0)        # back
        g.wait(10)
        g.settle()
        print('equipped', g.s)
    save_game(g)
err = g.quit()
bad = common.sanitizer_errors(err)
if bad:
    raise SystemExit('sanitizer: ' + bad[0])
data = os.path.join(g.out, 'data')
if os.path.exists(out):
    shutil.rmtree(out)
os.makedirs(out)
for f in os.listdir(data):
    if not f.startswith('orcsandelves2.'):
        shutil.copy2(os.path.join(data, f), out)
print('save dir', out, sorted(os.listdir(out)))
