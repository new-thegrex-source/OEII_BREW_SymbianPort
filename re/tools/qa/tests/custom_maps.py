#!/usr/bin/env python3
"""Verify loose BSP discovery, paging, loading, restarts and isolated saves."""
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import common
from bsp import Map
from drv import Game


def change_map(g):
    if g.s['menu'] == 3:
        for key in '3666':
            g.tick(key)
            g.wait(3)
    else:
        g.menu_cheat()
    assert g.s['menu'] == 200, g.s
    g.menu_pick(3)
    assert g.s['menu'] == 201, g.s


def check(g):
    data = Path(g.out) / 'data'
    assert g.until(lambda s: s['menu'] == 20)
    g.wait(40)
    g.tick('select')
    assert g.until(lambda s: s['menu'] == 3)
    change_map(g)
    assert g.s['nitems'] == 16
    g.tick('soft1')
    g.wait(5)
    # Add files while running. The next menu must rescan the directory.
    maps = data / 'maps'
    maps.mkdir(exist_ok=True)
    sample = Map(11)
    (maps / 'broken.bsp').write_bytes(sample.raw[:80])
    (maps / 'example.BSP').write_bytes(sample.raw)
    (maps / 'ignored.txt').write_bytes(sample.raw)
    for i in range(90):
        (maps / f'z{i:02}.bsp').write_bytes(sample.raw)
    g.menu_pick(3)
    assert 18 < g.s['nitems'] <= 96
    first_page = g.s['nitems']
    g.menu_pick(first_page - 1)
    assert g.s['menu'] == 201 and g.s['nitems'] < first_page
    g.menu_pick(16)
    assert g.s['nitems'] == first_page
    g.menu_pick(16)   # Broken file must leave the menu open.
    assert g.s['menu'] == 201
    g.menu_pick(17)   # First valid BSP, not a built-in level.
    assert g.settle() and (g.s['x'], g.s['y']) == sample.start, g.s
    assert (data / f'B{zlib.crc32(sample.raw):08x}_0').exists()
    assert not list(data.glob('SD_*'))
    (maps / 'example.BSP').unlink()
    change_map(g)
    g.menu_pick(16)   # In-game, row 16 restarts the cached BSP.
    assert g.settle() and (g.s['x'], g.s['y']) == sample.start, g.s
    assert not list(data.glob('SD_*'))
    change_map(g)
    g.menu_pick(9)
    assert g.s['map'] == 8 and (g.s['x'], g.s['y']) == Map(8).start, g.s


if __name__ == '__main__':
    game = Game('test_custom_maps', save=None)
    try:
        check(game)
    finally:
        errors = common.sanitizer_errors(game.quit())
    assert not errors, errors[:3]
    print('Custom maps passed')
