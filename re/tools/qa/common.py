"""Shared paths and helpers for the QA tools (see README.md).

All outputs (data dirs, saves, screenshots, logs) go under build/qa/ by default; nothing here writes to
gamedata/ or to the source tree."""
import os, shutil, struct, subprocess, sys, zlib

ENG = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
GAMEDATA = os.path.join(ENG, 'gamedata')
QA_OUT = os.path.join(ENG, 'build', 'qa')
BIN = {'rel': os.path.join(ENG, 'build', 'src', 'oe2'), 'asan': os.path.join(ENG, 'build-asan', 'src', 'oe2')}
DEFAULT_SAVE = os.path.join(QA_OUT, 'saves', 'l1')   # made by mksave.py new (start of Caverns)


def out_path(p):
    """Relative output names land under build/qa/; absolute paths are used as given."""
    return p if os.path.isabs(p) else os.path.join(QA_OUT, p)


def engine_bin(asan=False):
    """OE2_BIN overrides; otherwise build/src/oe2 or build-asan/src/oe2."""
    b = os.environ.get('OE2_BIN') or BIN['asan' if asan else 'rel']
    if not os.path.exists(b):
        raise SystemExit(f'{b} not found: build it first (cmake --build {os.path.dirname(os.path.dirname(b))})')
    return b


def assets_dir():
    """Unpacked .bar resources (.bsp maps, entities, strings): re/assets, else extracted once into build/qa/assets."""
    a = os.path.join(ENG, 're', 'assets')
    if os.path.exists(os.path.join(a, '1000_entities.bin')):
        return a
    a = os.path.join(QA_OUT, 'assets')
    if not os.path.exists(os.path.join(a, '1000_entities.bin')):
        subprocess.run([sys.executable, os.path.join(ENG, 're', 'tools', 'barextract.py'),
                        os.path.join(GAMEDATA, 'orcsandelves2.bar'), a], check=True)
    return a


def make_data_dir(data, save=None):
    """Fresh private data dir: a copy of save dir `save` (Config/SD_n), or empty; links to the gamedata bar/mod."""
    if os.path.exists(data):
        shutil.rmtree(data)
    if save:
        if not os.path.isdir(save):
            raise SystemExit(f'save dir {save} not found (make it with re/tools/qa/mksave.py new)')
        shutil.copytree(save, data, symlinks=True)
    else:
        os.makedirs(data)
    for f in ('orcsandelves2.bar', 'orcsandelves2.mod'):
        dst = os.path.join(data, f)
        if os.path.lexists(dst):
            os.remove(dst)
        os.symlink(os.path.realpath(os.path.join(GAMEDATA, f)), dst)
    return data


def engine_env(seed=None, **extra):
    """Headless env: dummy SDL drivers, virtual clock, sanitizer options, fixed GETRAND seed (OE2_SEED)."""
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', OE2_VCLOCK='1')
    env.setdefault('ASAN_OPTIONS', 'detect_leaks=0')
    env.setdefault('UBSAN_OPTIONS', 'print_stacktrace=1')
    if seed is not None:
        env['OE2_SEED'] = str(seed)
    env.update({k: str(v) for k, v in extra.items()})
    return env


def run_script(out, ticks, keys, shots, asan=False, save=None, seed=None, keylog=False, timeout=3000):
    """Run the engine with an OE2_KEYS script (list of 't:key') for `ticks` ticks, screenshots at `shots` (+ the
    last tick), in a private data dir out/data (copy of `save`). Writes out/log.txt (stderr) and out/sheet.png.
    Returns (exit code or 'timeout', stderr)."""
    os.makedirs(out, exist_ok=True)
    data = make_data_dir(os.path.join(out, 'data'), save)
    env = engine_env(seed, OE2_TICKS=ticks, OE2_KEYS=','.join(keys), OE2_SHOT=out,
                     OE2_SHOT_AT=','.join(map(str, shots)))
    if keylog:
        env['OE2_KEYLOG'] = '1'
    try:
        r = subprocess.run([engine_bin(asan), '--data', data], cwd=ENG, env=env, capture_output=True, text=True,
                           timeout=timeout)
        code, err = r.returncode, r.stderr
    except subprocess.TimeoutExpired as e:
        code, err = 'timeout', (e.stderr or b'').decode('latin1', 'replace')
    open(os.path.join(out, 'log.txt'), 'w').write(err)
    ppms = [os.path.join(out, f'tick{t:05d}.ppm') for t in sorted(set(shots) | {ticks})]
    ppms = [p for p in ppms if os.path.exists(p)]
    if ppms:
        contact_sheet(os.path.join(out, 'sheet.png'), ppms)
    return code, err


def sanitizer_errors(text):
    return [l for l in text.splitlines() if 'runtime error' in l or 'ERROR: AddressSanitizer' in l
            or 'ERROR: LeakSanitizer' in l]


def expand_keys(spec):
    """Key script shorthand -> list of 't:key'. Tokens: 't:key'; 't:key*n/step' (n presses, every step ticks);
    '@intro' (new game from boot: sounds yes, New Game, Normal, then select through the story to level 1)."""
    keys = []
    for tok in spec.split():
        if tok == '@intro':
            keys += ['200:select', '260:select', '330:select'] + [f'{t}:select' for t in range(370, 1101, 40)]
            continue
        t, k = tok.split(':')
        if '*' in k:
            k, rep = k.split('*')
            n, step = rep.split('/')
            keys += [f'{int(t) + i * int(step)}:{k}' for i in range(int(n))]
        else:
            keys.append(tok)
    return keys


def parse_maps(s):
    """'1-14' / '1,3,5-7' -> list of map numbers."""
    out = []
    for part in s.split(','):
        lo, _, hi = part.partition('-')
        out += list(range(int(lo), int(hi or lo) + 1))
    return out


def expand_ticks(spec):
    """'t t a-b/s ...' -> list of ints (a-b/s = every s ticks from a to b)."""
    out = []
    for tok in spec.split():
        if '-' in tok:
            a, b, s = tok.replace('/', '-').split('-')
            out += list(range(int(a), int(b) + 1, int(s)))
        else:
            out.append(int(tok))
    return out


def read_ppm(path):
    d = open(path, 'rb').read().split(maxsplit=4)
    w, h = int(d[1]), int(d[2])
    return w, h, d[4][:w * h * 3]


def write_png(path, w, h, rgb):
    raw = b''.join(b'\x00' + bytes(rgb[y * w * 3:(y + 1) * w * 3]) for y in range(h))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) +
                           chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def contact_sheet(out_png, paths, cols=5, scale=1):
    """PNG grid of PPM screenshots (4 px gaps), each upscaled by `scale`."""
    imgs = [read_ppm(p) for p in paths]
    if not imgs:
        raise SystemExit('no screenshots')
    w, h = imgs[0][0] * scale, imgs[0][1] * scale
    cols = min(cols, len(imgs)); rows = (len(imgs) + cols - 1) // cols
    W, H = w * cols + 4 * (cols - 1), h * rows + 4 * (rows - 1)
    buf = bytearray(b'\x40' * (W * H * 3))
    for k, (iw, ih, px) in enumerate(imgs):
        ox, oy = (k % cols) * (w + 4), (k // cols) * (h + 4)
        for y in range(ih * scale):
            row = px[(y // scale) * iw * 3:(y // scale + 1) * iw * 3]
            if scale > 1:
                row = b''.join(row[x * 3:x * 3 + 3] * scale for x in range(iw))
            buf[((oy + y) * W + ox) * 3:((oy + y) * W + ox + iw * scale) * 3] = row
    write_png(out_png, W, H, buf)
    return out_png
