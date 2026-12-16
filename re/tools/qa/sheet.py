#!/usr/bin/env python3
"""sheet.py OUT.png [--cols N] [--scale K] FILE.ppm... : contact sheet (PNG grid) of screenshots, optionally
upscaled K times (e.g. --cols 2 --scale 3 for a side-by-side close look)."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

ap = argparse.ArgumentParser()
ap.add_argument('out'); ap.add_argument('files', nargs='+')
ap.add_argument('--cols', type=int, default=5); ap.add_argument('--scale', type=int, default=1)
a = ap.parse_args()
print(common.contact_sheet(a.out, a.files, cols=a.cols, scale=a.scale))
