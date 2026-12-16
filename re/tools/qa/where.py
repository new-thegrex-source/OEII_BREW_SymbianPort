#!/usr/bin/env python3
"""where.py RUNDIR : for a fuzz run (fuzz.py output dir with keys.txt and log.txt, run with OE2_KEYLOG), print
how many scripted keys were pressed before the first sanitizer report and the last keys before it."""
import os, sys
d = sys.argv[1]
keys = open(os.path.join(d, 'keys.txt')).read().split()
n, err = 0, None
for line in open(os.path.join(d, 'log.txt'), errors='replace'):
    if line.startswith('key '):
        n += 1
    if 'runtime error' in line or 'AddressSanitizer' in line:
        err = line.strip()
        break
if not err:
    print('no sanitizer report in', d)
else:
    print(err)
    print('keys before error:', n, 'last keys:', keys[max(0, n - 20):n], 'next:', keys[n:n + 2])
