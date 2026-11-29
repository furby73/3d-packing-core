# External comparison — methodology

This document records exactly how packer was compared with other 3D irregular
packing solvers: what was run, on which inputs, with which settings, on which
machine, and how the results were checked. `README.md` has the results and the
commands to reproduce them; this file explains why each choice was made.

## 1. Solvers under test

| Solver | Version | What it optimises | Rotations | Threads | How it was run |
|---|---|---|---|---|---|
| **packer** | v0.0.5 release binary `packer-linux`, SHA-256 `c33087c7…aba0` — the exact binary the production worker pins | Fewest containers of a fixed size; stops at the first feasible layout | 24 axis-aligned + sampled free rotations | 1 | Inside `bench-runner` (Debian trixie, like the production distroless image), driven by `harness/strip_packer.py` or `harness/box_packer.py` |
| **sparrow-3d** | `JonasTollenaere/sparrow-3d@bf9babf` (2026-06-03) with `MeshCore@v0.1.5` (`c62230c`) | Fixed width and length, lowest height (3D irregular strip packing) | `n` angles around one axis at a time (`n` = 2, 4, 8), or none | 4 workers (its default) | Headless runner `sparrow/sparrow_cli.cpp` in `bench-sparrow` (Ubuntu 24.04, GCC 13, `-O3`) |
| **pack3d** | `fogleman/pack3d@4c6f72b` (2019) with `fogleman/fauxgl@abf826a` (2025-01-10) | Smallest bounding box, no container | 24 axis-aligned | 1 | `pack3d/main.go` (deadline + export wrapper around the unchanged `pack3d` package) in `bench-runner` |
| **Formlabs PreForm** | PreFormServer 3.65.1 (Local API 1.0.4), Windows | Auto-pack an SLS build chamber, `PACK_HEIGHT` = lowest height | its own choice | its own | `harness/preform_run.py` over the local HTTP API on the Windows host |

### 1.1 Changes made to third-party code

None of the search algorithms was modified. Only build and I/O glue was added:

- **sparrow-3d**: the shipped runners are Qt GUI programs with hard-coded instances.
  `sparrow/sparrow_cli.cpp` constructs the same `DiscreteRotationStripPackingTask` /
  `FixedRotationStripPackingTask` with `SparrowOptions` taken from the command line
  (seed, exploration and compression time, worker count), registers an observer that
  logs every improving solution with a timestamp, and writes `toJson()` of the result.
  `sparrow/CMakeLists.txt` builds the sparrow sources and MeshCore from local checkouts
  with Ubuntu packages instead of vcpkg. GCC 13 needed `-include cstdint` because
  MeshCore's bundled QuickHull uses `std::uint8_t` without including `<cstdint>`.
  MeshCore's OBJ/STL parser calls `std::locale("en_US.UTF-8")`, so the runtime image
  generates that locale.
- **pack3d**: upstream `cmd/pack3d` runs forever, seeds from the clock, and writes only a
  merged STL. `pack3d/main.go` repeats its `main` exactly (same `bvhDetail = 8`,
  `annealingIterations = 2,000,000`, `Deviation = side/32`, restart loop with `Reset()`),
  but seeds `math/rand` from `-seed`, records every improving state through the
  annealer's callback, and at the deadline writes the best state's per-item rigid
  transform. A `go.mod` was added to the vendored copy so it builds as a module;
  `go 1.22` in both modules keeps `rand.Seed` effective (Go 1.24 made it a no-op for
  newer modules).
- **packer**: unchanged; the official release binary is used.

## 2. Instances

### 2.1 Strip suite (ESICUP)

The 16 instances that sparrow-3d benchmarks, from
[ESICUP/datasets `3d_irregular`](https://github.com/ESICUP/datasets) at commit
`154a8f0` (2025-12-18): Stoyan et al. 2005 Examples 1–3, Egeblad et al. 2009
Merged1–5, Liu et al. 2015 Experiment 1 (HAPE3D's set), Lamas-Fernandez et al. 2022
Chess and Engine, and Stoyan et al. 2004 Examples 1–5. Each instance fixes the
container's width (X) and length (Y); the objective is the lowest height (Z) that
holds every item. The literature heights in `harness/prepare.py` are the "best
reported" values sparrow-3d's own benchmark programs use.

### 2.2 Normalisation (`harness/prepare.py`)

Every solver reads the same OBJ files. Each source STL/OBJ is:

1. loaded without processing, vertices merged by exact position;
2. stripped of faces with a repeated vertex and of faces packer would reject as
   degenerate (`|a|² = 0`, `|b|² = 0` or `|a×b|² ≤ 1e-28·|a|²·|b|²`, packer's own test);
3. repaired for T-junctions: a boundary edge that has another vertex lying on it
   (relative tolerance 1e-6) is split at that vertex until no such edge remains, so
   geometrically closed meshes also become topologically closed (packer only checks
   containment for closed meshes, and so does the verifier);
4. stripped of unreferenced vertices and translated so its minimum corner is the
   origin (a rigid move; sparrow's `AlignToMinimum` then becomes the identity);
5. written as `v`/`f` lines with 17 significant digits.

`data/normalized/catalog.json` records, per item, the source SHA-256, the OBJ SHA-256,
face counts, dropped faces, T-junction splits, watertightness, volume and extents.
Two Stoyan 2004 polytopes lost degenerate faces (polytope1: 2, polytope7: 1).
Stoyan 2004 `polytope7` stays non-manifold (two bodies share an edge); every other
item is watertight.

### 2.3 Print suite (PreForm comparison)

Real 3D-printing parts in millimetres, in Formlabs SLS chambers:

| Instance | Chamber footprint | Items |
|---|---|---|
| `FUSE_CHESS_2SETS` | Fuse 1, 165 × 165 mm | two Lamas-Fernandez chess sets (64 pieces, king 50 mm tall) |
| `FUSE_CHESS_6SETS` | Fuse 1, 165 × 165 mm | six chess sets (192 pieces) |
| `FUSE_FIGURINES` | Fuse 1, 165 × 165 mm | 8 horses (90 mm), 8 Spot cows (60 mm), 8 Stanford bunnies (60 mm) — the backend's sample models, uniformly scaled |
| `FUSEX1_ENGINE` | Fuse X1, 330 × 330 mm | the 97-part Lamas-Fernandez engine |

The Fuse chamber has 16 mm fillets on its vertical edges (reported by PreForm);
packer and sparrow get the full rectangle, which gives them about 0.8 % more floor
area than PreForm. This is noted wherever the print suite is reported.

## 3. Problem variants and how each solver was fitted to them

### 3.1 Fixed footprint, lowest height (strip suite, print suite)

- **sparrow-3d** solves this natively. Its default schedule is 8 min exploration then
  2 min compression; for a budget `T` the runner uses `0.8·T` and `0.2·T`. Rotation
  counts per instance are those of sparrow-3d's `Benchmark_Discrete_Rotation.cpp`
  (8 for Liu, 4 for the rest; Stoyan 2004 Example 1, which sparrow benchmarks only
  without rotation, uses 4).
- **packer** has no height objective, so `harness/strip_packer.py` searches for it with
  repeated cold-started runs inside one wall-clock budget:
  1. the first probe uses `1.05 × Σ(longest item extent)`, which always fits;
  2. after a probe that fits, the next target is `best_height × (1 − δ)`; the height
     actually reached (max Z of the placed vertices) becomes the new best;
  3. after a probe that does not fit, `δ` halves; when `δ < 0.2 %` it resets to 2 % and
     the probe length doubles (capped at 4 × the maximum);
  4. each probe gets `min(probe length, remaining budget − measured per-run overhead)`
     seconds of packer `-t`, with seed `seed·100000 + probe index`;
  5. targets never go below the volume bound `Σ volume / (W·L)`.
  Probe length and algorithm were chosen by the calibration in §5.
  packer stops at the first feasible layout and each probe starts from scratch, so
  this wrapper wastes work a native strip mode would keep; every probe is logged in
  `probes.csv` (target, budget, wall time, preparation, search seconds, bins tried,
  fallback flag, height reached) so the overhead can be quantified.
- **PreForm** solves this natively (`PACK_HEIGHT`), at a fixed chamber size, with no
  time setting; its wall time is recorded.

### 3.2 Smallest bounding box (box suite)

- **pack3d** solves this natively (minimises the bounding-box volume).
- **packer** uses `harness/box_packer.py`: the same probe schedule over a cubic
  container `s × s × s`, starting from `max(longest extent, 2·(Σ item AABB volume)^⅓)`;
  after a fit, `s` becomes the largest extent of the layout's tight box times `1 − δ`.
  The score is the tight bounding-box volume of the best layout.

## 4. Measurement

### 4.1 Machine

AMD Ryzen 7 4800H (8 cores / 16 threads, Zen 2, two 4-core CCX), 31.4 GiB RAM,
Windows 11 Pro 26300, Docker Desktop 28.5.1 on WSL 2 (16 vCPU, 15.3 GiB). The full
record of each run phase (Docker version, kernel, image IDs, binary and harness hashes)
is in `results/<suite>/environment-<solver>-<time>.json`. The local k3d cluster was
stopped during the runs; normal desktop activity was not controlled.

### 4.2 CPU placement

Every run is a `docker run --cpuset-cpus=<lane>` container. In the Docker VM logical
CPUs `2k` and `2k+1` are SMT siblings of physical core `k`. Single-threaded runs
(packer, pack3d) get one logical CPU per physical core (`2,4,…,14`; core 0 left to the
OS), so no two runs share a core. sparrow-3d runs get four physical cores each, one
logical CPU per core, on separate CCXs (`0,2,4,6` and `8,10,12,14`). Solver phases run
one after another, with these exceptions recorded in `results/COMMANDS.md`: the packer
strip phase used six lanes (`4 … 14`) while PreForm ran on the Windows host; the
packer print phase ran its three suites side by side on disjoint lanes; in the box
suite packer (`0 2 4 6`) and pack3d (`8 10 12 14`) ran side by side; and the follow-up
phases in §7 use all eight cores (`0 2 … 14`, or two four-core lanes).
WSL 2 does not pin its virtual CPUs to physical cores, so lanes isolate runs from each
other inside the VM but not from Windows processes.

### 4.3 Budget and seeds

Main budget 600 s wall clock per run (sparrow-3d's default schedule), seeds 0, 1, 2.
Job order is a fixed shuffle (`--order-seed 12345`). Each run writes an improvement
trace (`trace.csv`: time, best height or volume), so the best result at any earlier
time comes from the same run. Timing starts after the input is loaded for sparrow-3d
(loading takes milliseconds) and at process start for packer's harness and pack3d,
whose loading and preparation count against the budget.

## 5. Calibration of packer's harness

Before the main runs, `strip_packer.py` was run on three strip instances
(`LIU_2015_EX1`, `EGEBLAD_2009_MERGED3`, `STOYAN_2004_EX4`) with seed 7 (not used
later), a 300 s budget, both packer algorithms and probe fractions 0.02, 0.05 and 0.15
of the budget (`results/calib`). Best height per variant:

| Variant | Merged3 | Liu | Stoyan 2004 Ex4 |
|---|---|---|---|
| anneal, 0.02 | 27.44 | 36.19 | 77.71 |
| anneal, 0.05 | 26.89 | 36.75 | 76.23 |
| anneal, 0.15 | **26.26** | **35.15** | 72.88 |
| constructive, 0.02 | 29.85 | 37.31 | 67.60 |
| constructive, 0.05 | 30.00 | 37.09 | 68.02 |
| constructive, 0.15 | 26.89 | 37.59 | **65.26** |

Longer probes were better for both algorithms, so the main runs use 0.15 of the budget
per probe with the cap raised to 120 s (90 s probes at 600 s). Neither algorithm wins
everywhere, so the strip suite is run with both: `packer` is `--algorithm anneal`
(the platform default) and `packer-constructive` is `--algorithm constructive`.
Tuning on a subset of the main suite favours packer slightly; the seeds differ, and all
16 instances are reported.

### 5.1 Gap

A first calibration at gap 0 was discarded: packer v0.0.5 aborted almost every probe
on `STOYAN_2004_EX4` with `Internal error: output violates mesh clearance` (see
`FINDINGS.md`; `results/findings-gap0` measures how often). All packer runs therefore
use `--gap = 1e-5 × max(W, L)` (`--gap-rel 1e-5` in `run_suite.py`), e.g. 0.00035 on
the Stoyan instances and 0.0033 mm in the Fuse X1 chamber. sparrow-3d, pack3d and
PreForm (spacing 0) run at gap 0. The validator checks every layout at gap 0.

### 5.2 Harness changes made during the campaign

- `strip_packer.py --grow-probe-until-fit`: in the strip suite packer never fitted the
  97-part engine (2.2 M triangles) into one container. Its first-fit baseline ran out
  of its 20 % time share after a few parts, and the original harness answered each
  failure by raising the height, which does not help. The flag doubles the probe time
  instead while nothing has fitted. Strip-suite engine runs are reported as run (no
  layout); `results/strip-growprobe` reruns them with the flag, and every later packer
  strip run (print suites) uses it. It changes nothing once a first layout exists.
- `box_packer.py` first clamped the cube side at the longest item extent, which stopped
  the search on small instances (the longest extent is not a lower bound once items
  rotate). The clamp was removed before the box suite ran; only the volume bound
  remains.

## 6. Independent validation (`harness/evaluate.py`)

Every reported layout is re-checked from the exported transforms against the
normalised OBJs, independently of the solver that produced it:

- the transform must be a rotation (orthonormal, determinant 1, tolerance 1e-5);
- footprint bounds: `x ∈ [0, W]`, `y ∈ [0, L]`, `z ≥ 0`;
- every pair of items whose boxes overlap is tested with python-fcl's triangle-mesh
  BVH collision; a colliding pair counts as an overlap only when a vertex of one item
  lies deeper than the tolerance inside the other (signed distance, closed meshes
  only); zero-gap face contact is allowed, as in all three solvers;
- for non-colliding pairs, one vertex per connected component is tested for
  containment inside the other closed mesh (a whole item hidden inside another);
- the tolerance is `1e-5 ×` the layout's largest extent, because sparrow-3d and PreForm
  report single-precision transforms.

The height is the maximum Z of the transformed vertices. Strip density is
`Σ item volume / (W · L · height)`; box density is `Σ item volume / tight box volume`.
Item volumes come from the normalised meshes.

PreForm does not export meshes. Its scene reports each model's Euler orientation and
axis-aligned bounding box. `preform_run.py` finds the Euler convention for which the
rotated mesh's box extents match PreForm's boxes (all 12 conventions are scored and
the error is recorded), then sets the translation so the rotated mesh's minimum
corner equals PreForm's box minimum.

sparrow-3d's own feasibility flag is not used. Its runner exits with code 2 when
MeshCore's `isFeasible()` rejects the final layout, which happened in 19 of the first
42 strip runs although sparrow's separator reported every layout as collision-free.
Re-checked here, those layouts have no overlaps and the largest wall violation is
2e-6, which is single-precision rounding at the container wall. Such runs are evaluated
like any other, and `evaluated.csv` keeps the solver's exit code in `solver_exit`.

## 7. Follow-up experiments on packer

After the first results the questions were whether packer does better with a tuned
annealing temperature, with more cores, with more seeds, and with more time. All four
run after the original phases through `run_all.sh`; the order and every command are in
`results/COMMANDS.md`.

### 7.1 Annealing schedule

In v0.0.5 the schedule is fixed in `src/Packing.cpp`. Each phase lasts
`max(1000, 500·n)` proposals (`n` items), the temperature falls geometrically within
a phase, `T(p) = 0.5 · 0.002^p` for `p` from 0 to 1, and the next phase restarts from
the best partial layout. The cost of a proposal is the change in the number of
overlapping pairs plus a small pull towards one corner (at most `0.06/n`), so `T`
mostly decides how often a move that creates one more overlap is accepted: 13.5 % at
the start of a phase with `T = 0.5`.

`packer-tune/tunable.patch` makes the three numbers readable from the environment,
with the release values as defaults:

| Variable | Release value | Meaning |
|---|---|---|
| `PACKER_T0` | 0.5 | temperature at the start of each phase |
| `PACKER_T_END` | 0.001 | temperature at the end of each phase |
| `PACKER_PHASE_PER_ITEM` | 500 | phase length per item (minimum 1000 proposals) |

`docker/packer-tune.Dockerfile` builds it from `packer-tune/packer-v0.0.5.tar.gz`
(`git archive v0.0.5 CMakeLists.txt src`) with the release workflow's CMake settings
(Release, `-O3`, static libstdc++ and libgcc) on Ubuntu 26.04 with GCC 15.2, the
compiler of the release binary (see "Rebuild speed" below), and installs it as `packer` in
`bench-packer-tune:local` (version string `v0.0.5-tunable`). Nothing else changes.

The release harness interleaves many short runs, so its final height is a noisy
measure of the annealer. The screen therefore measures one thing directly: how often a
single packer run fits a hard target height within a time cap (`harness/probe_once.py`,
driven by `harness/tune_screen.py`).

- Instances: `STOYAN_2005_EX3` (25 items), `EGEBLAD_2009_MERGED3` (45),
  `LIU_2015_EX1` (36), `STOYAN_2004_EX4` (40), `LAMAS_2022_CHESS` (32 detailed meshes).
  At the release settings packer makes from about 2.6 (chess) to 56 (Stoyan 2005 Ex3)
  phases in 90 s, so phase length matters very differently per instance.
- Target: 1.02 × packer's best 10-minute height on that instance (from
  `results/strip/packer`). In the main runs, 80–120 s probes at that ratio fitted in
  17 of 45 attempts, which leaves room to see a change in either direction.
- Cap 90 s of local time per run (99 s on Kaggle, §7.5), gap `1e-5 × max(W, L)`, one
  run per physical core. All jobs of a round are shuffled once and dealt round-robin
  to the Kaggle notebooks, so every setting sees the same mix of machines.
- Round 1 (`results/tune/round1`, seeds 1–10): `release` (the release binary),
  `default` (tunable build, release values, a check that the rebuild performs like the
  release), then one change at a time: `T0` 0.15 / 1.5 / 5, `T_END` 0.01 / 0.0001,
  phase per item 100 / 2000 / 8000.
- Selection for round 2 (`tune_screen.py propose`): the score of a setting is its
  success rate averaged over the five instances (ties: shorter mean time to fit).
  Round 2 takes `default`, the combination of the best value of each knob, and the
  best single changes that beat `default`, four settings at most.
- Round 2 (`results/tune/round2`, seeds 101–120) reruns those with fresh seeds, so the
  final choice is not biased by the round that picked the candidates. The best score
  wins (`results/tune/selected.json`) and must beat `default`; otherwise the release
  schedule is kept.
- Round 3 (`results/tune/round3`, seeds 201–220) was added after round 2 had picked
  `T0 = 0.15`, the lowest value round 1 tried. It runs `T0` 0.03 / 0.06 / 0.1 / 0.15 /
  0.25 and `default`, to see whether the best value lies below the tested range. It
  finished after the later phases had started with 0.15, so it informs the findings
  only (`results/tune/round3-selected.json`).

Each cell below is fits / trials. A setting has 50 trials per round in round 1 and
100 in rounds 2 and 3, so one standard error of a score near 0.5 is about 0.07 in
round 1 and 0.05 in rounds 2 and 3.

| Round | Setting | Score | Merged3 | Chess | Liu | Stoyan04 Ex4 | Stoyan05 Ex3 | mean time to fit |
|---|---|---|---|---|---|---|---|---|
| 1 | `T0` 0.15 | **0.60** | 10/10 | 4/10 | 6/10 | 3/10 | 7/10 | 24 s |
| 1 | phase per item 100 | 0.48 | 10/10 | 1/10 | 6/10 | 2/10 | 5/10 | 35 s |
| 1 | `T_END` 0.0001 | 0.44 | 4/10 | 2/10 | 7/10 | 3/10 | 6/10 | 42 s |
| 1 | phase per item 8000 | 0.38 | 0/10 | 0/10 | 7/10 | 2/10 | 10/10 | 44 s |
| 1 | `release` | 0.32 | 2/10 | 4/10 | 6/10 | 3/10 | 1/10 | 46 s |
| 1 | phase per item 2000 | 0.32 | 0/10 | 4/10 | 9/10 | 0/10 | 3/10 | 48 s |
| 1 | `default` | 0.30 | 1/10 | 2/10 | 7/10 | 4/10 | 1/10 | 57 s |
| 1 | `T_END` 0.01 | 0.18 | 4/10 | 1/10 | 3/10 | 0/10 | 1/10 | 63 s |
| 1 | `T0` 1.5 | 0.08 | 0/10 | 4/10 | 0/10 | 0/10 | 0/10 | 34 s |
| 1 | `T0` 5 | 0.04 | 0/10 | 2/10 | 0/10 | 0/10 | 0/10 | 45 s |
| 2 | `T0` 0.15 | **0.56** | 19/20 | 2/20 | 18/20 | 4/20 | 13/20 | 31 s |
| 2 | `T0` 0.15, `T_END` 0.0001, phase 100 | 0.48 | 18/20 | 9/20 | 10/20 | 1/20 | 10/20 | 34 s |
| 2 | phase per item 100 | 0.45 | 15/20 | 1/20 | 12/20 | 8/20 | 9/20 | 39 s |
| 2 | `default` | 0.32 | 5/20 | 8/20 | 13/20 | 5/20 | 1/20 | 53 s |
| 3 | `T0` 0.25 | **0.59** | 20/20 | 4/20 | 13/20 | 6/20 | 16/20 | 32 s |
| 3 | `T0` 0.1 | 0.55 | 19/20 | 4/20 | 13/20 | 3/20 | 16/20 | 42 s |
| 3 | `T0` 0.15 | 0.53 | 19/20 | 5/20 | 15/20 | 0/20 | 14/20 | 34 s |
| 3 | `T0` 0.03 | 0.52 | 20/20 | 4/20 | 12/20 | 0/20 | 16/20 | 34 s |
| 3 | `T0` 0.06 | 0.52 | 18/20 | 6/20 | 13/20 | 1/20 | 14/20 | 34 s |
| 3 | `default` | 0.21 | 2/20 | 2/20 | 8/20 | 6/20 | 3/20 | 47 s |

What this shows:

- Lowering the starting temperature from 0.5 to anywhere between 0.03 and 0.25 more
  than doubles how often a single run reaches the target (0.52–0.60 against
  0.21–0.32), and the runs that succeed get there about a third sooner. Within
  0.03–0.25 the scores differ by less than one standard error, so the range is a
  plateau and 0.15 is as good a choice as any value in it. Raising the temperature
  (1.5, 5) almost stops packer from fitting at all.
- The gain is not uniform. Egeblad Merged3 and Stoyan 2005 Ex3 go from rarely to
  almost always fitting. Stoyan 2004 Ex4 and the chess set gain nothing, or lose. On
  Ex4, `T0` 0.03 and 0.15 fitted 0/20 in round 3 against 6/20 for `default`.
- `release` and `default` score the same within noise (0.32 and 0.30 in round 1),
  which confirms that the patch and the rebuild do not change the search. They only
  change its speed (see "Rebuild speed" below).
- Phase length and the end temperature have smaller effects in both directions, and
  combining the best value of each knob (round 2, second row) is worse than changing
  `T0` alone.

**Rebuild speed.** The release binary was built by GitHub Actions with GCC 15.2
(the compiler string embedded in `packer-linux`). A first rebuild with Ubuntu 24.04's
GCC 13.3 ran 27 % fewer iterations per second than the release on identical runs
(same seed, same steps), so the image now builds on Ubuntu 26.04 with the same GCC
15.2. That rebuild is still slower. `results/buildcheck` runs the release, the
tunable build and an unpatched rebuild (`--build-arg APPLY_PATCH=0`) one after
another on core 0, seed 7, 30 s, twice each. On Stoyan 2004 Ex4 they reach
97 k / 85 k / 85 k iterations on average, with ±10 % between repeats of the same
binary. So the patch costs nothing measurable. Any rebuild of the v0.0.5 source is
about 12 % slower than the published binary, probably because CMake fetches
tinyobjloader's moving `release` branch, which shifts code layout. This does not
affect the screen, which compares every setting on the same build with `default` as
the control. It does handicap the later tuned runs against the release binary by
about that much, so any gain they show is conservative.

The selected schedule is then used by every later packer phase (`packer-par4`,
`packer-tuned`, `packer-long`), passed as `--image tune --env …` to `run_suite.py`.
If the release schedule is kept, those phases run the release binary.

### 7.2 packer on four cores (`harness/parallel_strip.py`, solver `packer-par4`)

packer is single-threaded and sparrow-3d uses four worker threads. `parallel_strip.py`
gives packer four cores by running four packer processes at once inside one
four-core lane:

- each slot follows its own copy of the §3.1 schedule (its own `δ` and probe length),
  but all slots aim below the shared best height `best × (1 − δ_slot)`;
- the slots start with different steps, `δ = 0.05 × (0.5, 0.83, 1.17, 1.5)`, so at any
  time some aim further below the best than others;
- when a slot improves the best height, any still-running probe whose target is above
  the new best is stopped (`superseded` in `probes.csv`) and restarted lower;
- seeds are `seed·100000 + probe index`, counted over all slots.

Probe length and the remaining settings are as in the single-core runs. Strip suite
without the engine (15 instances), seeds 0–2, 600 s, lanes `0,2,4,6` and
`8,10,12,14` like sparrow-3d.

### 7.3 More seeds

The single-core 10-minute strip results (seeds 0–2) are extended with seeds 3 and 4
of the release binary. If a tuned schedule is selected, `packer-tuned` also runs seeds
0–4 with it; otherwise the release binary gets seeds 3–7. Engine excluded.

### 7.4 Sixty-minute runs (`results/strip-long`, solver `packer-long`)

Eight strip instances (Stoyan 2005 Ex3, Egeblad Merged3 and Merged5, Liu, Chess,
Stoyan 2004 Ex2, Ex4, Ex5), seeds 0–1, a 3600 s budget, the selected schedule
(`T0 = 0.15`), otherwise as in the 10-minute runs. The probe length is
`min(0.15 × budget, 120 s)`, which is 90 s in a 10-minute run but the 120 s cap in a
60-minute run, so the first ten minutes of a long run are not a 10-minute run. The
10-minute reference for the long runs is therefore `packer-tuned` (same schedule,
600 s, §7.3), and the trace gives the height reached by 10, 30 and 60 minutes.
sparrow-3d is not rerun for 60 minutes. The question is whether packer, given six
times longer, reaches what sparrow-3d reaches in 10.

### 7.5 Where the follow-up runs ran (Kaggle)

The schedule screen (all three rounds) and the 60-minute runs ran on Kaggle's free CPU
notebooks, to free the local machine for the four-core and extra-seed runs, which must
stay on the same hardware as the existing results. `kaggle/kaggle_bench.py` does
everything through the official `kaggle` CLI (2.2.5, API token in
`~/.kaggle/access_token`):

- **Bundle.** A private dataset `pechenko/packer-bench-bundle` holds the normalised
  strip instances (without the engine), `common.py`, `strip_packer.py`,
  `probe_once.py`, `parallel_strip.py`, both packer binaries, and glibc 2.41 (`ld-linux`,
  `libc`, `libm`) copied from `bench-runner:local`. Both binaries need glibc ≥ 2.38, so
  the notebook runs them through that loader (`ld-linux-x86-64.so.2 --library-path …`),
  the same C library as the local Debian trixie runner. Kaggle unpacks the uploaded
  tarball itself, so the runner copies the unpacked tree to `/tmp/bench`.
- **Notebooks.** Each plan (`kaggle/plans/<name>.json`, a shuffled job list) is split
  into shards. Each shard is a private script notebook
  `pechenko/packer-bench-<plan>-<shard>` generated from `kaggle/runner_template.py`,
  with internet off and its jobs embedded. Kaggle allows at most 5 batch CPU sessions
  at once, and extra shards are pushed as sessions finish.
- **Hardware.** Every session recorded `lscpu` (`results/kaggle/<plan>/hardware-*.json`):
  Intel Xeon @ 2.20 GHz, 2 cores × 2 threads, 4 logical CPUs. Like the local runs,
  jobs run one per physical core (2 lanes per session, pinned with
  `sched_setaffinity`).
- **Speed.** `kaggle_bench.py plan calibrate` runs the release binary and the tunable
  build on the five screen instances (seed 999, 40 s at the screen target) and compares
  iterations per second with the local 10-minute probes near the same target
  (`kaggle/local_iterations_per_s.json`). Kaggle was 0.91–1.03× as fast as a loaded
  local core in one session and 1.12–1.26× slower in another
  (`results/kaggle/calib/speed.json`), so Kaggle machines differ from session to
  session by about 20 %. The plans use a ratio of 1.1. Screen probes get 99 s instead
  of 90 s. The 60-minute runs get 3960 s, with probe lengths scaled the same way, and
  are reported in local-equivalent minutes (`speed_ratio` in each `job.json`).
- **Results.** `kaggle_bench.py fetch` downloads each notebook's `results.tar.gz` and
  lays the runs out exactly like local ones (`results/tune/round1/<setting>/<instance>/seed<k>`,
  `results/strip-long/packer-long/<instance>/seed<k>`). It adds `host: kaggle`, the
  notebook, the CPU, the speed ratio and the full job to each `job.json`, so
  `tune_screen.py propose/select`, `evaluate.py` and the report read them unchanged.
  The local queue waits for `results/tune/selected.json` and runs the screen itself if
  it has not arrived within 90 minutes of reaching that point.
