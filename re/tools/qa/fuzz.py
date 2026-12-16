#!/usr/bin/env python3
"""Random-key fuzzer (OE2_KEYS scripts, ASan/UBSan build by default), runs in parallel.

  fuzz.py OUT [--runs N] [--maps 1-14] [--ticks T] [--seed S] [--god] [--menu] [-j J] [--rel] [--save DIR]

Map mode (default): run i loads the save (Caverns, build/qa/saves/l1), opens the debug menu (3666), optionally
turns on god mode, warps to map maps[i % len(maps)] with Change Map, then presses random movement / turn /
strafe / attack / use / weapon / automap keys until tick T. Menu mode (--menu): random menu keys from boot
(title, main menu, options, help, load, More Games, ...).
Each run uses key seed S+i and OE2_SEED=S+i, so a run is reproducible from its seed. Per run OUT/<run>/ gets
keys.txt, log.txt (stderr with OE2_KEYLOG key trace), tickNNNNN.ppm and sheet.png. Prints one line per run and
a summary; exit status 1 if any run had a sanitizer report or a non-zero exit.
Triage: where.py OUT/<run> (keys before the first error), replay.py to re-run a key script."""
import argparse, os, random, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

# From the Caverns save: sounds yes, Continue, travel map, in-game menu, cheat 3666 = debug menu.
BOOT_TO_DEBUG = ['200:select', '300:select', '360:select', '420:soft1', '440:3', '445:6', '450:6', '455:6']
# Debug menu -> Cheats (2 down) -> God mode (item 7) -> back to the debug root.
GOD = ['480:down', '485:down', '490:select', '510:down', '515:down', '520:down', '525:down', '530:down',
       '535:down', '540:down', '545:select', '560:up', '565:up', '570:up', '575:up', '580:up', '585:up', '590:select']
PLAY_POOL = ['up'] * 25 + ['left'] * 12 + ['right'] * 12 + ['down'] * 5 + ['select'] * 18 + ['1'] * 5 + ['3'] * 5 + \
            ['7'] * 3 + ['star'] * 2 + ['9'] * 6 + ['5'] * 5 + ['soft2'] * 2
MENU_POOL = ['up'] * 10 + ['down'] * 10 + ['left'] * 4 + ['right'] * 4 + ['select'] * 12 + ['soft1'] * 4 + \
            ['soft2'] * 5 + ['clr'] * 2 + ['1', '3', '5', '7', '9', '2', '4', '8'] + ['pound'] * 2 + ['star']


def map_script(m, seed, ticks, god):
    rnd = random.Random(seed)
    keys = list(BOOT_TO_DEBUG)
    base = 470
    if god:
        keys += GOD
        base = 640
    keys += [f'{base + 10 + 5 * i}:down' for i in range(3)] + [f'{base + 40}:select']     # Change Map
    keys += [f'{base + 60 + 5 * i}:down' for i in range(m + 1)] + [f'{base + 140}:select']  # map m
    keys += [f'{base + 240}:select', f'{base + 340}:select', f'{base + 440}:select']       # arrival dialogs
    t = base + 540
    while t < ticks - 5:
        keys.append(f'{t}:{rnd.choice(PLAY_POOL)}')
        t += rnd.randint(3, 14)
    step = max(1, (ticks - base - 540) // 14)
    return keys, list(range(base + 540, ticks, step))


def menu_script(seed, ticks):
    rnd = random.Random(seed)
    keys, t = [], 150
    while t < ticks - 5:
        keys.append(f'{t}:{rnd.choice(MENU_POOL)}')
        t += rnd.randint(3, 25)
    return keys, list(range(150, ticks, max(1, ticks // 14)))


def run(job, a):
    name, keys, shots, seed = job
    out = os.path.join(a.out, name)
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'keys.txt'), 'w').write(' '.join(keys))
    code, err = common.run_script(out, a.ticks, keys, shots, asan=not a.rel, save=a.save, seed=seed, keylog=True,
                                  timeout=a.timeout)
    bad = common.sanitizer_errors(err)
    print(f'{name}: exit {code} errors {len(bad)} {bad[:1]}', flush=True)
    return code == 0 and not bad


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('out')
ap.add_argument('--runs', type=int, default=None, help='number of runs (default: one per map, or 8 with --menu)')
ap.add_argument('--maps', default='1-14')
ap.add_argument('--ticks', type=int, default=5000)
ap.add_argument('--seed', type=int, default=1)
ap.add_argument('--god', action='store_true')
ap.add_argument('--menu', action='store_true')
ap.add_argument('-j', type=int, default=os.cpu_count() or 4)
ap.add_argument('--rel', action='store_true', help='use build/ instead of build-asan/')
ap.add_argument('--save', default=common.DEFAULT_SAVE)
ap.add_argument('--timeout', type=int, default=3000)
a = ap.parse_args()
a.out = common.out_path(a.out)
maps = common.parse_maps(a.maps)
runs = a.runs or (8 if a.menu else len(maps))
jobs = []
for i in range(runs):
    seed = a.seed + i
    if a.menu:
        keys, shots = menu_script(seed, a.ticks)
        jobs.append((f'menu_s{seed}', keys, shots, seed))
    else:
        m = maps[i % len(maps)]
        keys, shots = map_script(m, seed, a.ticks, a.god)
        jobs.append((f'm{m}{"g" if a.god else ""}_s{seed}', keys, shots, seed))
with ThreadPoolExecutor(a.j) as ex:
    res = list(ex.map(lambda j: run(j, a), jobs))
print(f'{sum(res)}/{len(res)} runs clean, {len(res) * a.ticks} ticks; output {a.out}')
sys.exit(0 if all(res) else 1)
