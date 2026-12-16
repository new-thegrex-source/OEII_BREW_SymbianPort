#!/usr/bin/env python3
"""Closed-loop bot driver: runs the engine with OE2_PIPE (src/main.c pipe_tick), reads the per-tick status
line and sends one command line per tick. Import it from scripts:

    from drv import Game, MapGrid, goto, route, solve_lock
    g = Game('mytest')                     # build/qa/mytest, data dir copied from the Caverns save
    g.load_continue(); g.settle(); g.cmd('god')
    goto(g, MapGrid(1), 5, 21); g.shot('here')
    print(g.log, g.quit())

Status dict keys: tick st map x y ang hp maxhp xp lvl gold menu sel nitems fam lslot lhits face msg w
(w = world-state hash, see world_hash in src/main.c).
Canvas states used here: 3 playing, 7 dialog, 17 cinematic, 19 lock picking. Angles: 0 east, 256 north,
512 west, 768 south (y grows southwards)."""
import collections, os, re, subprocess
import common
from bsp import Map, LINE_DOOR

STRE = re.compile(r"S (\d+) st (-?\d+) map (-?\d+) x (-?\d+) y (-?\d+) ang (\d+) hp (-?\d+)/(\d+) xp (-?\d+) lvl (\d+) "
                  r"gold (-?\d+) menu (-?\d+) sel (-?\d+) nitems (-?\d+) fam (\d+) lock (\d+) (\d+) face '(.*)' msg '(.*)' w ([0-9a-f]{8})$")
FIELDS = ('tick st map x y ang hp maxhp xp lvl gold menu sel nitems fam lslot lhits').split()
DIRS = {0: (1, 0), 256: (0, -1), 512: (-1, 0), 768: (0, 1)}


class Game:
    def __init__(self, out, save=common.DEFAULT_SAVE, asan=False, seed=1, args=()):
        """out: output dir (relative -> build/qa/out). save: save dir to start from (None = fresh boot).
        seed: OE2_SEED for GETRAND (None = random)."""
        self.out = common.out_path(out)
        os.makedirs(self.out, exist_ok=True)
        data = common.make_data_dir(os.path.join(self.out, 'data'), save)
        env = common.engine_env(seed, OE2_PIPE='1')
        self.err = open(os.path.join(self.out, 'stderr.txt'), 'w')
        self.p = subprocess.Popen([common.engine_bin(asan), '--data', data, *args], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=self.err, text=True, bufsize=1, cwd=common.ENG,
                                  env=env)
        self.s = None
        self.nshot = 0
        self.log = []      # distinct HUD messages seen, in order
        self._read()

    def _read(self):
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError('engine exited; see ' + self.out + '/stderr.txt')
            m = STRE.match(line.rstrip('\n'))
            if m:
                g = m.groups()
                self.s = dict(zip(FIELDS, map(int, g[:17])), face=g[17], msg=g[18], w=g[19])
                if self.s['msg'] and (not self.log or self.log[-1] != self.s['msg']):
                    self.log.append(self.s['msg'])
                return self.s

    def cmd(self, c):
        """Send one command line (keys, 'god', 'noclip', 'tp X Y', 'shot PATH'); one tick passes."""
        self.p.stdin.write(c + '\n')
        self.p.stdin.flush()
        return self._read()

    def tick(self, *keys):
        return self.cmd(' '.join(k for k in keys if k))

    def wait(self, n=1):
        for _ in range(n):
            self.tick()
        return self.s

    def shot(self, name=None):
        """Screenshot of the current frame to OUT/name.ppm (default s001, s002, ...)."""
        self.nshot += 1
        path = os.path.join(self.out, f'{name or "s%03d" % self.nshot}.ppm')
        self.cmd('shot ' + path)
        return path

    def until(self, cond, maxt=500, keys=()):
        for _ in range(maxt):
            if cond(self.s):
                return True
            self.tick(*keys)
        return cond(self.s)

    def quit(self):
        """End the run; returns the engine's stderr (check with common.sanitizer_errors)."""
        try:
            self.p.stdin.write('quit\n'); self.p.stdin.flush()
        except Exception:
            pass
        self.p.wait(timeout=60)
        try:
            self.p.stdin.close()   # may hold unsent bytes if the engine quit by itself
        except Exception:
            pass
        self.err.close()
        return open(os.path.join(self.out, 'stderr.txt')).read()

    # ---- high level
    def new_game(self):
        """From a fresh boot (save=None): sounds yes, New Game, Normal, select through the story to level 1."""
        self.until(lambda s: s['menu'] == 20, 400)          # "Enable sounds?" (default Yes)
        for want in (3, 16):                                  # main menu (New Game), difficulty (Normal)
            self.wait(40); self.tick('select')
            self.until(lambda s: s['menu'] == want, 200)
        self.wait(40); self.tick('select')
        calm = 0
        # Story pages, level start, wand dialogs and the cave-in cinematic; the intro script advances on key
        # presses, also in the playing state, so press select every 40 ticks (as the playtest @intro does).
        for i in range(4000):
            calm = calm + 1 if self.s['st'] == 3 and self.s['map'] == 1 else 0
            if calm >= 150:      # playing and not interrupted by a script for 6 s: intro done
                return self.settle()
            self.tick('select' if i % 40 == 39 else '')
        return False

    def load_continue(self):
        """From boot with a save: Continue -> travel map Enter -> playing."""
        self.until(lambda s: s['menu'] == 3 or s['menu'] == 0x14, 400)
        if self.s['menu'] == 0x14:
            self.tick('select'); self.wait(20)
        self.until(lambda s: s['menu'] == 3, 200)
        self.wait(10); self.tick('select')
        for _ in range(40):
            self.wait(10)
            if self.s['st'] == 3:
                break
            self.tick('select')
        return self.until(lambda s: s['st'] == 3, 400)

    def settle(self, maxt=200):
        """Wait until in playing state and not moving."""
        last = None
        for _ in range(maxt):
            k = (self.s['st'], self.s['x'], self.s['y'], self.s['ang'])
            if self.s['st'] == 3 and k == last:
                return True
            last = k
            self.tick()
        return False

    def skip_dialogs(self, maxt=600):
        """Press select while in dialog (7) / cinematic (17) states until back in playing state (3)."""
        for i in range(maxt):
            st = self.s['st']
            if st == 3:
                self.wait(3)
                if self.s['st'] == 3:
                    return True
                continue
            if st == 7:
                self.tick('select') if i % 6 == 0 else self.tick()
            elif st == 17:
                self.tick('select') if i % 30 == 29 else self.tick()
            else:
                self.tick()
        return False

    def menu_cheat(self, code='3666'):
        """Open the in-game menu and type a cheat code (3666 debug menu, 4332 give all, 1666 skip level)."""
        self.tick('soft1'); self.wait(10)
        for k in code:
            self.tick(k); self.wait(3)
        self.wait(10)

    def menu_pick(self, index):
        """Move the current menu selection to `index` and select it."""
        for _ in range(100):
            if self.s['sel'] == index:
                break
            self.tick('down' if self.s['sel'] < index else 'up'); self.wait(3)
        self.tick('select'); self.wait(10)

    def face(self, ang):
        for _ in range(4):
            if self.s['ang'] == ang:
                return True
            diff = (ang - self.s['ang']) & 0x3ff
            self.tick('left' if diff == 256 or diff == 512 else 'right')
            self.wait(6)
        return self.s['ang'] == ang

    def step(self, ang):
        """Face ang and try to move one tile. Returns True if moved."""
        self.face(ang)
        x, y = self.s['x'], self.s['y']
        self.tick('up')
        for _ in range(30):
            self.tick()
            if (self.s['x'], self.s['y']) != (x, y) or self.s['st'] != 3:
                break
        self.wait(4)
        return (self.s['x'], self.s['y']) != (x, y)


class MapGrid:
    """Walls of a map for BFS path finding between tile centres. Doors count as open; tiles the bot failed to
    enter are added to `blocked`."""
    def __init__(self, m):
        self.lines = [(x1, y1, x2, y2, fl) for (x1, y1, x2, y2, _, _, fl) in Map(m).lines]
        self.blocked = set()

    @staticmethod
    def _inter(a, b, c, d):
        def cr(o, p, q):
            return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
        d1, d2, d3, d4 = cr(c, d, a), cr(c, d, b), cr(a, b, c), cr(a, b, d)
        return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and d1 != 0 and d2 != 0

    def wall(self, x, y, nx, ny, doors_ok=True):
        a = (x * 64 + 32, y * 64 + 32); b = (nx * 64 + 32, ny * 64 + 32)
        for (x1, y1, x2, y2, fl) in self.lines:
            if doors_ok and fl & LINE_DOOR:
                continue
            if self._inter(a, b, (x1, y1), (x2, y2)):
                return True
        return False

    def path(self, s, t, avoid=()):
        """List of tiles from s (exclusive) to t (inclusive), or None."""
        prev = {s: None}
        q = collections.deque([s])
        while q:
            c = q.popleft()
            if c == t:
                break
            for ang, (dx, dy) in DIRS.items():
                n = (c[0] + dx, c[1] + dy)
                if not (0 <= n[0] < 32 and 0 <= n[1] < 32) or n in prev:
                    continue
                if (n in self.blocked or n in avoid) and n != t:
                    continue
                if self.wall(c[0], c[1], n[0], n[1]):
                    continue
                prev[n] = c
                q.append(n)
        if t not in prev:
            return None
        out = []
        c = t
        while c != s:
            out.append(c)
            c = prev[c]
        return out[::-1]


def goto(g, grid, tx, ty, maxsteps=200, fight=True, stop_adjacent=False):
    """Walk to (tx,ty) (or next to it, facing it, with stop_adjacent). Opens doors, pushes boulders and, if
    fight, attacks whatever blocks the way. Returns True when there."""
    fails = {}
    for _ in range(maxsteps):
        g.skip_dialogs()
        s = (g.s['x'], g.s['y'])
        if os.environ.get('DRVDBG'):
            print('goto at', s, g.s['st'], g.s['ang'], g.s['face'], g.s['tick'], flush=True)
        if s == (tx, ty):
            return True
        p = grid.path(s, (tx, ty))
        if not p:
            print('no path', s, '->', (tx, ty)); return False
        n = p[0]
        ang = [a for a, d in DIRS.items() if (s[0] + d[0], s[1] + d[1]) == n][0]
        if stop_adjacent and len(p) == 1:
            g.face(ang)
            return True
        if not g.step(ang):
            g.skip_dialogs()
            if (g.s['x'], g.s['y']) != s:
                continue
            face = g.s['face']
            fails[n] = fails.get(n, 0) + 1
            if fails[n] > 3:
                grid.blocked.add(n)
            if 'Boul' in face:
                g.tick('select'); g.wait(40)
                continue
            if fight and face and 'Locked' not in face and 'Door' not in face:
                for _ in range(10):   # something in the way: hit it a few times
                    g.tick('select'); g.wait(25); g.skip_dialogs()
                    if not g.s['face'] or g.s['face'] != face:
                        break
                if g.s['face'] == face:
                    grid.blocked.add(n)
            elif (face and ('Door' in face)) or (not face and fails[n] <= 2):
                g.tick('select'); g.wait(30); g.skip_dialogs()
            else:
                grid.blocked.add(n)
    return (g.s['x'], g.s['y']) == (tx, ty)


def route(g, grid, pts):
    """goto each point in turn; stops at the first failure."""
    for (x, y) in pts:
        ok = goto(g, grid, x, y)
        print('route', (x, y), ok, (g.s['x'], g.s['y']), 'hp', g.s['hp'], flush=True)
        if not ok:
            return False
    return True


def solve_lock(g, maxpress=80):
    """In the lock-picking state (19): find each slot's direction (each must be hit twice). True when done."""
    keys = ['up', 'down', 'left', 'right']
    for _ in range(maxpress):
        if g.s['st'] != 19:
            return g.s['lhits'] >= 10
        if g.s['lhits'] >= 10:
            g.wait(30)
            return True
        slot, hits = g.s['lslot'], g.s['lhits']
        for k in keys:
            g.tick(k); g.wait(8)
            if g.s['lslot'] != slot or g.s['lhits'] > hits or g.s['lhits'] >= 10:
                if g.s['lslot'] == slot and g.s['lhits'] < 10:
                    g.tick(k); g.wait(8)
                break
    return g.s['lhits'] >= 10


if __name__ == '__main__':
    # Interactive smoke test: drv.py OUT [MAP]  -> load the save, print status, take a screenshot.
    import sys
    g = Game(sys.argv[1] if len(sys.argv) > 1 else 'drv_smoke')
    g.load_continue(); g.settle()
    print(g.s)
    print(g.shot('smoke'))
    print(common.sanitizer_errors(g.quit()))
