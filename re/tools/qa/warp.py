#!/usr/bin/env python3
"""Warp to a map with the debug menu (3666 -> Change Map) from the Caverns save, then run extra scripted keys.

  warp.py OUT MAP TICKS ["EXTRA KEYS"] ["SHOTS"] [--asan] [--save DIR] [--seed N] [--keylog]

The map is loaded and playable around tick 950. EXTRA KEYS use the common.expand_keys shorthand
('t:key', 't:key*n/step'), SHOTS 't t a-b/s'. Example: look around the arrival point of Darkfel (map 3):
  warp.py darkfel 3 1300 "1000:left*4/20 1100:soft2" "960-1290/30"
Writes OUT/tickNNNNN.ppm, OUT/sheet.png, OUT/log.txt (OUT relative -> build/qa/OUT)."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common


def warp_keys(m):
    """From the Caverns save: sounds yes, Continue, travel map, in-game menu, 3666, Change Map, map m, dialogs."""
    return common.expand_keys(f'200:select 300:select 360:select 420:soft1 440:3 445:6 450:6 455:6 480:down*3/5 '
                              f'520:select 540:down*{m + 1}/5 600:select 700:select 800:select 900:select')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('out'); ap.add_argument('map', type=int); ap.add_argument('ticks', type=int)
    ap.add_argument('extra', nargs='?', default=''); ap.add_argument('shots', nargs='?', default='')
    ap.add_argument('--asan', action='store_true'); ap.add_argument('--keylog', action='store_true')
    ap.add_argument('--save', default=common.DEFAULT_SAVE); ap.add_argument('--seed', type=int, default=1)
    a = ap.parse_args()
    out = common.out_path(a.out)
    code, err = common.run_script(out, a.ticks, warp_keys(a.map) + common.expand_keys(a.extra),
                                  common.expand_ticks(a.shots), asan=a.asan, save=a.save, seed=a.seed, keylog=a.keylog)
    print(err[-3000:], end='')
    print('exit', code, 'sanitizer', common.sanitizer_errors(err)[:3])
    print('sheet', os.path.join(out, 'sheet.png'))
