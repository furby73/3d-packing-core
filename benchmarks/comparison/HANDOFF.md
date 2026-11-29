# Handoff: improving packer from these results

Written for whoever picks this up next, person or coding agent. It says where packer
loses, where in `src/` that happens, and how to check that a change helps. Read in
this order:

1. this file;
2. `FINDINGS.md`: what was found, with the evidence;
3. `results/report/RESULTS.md`: every table, chart and layout picture;
4. `METHODOLOGY.md`: how any single number was produced (look things up there, no need to read it end to end);
5. `results/COMMANDS.md`: the exact commands behind `results/`.

## What was measured

packer v0.0.5 (tag `v0.0.5`, commit `77400b1`, the `src/` this branch starts from) was
run against sparrow-3d (best published heuristic for this problem), Formlabs PreForm
(industrial auto-packer) and pack3d. The main measure: every solver gets the same
container floor, and the lowest total height wins. packer itself only answers "do these
parts fit into N containers of this size?". `harness/strip_packer.py` turns that into
"lowest height" by running packer again and again at smaller heights, and every one of
those runs starts from scratch. Every layout was checked independently against
the exact triangle meshes (`harness/evaluate.py`). Only layouts that pass count.

## Where packer stands today (the numbers to beat)

| Problem | packer v0.0.5 | Best other |
|---|---|---|
| 15 ESICUP strip instances, 10 min, 1 core: height of best seed vs sparrow-3d, geometric mean | +35.6 % (release), +32.2 % (start temperature 0.15) | sparrow-3d (4 threads) |
| same, packer on 4 cores | +30.4 % | |
| `LAMAS_2022_ENGINE` (97 parts), strip, 10 min | no single-container layout at all | sparrow-3d 131.7 |
| `FUSE_CHESS_6SETS` (192 parts), print, gap 0 | 417.6 mm | sparrow-3d 62.4, PreForm 89.4 |
| `FUSEX1_ENGINE` (97 parts), print, gap 0 | 1,775.6 mm | sparrow-3d 104.7, PreForm 116.9 |
| `FUSE_CHESS_2SETS`, `FUSE_FIGURINES`, print, gap 0 | level with PreForm | sparrow-3d about 25 % lower |
| gap 0 on `STOYAN_2004_EX4` / `EX5` | 320 of 324 / 233 of 234 packer runs abort | |
| one 90 s run reaching 1.02 × packer's best height (5 instances × 20 seeds) | 0.21–0.32 success rate | 0.52–0.60 with start temperature 0.03–0.25 |

packer allows more rotations than sparrow-3d did: 24 axis-aligned orientations plus
sampled free ones, against 4 (Liu: 8). packer is behind anyway, so rotations do not
explain the gap.

## Improvement tasks, most valuable first

Line numbers are for `src/Packing.cpp` at `v0.0.5`.

### 1. The one-container attempt gets about 1 % of the time on large jobs

- **Where:**
  - `:338`: the greedy first pass may use at most 20 % of the time limit.
  - `:352–386`: parts it never reached each open a container of their own (`baselineTimedOut`).
  - `:420`: `attemptDeadline` splits the remaining time by `upperBound − target`, so a first pass that left 85 containers gives the one-container attempt about 1/85 of the time.
- **Evidence:** `FINDINGS.md`, section "packer gives the one-container attempt almost
  no time…". Every packer invocation is a row in
  `results/<suite>/packer/<instance>/seed<k>/probes.csv`:
  - `baseline_bin_count` is the number of containers after the first pass;
  - `baseline_seconds` is how long the first pass took;
  - `attempted_bin_counts` and `search_seconds` show what came after.
- **Why it matters beyond benchmarks:** it causes the engine and 6-chess-set failures,
  and production jobs with many parts hit the same path whenever the first pass times
  out.
- **Candidate fixes (none tested):**
  - size the split from a lower bound, `ceil(total part volume / container volume)`, instead of the first pass's count;
  - give the one-container attempt a fixed large share of the remaining time;
  - let the first pass finish by putting every part into some existing container before opening new ones.
- **How to check:** "Testing a change" below, commands for task 1.
- **Targets:**
  - a single-container engine layout in every 10-minute strip seed (today 0 of 3);
  - engine and 6-chess-set print heights in PreForm's range;
  - no regression beyond seed noise (about 5 %) on the other instances.

### 2. The starting temperature of 0.5 is too high

- **Where:** `:546`, `const double temperature = 0.5 * std::pow(0.002, p);`. The cost
  `change` counts overlapping pairs, so at 0.5 a move that creates one new overlap is
  accepted about one time in seven.
- **Evidence:** `FINDINGS.md`, section "packer's built-in annealing temperature is too high", with
  three screening rounds in `results/tune/round*/screen.csv`.
  - 0.03–0.25 all roughly double the success rate.
  - The final 10-minute height improves 2.5 %.
  - `STOYAN_2004_EX4` and `LAMAS_2022_CHESS` do not improve, and some low values are worse there.
- **Fix:** change `0.5` to `0.15`, which is the value used for every later run in this campaign.
  The schedule's end value stays at 0.001.
- **Open question:** whether the temperature should scale with the instance, because
  of the two instances that did not gain.
- **How to check:** the screen command for task 2.

### 3. Gap 0 aborts the whole run

- **Where:**
  - `:574–586`: `validatePacking` rebuilds the layout from the exported transforms (`makeState`) and throws `Internal error: output violates mesh clearance`.
  - The search accepted the same layout through `place()` on its incrementally built state.
- **Evidence:** `FINDINGS.md`, section "packer v0.0.5 aborts at gap 0…", and `results/findings-gap0`.
  The section includes a one-line reproduction.
- **Why it matters:** gap 0 is the platform's default (`parameters.gap`).
- **Fixes:**
  - classify exact face contact the same way in both paths;
  - when final validation fails, return the last layout that passed instead of nothing.
- **How to check:** the gap-0 command for task 3. Target: no aborts.

### 4. The remaining ~30 % to sparrow-3d (open research)

These are facts from this campaign followed by hypotheses nobody has tested:

- **Fact:** more time on the current approach barely helps. 60 minutes instead of 10
  moves packer from +40 % to +36 % of sparrow-3d's 10-minute result
  (`METHODOLOGY.md` §7.4), and four processes gain 1.4–3 %.
- **Fact:** every height the harness tries is a fresh packer run, so the layout
  that just fitted is thrown away. sparrow-3d keeps its layout while it shrinks the
  container. **Hypothesis:** a native "lowest height" mode in packer could recover much
  of the gap. It would start from the last layout that fitted, lower the ceiling a
  little, and repair the resulting overlaps. `probes.csv` shows how much time goes
  into restarting (`preparation_seconds` and `baseline_seconds` are paid again on every probe).
- **Fact:** packer's annealer scores a layout by how many pairs overlap, an integer
  (`conflict()` in the move loop, `:538–545`). A tiny overlap and a deep one cost the
  same. sparrow-3d minimises how much items overlap, with weights that adapt during the
  search; its source is `third_party/sparrow-3d`, pinned in `README.md`, and the method
  is in Gardeyn et al. 2025, linked from that README. **Hypothesis:** a continuous
  overlap measure would steer moves toward resolving overlaps that a pair count cannot
  tell apart.

If a change turns packer into a different solver (for example a native height mode),
give it a new solver name in `harness/run_suite.py` rather than reusing `packer`, so
the stored results stay comparable.

## Testing a change

Set up once with `README.md` → "Reproduce". For packer work only, the minimum is:

- Docker and the Python venv;
- the ESICUP checkout and `harness/prepare.py`;
- the three sample models;
- the `bench-runner` image, which needs `bin/packer-linux` and `third_party/pack3d`.

Run everything from `benchmarks/comparison` in a POSIX shell (Git Bash on Windows).

```sh
ANNEAL="--algorithm anneal --probe-fraction 0.15 --max-probe 120"

# build packer from this checkout's src/ (use --build-arg PACKER_VERSION_STRING=... to label it)
docker build -f docker/packer-src.Dockerfile -t bench-packer-dev:local ../..

# the same compiler on unmodified v0.0.5, for small effects (see "Comparing fairly")
git worktree add ../../../packer-base v0.0.5
docker build -f docker/packer-src.Dockerfile -t bench-packer-base:local ../../../packer-base
```

Task 1 (about 40 minutes on 8 cores):

```sh
.venv/Scripts/python harness/run_suite.py dev1-print-gap0 --solver packer --instances FUSE_CHESS_6SETS FUSEX1_ENGINE \
  --seeds 0 1 2 --budget 600 --lanes 2 4 6 8 10 12 --gap-rel 1e-5 --image bench-packer-dev:local --extra="$ANNEAL --grow-probe-until-fit"
.venv/Scripts/python harness/run_suite.py dev1-strip --solver packer --instances LAMAS_2022_ENGINE EGEBLAD_2009_MERGED4 \
  EGEBLAD_2009_MERGED5 STOYAN_2004_EX1 LAMAS_2022_CHESS STOYAN_2005_EX3 LIU_2015_EX1 STOYAN_2004_EX4 \
  --seeds 0 1 2 --budget 600 --lanes 0 2 4 6 8 10 12 14 --gap-rel 1e-5 --image bench-packer-dev:local --extra="$ANNEAL"
.venv/Scripts/python harness/evaluate.py results/dev1-print-gap0
.venv/Scripts/python harness/evaluate.py results/dev1-strip
.venv/Scripts/python harness/compare.py print-gap0/packer dev1-print-gap0/packer
.venv/Scripts/python harness/compare.py strip/packer dev1-strip/packer
```

The first five strip instances are the ones whose first pass runs out of time. The
last three are controls where it does not.

Task 2 (about 20 minutes per image on 8 cores): the screen targets come from
`results/strip/packer`.

```sh
echo '[{"name": "dev", "env": null}]' > dev-config.json
.venv/Scripts/python harness/tune_screen.py run dev1-screen --configs-file dev-config.json --seeds $(seq 301 320) \
  --lanes 0 2 4 6 8 10 12 14 --image bench-packer-dev:local
.venv/Scripts/python harness/tune_screen.py table dev1-screen
```

Run it a second time as `dev0-screen` with `--image bench-packer-base:local`. Use the
same seeds; with other seeds the comparison does not hold.

Task 3 (2 minutes):

```sh
.venv/Scripts/python harness/run_suite.py dev1-gap0 --solver packer --instances STOYAN_2004_EX3 STOYAN_2004_EX4 STOYAN_2004_EX5 \
  --seeds 0 --budget 120 --lanes 2 4 6 --image bench-packer-dev:local --extra="--probe-fraction 0.15 --max-probe 120"
grep -c "violates mesh clearance" results/dev1-gap0/packer/*/seed0/probes.csv
```

Without `--gap-rel` the harness passes gap 0. Compare the counts with the table in `FINDINGS.md`.

The full regression check is the 15-instance strip suite. It takes about an hour on
8 lanes:

```sh
.venv/Scripts/python harness/run_suite.py dev1-strip-full --solver packer --instances <the 15 names in results/COMMANDS.md, without LAMAS_2022_ENGINE> \
  --seeds 0 1 2 --budget 600 --lanes 0 2 4 6 8 10 12 14 --gap-rel 1e-5 --image bench-packer-dev:local --extra="$ANNEAL"
```

## Comparing fairly

- **Use a new suite name for every build.** `run_suite.py` skips any run whose
  `job.json` already records exit 0. Rerunning under an old suite name with a new image
  therefore silently does nothing for the runs that finished.
- **Know which build each number came from.** Every stored `packer` result is the
  release binary. A local GCC 15.2 build of the same code is about 12 % slower per step
  (`METHODOLOGY.md` §7.1).
  - A candidate that beats the stored results wins by at least that much, which is
    enough for task 1, where the effect is several times over.
  - For effects of a few percent, compare `bench-packer-dev` against `bench-packer-base`
    on the same machine, seeds and lanes.
- **Use the same lanes.** `--lanes` values are CPU sets passed to `docker --cpuset-cpus`.
  - These results used one logical CPU per physical core, leaving its sibling idle (`METHODOLOGY.md` §4.2).
  - On another machine, pick lanes the same way and rerun the baseline there. Timed
    results from different machines are not comparable.
- **Allow for seed noise.** One instance varies by about 4–5.5 % between seeds. Judge a
  change on the geometric mean over instances (`compare.py` prints it). Trust a
  per-instance claim only when it is beyond that noise.
- **Count only valid layouts.** Run `evaluate.py` on every new suite before reading any
  height.

## Rules learned the hard way

- **Run one queue at a time.** Stopping a parent shell did not stop the scripts it had
  started, and three queues once ran together and overwrote each other's results
  (`results/COMMANDS.md`, "Incident"). Check `docker ps` before starting anything.
- **Keep `--gap-rel 1e-5` on packer runs,** except when testing task 3. At gap 0,
  packer v0.0.5 aborts on flat-faced parts.
- **sparrow-3d exit code 2 is not a failure.** Its own final check rejects layouts that
  are actually clean (`FINDINGS.md`).
- **Windows:**
  - set `PYTHONIOENCODING=utf-8`;
  - set `MSYS_NO_PATHCONV=1` for hand-written `docker run -v` commands;
  - Python on Windows writes CRLF, so check line endings after scripted edits.

## Useful files

| File | What is in it |
|---|---|
| `results/<suite>/evaluated.csv` | one row per run: validity, height, densities, overlaps, solver exit, error |
| `results/<suite>/<solver>/<instance>/seed<k>/probes.csv` | every packer invocation: target height, first-pass containers and time, containers tried, height reached |
| `…/trace.csv` | every improvement with its time, for "height over time" |
| `…/job.json` | exact docker command, CPU lane, image, wall time, exit code |
| `results/tune/round*/screen.csv` | screen success counts per configuration and instance |
| `results/report/layouts/` | side-by-side pictures of each solver's best layout |
| `harness/compare.py` | A/B table of best and mean height per instance, with the geometric mean |
| `harness/strip_packer.py` | the height search around packer, with what each probe gets |

PreForm's own scene files (`scene.form`, about 100 MB, containing the models) are not
committed. Their placements are in `placements.json` next to where they were.
