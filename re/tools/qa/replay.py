#!/usr/bin/env python3
"""Re-run a recorded key script (e.g. a fuzz run's keys.txt) with screenshots, to look at or bisect a finding.

  replay.py OUT KEYFILE TICKS "SHOTS" [--seed N] [--save DIR] [--rel] [--no-keylog]

KEYFILE holds 't:key' tokens (whitespace separated); SHOTS is 't t a-b/s ...' (see common.expand_ticks).
Use the same --seed as the original run (fuzz.py run names end in _s<seed>). ASan build unless --rel.
Writes OUT/log.txt, OUT/tickNNNNN.ppm and OUT/sheet.png (OUT relative -> build/qa/OUT)."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

ap = argparse.ArgumentParser()
ap.add_argument('out'); ap.add_argument('keyfile'); ap.add_argument('ticks', type=int); ap.add_argument('shots')
ap.add_argument('--seed', type=int, default=None)
ap.add_argument('--save', default=common.DEFAULT_SAVE)
ap.add_argument('--rel', action='store_true')
ap.add_argument('--no-keylog', action='store_true')
a = ap.parse_args()
out = common.out_path(a.out)
code, err = common.run_script(out, a.ticks, open(a.keyfile).read().split(), common.expand_ticks(a.shots),
                              asan=not a.rel, save=a.save, seed=a.seed, keylog=not a.no_keylog)
print('exit', code, 'sanitizer', common.sanitizer_errors(err)[:3])
print('sheet', os.path.join(out, 'sheet.png'))
