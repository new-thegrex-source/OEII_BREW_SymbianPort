#!/usr/bin/env python3
"""Headless playtest: run the engine with scripted keys and build a contact sheet.

  re/tools/playtest.py OUTDIR TICKS "t:key t:key ..." "t t t ..." [--bin build/src/oe2] [--cols 5]

Keys: up down left right select soft1 soft2 clr star pound 0-9 (see src/main.c).
Writes OUTDIR/tickNNNNN.ppm per shot and OUTDIR/sheet.png. Prints the engine's stderr."""
import argparse, os, struct, subprocess, zlib

ap = argparse.ArgumentParser()
ap.add_argument('outdir'); ap.add_argument('ticks', type=int)
ap.add_argument('keys'); ap.add_argument('shots')
ap.add_argument('--bin', default='build/src/oe2'); ap.add_argument('--cols', type=int, default=5)
ap.add_argument('--timeout', type=int, default=600)
ap.add_argument('--data', default=None, help='data dir (default: OUTDIR/data with links to gamedata/ bar+mod, so saves stay out of gamedata/)')
a = ap.parse_args()
os.makedirs(a.outdir, exist_ok=True)
env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', OE2_TICKS=str(a.ticks), OE2_VCLOCK='1',
           OE2_KEYS=','.join(a.keys.split()), OE2_SHOT=a.outdir, OE2_SHOT_AT=','.join(a.shots.split()))
data = a.data or os.path.join(a.outdir, 'data')
if not a.data:
    os.makedirs(data, exist_ok=True)
    for f in ('orcsandelves2.bar', 'orcsandelves2.mod'):
        dst = os.path.join(data, f)
        if not os.path.exists(dst):
            os.symlink(os.path.realpath(os.path.join('gamedata', f)), dst)
r = subprocess.run([a.bin, '--data', data], env=env, capture_output=True, text=True, timeout=a.timeout)
print(r.stderr[-6000:], end='')
print('exit', r.returncode)

ticks = [int(t) for t in a.shots.split()] + [a.ticks]
imgs = []
for t in ticks:
    p = os.path.join(a.outdir, f'tick{t:05d}.ppm')
    if not os.path.exists(p):
        continue
    d = open(p, 'rb').read().split(maxsplit=4)
    w, h = int(d[1]), int(d[2])
    imgs.append((w, h, d[4][:w * h * 3]))
if not imgs:
    raise SystemExit('no screenshots')
w, h = imgs[0][0], imgs[0][1]
cols = min(a.cols, len(imgs)); rows = (len(imgs) + cols - 1) // cols
W, H = w * cols + 4 * (cols - 1), h * rows + 4 * (rows - 1)
buf = bytearray(b'\x40' * (W * H * 3))
for k, (iw, ih, px) in enumerate(imgs):
    ox, oy = (k % cols) * (w + 4), (k // cols) * (h + 4)
    for y in range(ih):
        buf[((oy + y) * W + ox) * 3:((oy + y) * W + ox + iw) * 3] = px[y * iw * 3:(y + 1) * iw * 3]
raw = b''.join(b'\x00' + bytes(buf[y * W * 3:(y + 1) * W * 3]) for y in range(H))
chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
open(os.path.join(a.outdir, 'sheet.png'), 'wb').write(
    b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)) +
    chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))
print('sheet', os.path.join(a.outdir, 'sheet.png'), len(imgs), 'frames')
