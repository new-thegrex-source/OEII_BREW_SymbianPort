#!/usr/bin/env python3
"""Golden traces: pin the game rules with state, not pictures.

  golden.py record [NAME ...]     run the scenarios and write re/tools/qa/golden/NAME.trace.gz
  golden.py check  [NAME ...]     run them again and compare tick by tick (exit 0 = identical)

Each scenario boots the engine from nothing (no save; OE2_SEED fixed, keys from a seeded generator, virtual
clock), so a run is fully reproducible. Every tick is recorded: canvas state, map, position, angle, HP, XP,
level, gold, menu, selection, familiar, lock-pick state, a CRC of the faced entity's name and of the HUD
message (so no game text is stored), and the engine's world hash (random pool, all sprites, all entities;
world_hash in src/main.c). The traces were recorded at classic-1.0. If a change is meant to alter game rules,
re-record and say so in the commit; otherwise `check` must stay identical (presentation work such as
resolution, scaling or audio never touches these fields)."""
import argparse, gzip, os, random, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from drv import Game, MapGrid, route

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDEN = os.path.join(HERE, 'golden')
PLAY_KEYS = ['up'] * 6 + ['down', 'left', 'left', 'right', 'right', '1', '3'] + ['select'] * 4 + ['7', '9', 'pound']
MENU_KEYS = ['up', 'down', 'down', 'select', 'select', 'soft1', 'soft2', 'left', 'right']  # no clr: it quits


class Recorder(Game):
    def __init__(self, name, seed):
        self.lines = []
        super().__init__('golden_' + name, save=None, seed=seed)

    def _read(self):
        s = super()._read()
        crc = lambda t: '%08x' % zlib.crc32(t.encode('latin-1', 'replace'))
        self.lines.append(' '.join(str(s[k]) for k in ('tick', 'st', 'map', 'x', 'y', 'ang', 'hp', 'maxhp', 'xp',
                                                        'lvl', 'gold', 'menu', 'sel', 'nitems', 'fam', 'lslot',
                                                        'lhits')) + f" {crc(s['face'])} {crc(s['msg'])} {s['w']}")
        return s


def random_keys(g, rng, keys, ticks, rate=0.3):
    for _ in range(ticks):
        g.tick(rng.choice(keys) if rng.random() < rate else '')


def sc_caverns(g, rng):
    """New game; god mode; walk Caverns to its exit; statistics and travel map; play in Dwarkar."""
    assert g.new_game(), 'did not reach Caverns'
    g.cmd('god')
    g.tick('7'); g.wait(30)   # next weapon, then let the first skeleton step out of the corridor
    assert route(g, MapGrid(1), [(5, 21), (8, 20), (9, 19), (12, 18), (14, 16), (17, 17), (19, 16), (21, 18), (24, 21),
                          (27, 23), (29, 19)]), 'route to the Caverns exit failed'
    g.face(256); g.tick('up'); g.wait(20); g.tick('select')
    for i in range(1500):
        g.tick('select' if g.s['st'] in (7, 2, 0xb) and i % 25 == 24 else '')
        if g.s['map'] == 2 and g.s['st'] == 3 and i > 200:
            break
    assert g.s['map'] == 2, 'did not reach Dwarkar'
    random_keys(g, rng, PLAY_KEYS, 1500)


def sc_fight(g, rng):
    """New game, no god mode: random movement, attacks, weapon changes and waits in Caverns (monsters, damage,
    deaths and whatever menus follow are all part of the trace)."""
    assert g.new_game(), 'did not reach Caverns'
    random_keys(g, rng, PLAY_KEYS, 4000, rate=0.4)


def sc_menus(g, rng):
    """Fresh boot to the main menu, then random keys through the menus (options, help, difficulty, story,
    New Game, ...). Leaving the app from a menu is a valid end of the trace."""
    g.until(lambda s: s['menu'] == 20, 400)              # "Enable sounds?" (default Yes)
    g.wait(40); g.tick('select')
    g.until(lambda s: s['menu'] == 3, 200)               # main menu
    random_keys(g, rng, MENU_KEYS, 3000, rate=0.25)


SCENARIOS = {'caverns': (sc_caverns, 11), 'fight': (sc_fight, 12), 'menus': (sc_menus, 13)}


def run(name):
    fn, seed = SCENARIOS[name]
    g = Recorder(name, seed)
    try:
        fn(g, random.Random(seed))
    except RuntimeError:          # the engine quit (e.g. Exit chosen in a menu): the trace ends here
        g.lines.append('EXIT')
    finally:
        bad = common.sanitizer_errors(g.quit())
    if bad:
        raise SystemExit(f'{name}: sanitizer: {bad[0]}')
    return g.lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('mode', choices=('record', 'check'))
    ap.add_argument('names', nargs='*', default=list(SCENARIOS))
    a = ap.parse_args()
    os.makedirs(GOLDEN, exist_ok=True)
    failed = 0
    for name in a.names:
        lines = run(name)
        path = os.path.join(GOLDEN, name + '.trace.gz')
        if a.mode == 'record':
            with gzip.GzipFile(path, 'wb', mtime=0) as f:
                f.write(('\n'.join(lines) + '\n').encode())
            print(f'{name}: recorded {len(lines)} ticks -> {os.path.relpath(path)}')
            continue
        with gzip.open(path, 'rt') as f:
            want = f.read().splitlines()
        diff = next((i for i, (x, y) in enumerate(zip(want, lines)) if x != y), None)
        if diff is None and len(want) == len(lines):
            print(f'{name}: identical ({len(lines)} ticks)')
            continue
        failed += 1
        if diff is None:
            print(f'{name}: length differs: golden {len(want)} ticks, now {len(lines)}')
        else:
            print(f'{name}: first difference at line {diff}:\n  golden {want[diff]}\n  now    {lines[diff]}')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
