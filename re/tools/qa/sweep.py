#!/usr/bin/env python3
"""Map sweep: for each map, start a new game from boot (no save needed), warp there with the debug menu, skip
the arrival dialogs, walk / turn / open the automap, and take screenshots. Runs maps in parallel.

  sweep.py [OUT] [--maps 1-14] [--asan] [--seed N] [-j J]

OUT defaults to build/qa/sweep; per map OUT/mNN/ gets tickNNNNN.ppm, sheet.png and log.txt. Prints one line per
map; exit status 1 if any map had a sanitizer report or a non-zero exit. Look at the sheets with an image viewer
(or the Read tool) to check walls, floors, ceilings/skies, sprites and the HUD."""
import argparse, os, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

SHOTS = [1750, 1850, 1950, 2050, 2120, 2170, 2210, 2260, 2320, 2380, 2430, 2500, 2560]
TICKS = 2600


def sweep_keys(m):
    return common.expand_keys(
        f'@intro 1140:select*10/30 1500:soft1 1520:3 1525:6 1530:6 1535:6 1560:down*3/5 1600:select '
        f'1620:down*{m + 1}/5 1720:select 1800:soft2*10/30 2100:up*6/12 2180:left*2/8 2200:up*6/12 '
        f'2280:right*3/8 2300:up*8/12 2400:soft2*3/20 2460:up*6/12')


def run(m, a):
    out = os.path.join(a.out, f'm{m:02d}')
    code, err = common.run_script(out, TICKS, sweep_keys(m), SHOTS, asan=a.asan, seed=a.seed)
    bad = common.sanitizer_errors(err)
    print(f'map {m:2d}: exit {code} errors {len(bad)} {bad[:1]} sheet {out}/sheet.png', flush=True)
    return code == 0 and not bad


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('out', nargs='?', default='sweep')
    ap.add_argument('--maps', default='1-14')
    ap.add_argument('--asan', action='store_true')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('-j', type=int, default=os.cpu_count() or 4)
    a = ap.parse_args()
    a.out = common.out_path(a.out)
    with ThreadPoolExecutor(a.j) as ex:
        res = list(ex.map(lambda m: run(m, a), common.parse_maps(a.maps)))
    print(f'{sum(res)}/{len(res)} maps clean; output {a.out}')
    sys.exit(0 if all(res) else 1)
