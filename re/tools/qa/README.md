# QA tools — headless bot, fuzzers, map sweep

This source distribution omits recorded traces. Use `python re/tools/qa/golden.py record` with a known build before running regression comparisons.

Tools for playtesting the engine without a window. They run the real builds (`build/src/oe2`, or
`build-asan/src/oe2` with `--asan`; `OE2_BIN=path` overrides) and need `gamedata/orcsandelves2.bar` and
`.mod`. Every run gets a private data dir, so saves never touch `gamedata/`. All outputs (save dirs,
screenshots, contact sheets, logs, map pictures) go under `build/qa/` (relative output names are resolved
there). Nothing they write belongs in the repo.

Map tools read the unpacked level data from `re/assets/`; if that is missing they unpack the .bar once into
`build/qa/assets/` with `re/tools/barextract.py`.

Run everything from anywhere, e.g. `python3 re/tools/qa/fuzz.py ...` from the worktree root.

## Engine hooks (env vars, developer use only)

| Variable | Where | Effect |
|---|---|---|
| `OE2_VCLOCK=1` | src/main.c | virtual clock: 40 ms of game time per tick, no sleeping |
| `OE2_TICKS=N` | src/main.c | quit after N ticks |
| `OE2_KEYS=t:key,...` | src/main.c | press keys at given ticks (`up down left right select soft1 soft2 clr star pound 0..9`) |
| `OE2_SHOT=dir`, `OE2_SHOT_AT=t,t` | src/main.c | write `dir/tickNNNNN.ppm` at those ticks and at exit |
| `OE2_PIPE=1` | src/main.c | lock-step bot control over stdin/stdout (implies `OE2_VCLOCK`), see below |
| `OE2_SEED=N` | src/game/brew_shim.c | fixed GETRAND seed: same keys + same seed = identical run |
| `OE2_KEYLOG=1` | src/game/canvas_input.c | log every key with Canvas state and action to stderr |

Without `OE2_SEED` the dice are seeded from the clock and an address (ASLR), so runs with the same keys
diverge as soon as combat rolls dice. All tools here set `OE2_SEED` (default 1, `--seed N`).

`OE2_PIPE` protocol: before every tick the engine prints one status line

    S <tick> st <Canvas.state> map <id> x <tileX> y <tileY> ang <0..1023> hp <hp>/<max> xp <xp> lvl <n>
      gold <n> menu <MenuSystem.menu> sel <selectedIndex> nitems <n> fam <isFamiliar> lock <slot> <hits>
      face '<faced entity name>' msg '<first HUD message>'

and then reads one line from stdin; one input line = one tick. A line is empty (just tick), key names
separated by spaces, `shot PATH` (PPM screenshot), `god` (Player.god = 1), `noclip` (toggle), `tp X Y`
(move to tile X,Y), or `quit`. Canvas states: 3 playing, 7 dialog, 17 cinematic, 19 lock picking, 2 menu.
Angles: 0 east, 256 north, 512 west, 768 south.

## Tools

| File | What it does |
|---|---|
| `common.py` | paths, private data dirs, engine env, key-script shorthand, PPM/PNG/contact sheets |
| `bsp.py` | reader for maps (`.bsp`: walls, doors, sprites, tile events, start) and entity defs |
| `drv.py` | bot driver: `Game` (OE2_PIPE process: `tick`, `wait`, `cmd`, `shot`, `new_game`, `load_continue`, `skip_dialogs`, `face`, `step`, `menu_cheat`, `menu_pick`), `MapGrid` (BFS over walls), `goto`, `route`, `solve_lock` |
| `mksave.py` | make save dirs: `new` (intro -> start of Caverns, the default save) or MAP (debug warp + "Equip for map") |
| `explore.py` | explorer bot: visits every NPC / pickup / container / breakable of a map, fights, picks locks |
| `fuzz.py` | parallel random-key fuzzer: per map (debug warp, optional god mode) or menus (`--menu`) |
| `where.py` | for a fuzz run with a sanitizer report: the keys pressed right before it |
| `replay.py` | re-run a key script (e.g. a fuzz run's `keys.txt`) with screenshots |
| `warp.py` | warp to a map from the save and run extra scripted keys with screenshots |
| `sweep.py` | all maps in parallel: new game, warp, walk/turn/automap, screenshots |
| `mapdump.py` | ASCII plan of a map with an entity legend, or `-l` list of entities and tile events |
| `mapimg.py` | top-down PNG of a map (walls, doors, entities by type, events, start) |
| `defs.py` | find entity defs by name/type and (`--maps`) where they are placed |
| `sheet.py` | contact sheet / upscaled side-by-side PNG of PPM screenshots |
| `tests/caverns_exit.py` | regression: bot walks Caverns to the exit -> statistics -> travel map -> Dwarkar |
| `tests/save_load.py` | regression: play, save from the menu, reload, check position/XP/gold, look at corpse/boulder |
| `golden.py` | golden traces recorded at classic-1.0: `check` replays 3 seeded scenarios from boot (Caverns to Dwarkar, a no-god fight, menus) and compares every tick's state and world hash; `record` rewrites them (only when game rules are meant to change) |

The single-run contact-sheet tool `re/tools/playtest.py` (see `re/port/QA.md`) is still the quickest way to
script a short key sequence from boot.

## Examples

    # once per checkout (and after save-format changes): the Caverns start save -> build/qa/saves/l1
    python3 re/tools/qa/mksave.py new

    # play Caverns to the exit (bot, god mode) under ASan; exit 0 = pass, look at build/qa/test_caverns_exit/sheet.png
    python3 re/tools/qa/tests/caverns_exit.py --asan
    python3 re/tools/qa/tests/save_load.py --asan
    python3 re/tools/qa/golden.py check          # must print 'identical' for all three after any change

    # explore a whole map; for other maps make an equipped save first
    python3 re/tools/qa/explore.py explore_m1 1 --asan --god
    python3 re/tools/qa/mksave.py 2                      # -> build/qa/saves/m2
    python3 re/tools/qa/explore.py explore_m2 2 --save build/qa/saves/m2 --god

    # sweep all maps under ASan (sheets in build/qa/sweep/mNN/sheet.png)
    python3 re/tools/qa/sweep.py --asan

    # fuzz: 28 runs of 5000 ticks over all 14 maps (ASan), the same with god mode, and 8 menu runs
    python3 re/tools/qa/fuzz.py fz --runs 28 --ticks 5000
    python3 re/tools/qa/fuzz.py fzg --runs 28 --ticks 20000 --god --seed 1000
    python3 re/tools/qa/fuzz.py fzm --menu --runs 8 --ticks 6000
    # a finding: which keys led there, then replay it with screenshots around that point
    python3 re/tools/qa/where.py build/qa/fz/m7_s7
    python3 re/tools/qa/replay.py rp build/qa/fz/m7_s7/keys.txt 5000 "2000-2600/20" --seed 7

    # warp to Darkfel (map 7), turn left twice, skip the door help box, turn right x3, screenshots
    python3 re/tools/qa/warp.py darkfel 7 1300 "1000:left*2/20 1060:soft2 1100:right*3/20" "960-1290/30"

    # map plans for route planning / tp targets
    python3 re/tools/qa/mapdump.py 2
    python3 re/tools/qa/mapdump.py 2 -l | grep -i lever
    python3 re/tools/qa/mapimg.py 2 --scale 3           # -> build/qa/maps/map02.png
    python3 re/tools/qa/defs.py Lever --maps

    # own bot script: use the first lever in Dwarkar (needs build/qa/saves/m2, see above)
    python3 - <<'EOF'
    import sys; sys.path.insert(0, 're/tools/qa')
    from drv import Game
    g = Game('lever', save='build/qa/saves/m2')  # output in build/qa/lever
    g.load_continue(); g.settle(); g.skip_dialogs(); g.cmd('god')
    g.cmd('tp 4 20'); g.wait(10); g.face(256); print('facing', g.s['face'])
    g.tick('select'); g.wait(40); g.shot('lever')   # -> build/qa/lever/lever.ppm
    print(g.log); g.quit()
    EOF

Runs are fast: the virtual clock skips presenting, so a 5000-tick ASan fuzz run takes a few seconds and the
Caverns exit test about 3 s. The explorer is slower (Python path finding), about 2 minutes per map.

Fuzz key timings (debug warp at fixed ticks after loading the save) and the bot's menu indices follow the
current menus; if menus change, check `fuzz.py BOOT_TO_DEBUG`, `warp.py warp_keys`, `sweep.py sweep_keys`
and `mksave.py` against a screenshot.
