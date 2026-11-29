# Commands that produced these results

All commands run from `benchmarks/comparison` on the Windows host (Git Bash), with
`.venv` created as in `README.md`. `STRIP` is the 16 ESICUP instance names:

```sh
STRIP="STOYAN_2005_EX1 STOYAN_2005_EX2 STOYAN_2005_EX3 EGEBLAD_2009_MERGED1 EGEBLAD_2009_MERGED2 EGEBLAD_2009_MERGED3 EGEBLAD_2009_MERGED4 EGEBLAD_2009_MERGED5 LIU_2015_EX1 LAMAS_2022_CHESS LAMAS_2022_ENGINE STOYAN_2004_EX1 STOYAN_2004_EX2 STOYAN_2004_EX3 STOYAN_2004_EX4 STOYAN_2004_EX5"
PRINT="FUSE_CHESS_2SETS FUSE_CHESS_6SETS FUSE_FIGURINES FUSEX1_ENGINE"
SINGLE="--lanes 2 4 6 8 10 12 14"
QUAD="--lanes 0,2,4,6 8,10,12,14"
```

## Calibration of packer's height search (2026-11-28, 17:35–17:50)

Six suites in parallel, one lane each, seed 7, 300 s:

```sh
i=0; for alg in anneal constructive; do for pf in 0.02 0.05 0.15; do
  .venv/Scripts/python harness/run_suite.py "calib/${alg}-pf${pf}" --solver packer \
    --instances LIU_2015_EX1 EGEBLAD_2009_MERGED3 STOYAN_2004_EX4 --seeds 7 --budget 300 \
    --lanes $((2 + 2*i)) --gap-rel 1e-5 --extra="--algorithm $alg --probe-fraction $pf" &
  i=$((i+1)); done; done; wait
```

A first attempt at gap 0 was discarded: packer aborted almost every probe on
`STOYAN_2004_EX4` with `Internal error: output violates mesh clearance`
(see `FINDINGS.md`).

## packer at gap 0 (crash frequency)

```sh
.venv/Scripts/python harness/run_suite.py findings-gap0 --solver packer --instances $STRIP --seeds 0 \
  --budget 120 $SINGLE --extra="--probe-fraction 0.15 --max-probe 120"
```

## PreForm, print suite

```sh
.venv/Scripts/python harness/run_suite.py print-gap0 --solver preform --instances $PRINT --seeds 0 1 2 --budget 0 --lanes host --extra="--spacing 0"
.venv/Scripts/python harness/run_suite.py print-gap2 --solver preform --instances $PRINT --seeds 0 1 2 --budget 0 --lanes host --extra="--spacing 2"
```

## Strip suite, packer anneal (2026-11-28, 17:57–19:17)

Ran on six lanes (`4 … 14`) because PreForm was still running on the host; cores 0–1
were left to it.

```sh
.venv/Scripts/python harness/run_suite.py strip --solver packer --instances $STRIP --seeds 0 1 2 --budget 600 \
  --lanes 4 6 8 10 12 14 --gap-rel 1e-5 --extra="--algorithm anneal --probe-fraction 0.15 --max-probe 120"
```

## Strip suite, sparrow-3d (from 19:18)

```sh
.venv/Scripts/python harness/run_suite.py strip --solver sparrow --instances $STRIP --seeds 0 1 2 --budget 600 --workers 4 $QUAD
```

## Everything after that

`run_all.sh` (in this folder, started 22:10 while sparrow-3d was still running) runs
every remaining phase back to back, each command written out in the script:

| Phase | What | Lanes |
|---|---|---|
| P | packer on `print-gap0`, `print-gap2` and the engine rerun (`strip-growprobe`), side by side, all with `--grow-probe-until-fit` | `2 4 6` / `8 10 12` / `14` |
| S2 | sparrow-3d on `print-gap0` | `0,2,4,6` `8,10,12,14` |
| B | box suite: `packer-box` and `pack3d` side by side | `0 2 4 6` / `8 10 12 14` |
| T1 | annealing schedule screen, round 1 (`harness/tune_screen.py run tune/round1`, then `propose`) | `0 2 … 14` |
| T2 | round 2 with fresh seeds (`run tune/round2`, then `select`) | `0 2 … 14` |
| PAR | `packer-par4` on the strip suite without the engine, seeds 0–2 | `0,2,4,6` `8,10,12,14` |
| X | release `packer` seeds 3–4, and `packer-tuned` seeds 0–4 if a schedule was selected (else release seeds 3–7) | `0 2 … 14` |
| L | `packer-long`, 3600 s, 8 instances, seeds 0–1 (`results/strip-long`) | `0 2 … 14` |
| C | `packer-constructive` on the strip suite | `0 2 … 14` |

It replaced an earlier `run_remaining.sh` (phases P, S2, B, C only) that was stopped
before it started anything. The tunable packer image is built with

```sh
docker build -f docker/packer-tune.Dockerfile -t bench-packer-tune:local .
```

(SHA-256 of the built binary: `dfcc8338…d3d1bc`).

### Incident: three queues at once (22:41–23:32), rerun from 23:34

Stopping the background shells that had started `run_remaining.sh` and the first
`run_all.sh` did not stop the scripts themselves. When the sparrow-3d strip
suite finished at 22:41, three queues (`run_remaining.sh` and two `run_all.sh`) began
phase P together on the same lanes, then phase S2. Each core ran up to three jobs at
once, and the copies deleted and rewrote each other's run folders (several
`exit=1`, and one logging crash on a localised Windows error message). The processes
were killed by hand at 23:32 (`taskkill /T` on the three script PIDs,
`docker kill` on the leftover sparrow containers).

Everything from those 51 minutes was moved, not deleted, to
`results/_invalid-triple-run/` (`print-gap0/packer`, `print-gap0/sparrow`,
`print-gap2/packer`, `strip-growprobe`, their `environment-*.json`, the full
`run.log` of both print suites as `run.log.full`, and the queue log `run_all.log`).
The PreForm results in `print-gap0`/`print-gap2` are untouched, and their `run.log` keeps
only the PreForm lines. Nothing before 22:41 was affected: calibration, findings-gap0,
PreForm, and the packer and sparrow-3d strip suites. The core-0 build check
(`results/buildcheck`, 22:58–23:05) ran while the machine was overloaded. Its
comparison between builds still holds because each repeat ran under the same load,
but its absolute iteration rates are low.

A single `run_all.sh` was started at 23:34 with `PYTHONIOENCODING=utf-8` (and UTF-8
`run.log` writes in `run_suite.py` and `tune_screen.py`). It writes its PID to
`/d/tmp/run_all.pid` so it can be stopped with `taskkill /PID <pid> /T /F`. It reruns
phase P from scratch.

## Kaggle (schedule screen and 60-minute runs)

Set up on 2026-11-28 around 22:20. `run_all.sh` was restarted at 22:25 so that it waits
for `results/tune/selected.json` and only runs the screen and the long runs locally as
a fallback (phases T1/T2/L in the table above).

```sh
.venv/Scripts/pip install kaggle six                     # CLI 2.2.5, token in ~/.kaggle/access_token
# bundle: strip instances without the engine, harness, both binaries, glibc 2.41 from bench-runner
cd D:/tmp/kaggle/dataset && kaggle datasets create -p .   # pechenko/packer-bench-bundle (private)
kaggle datasets version -p . -m "tunable build with GCC 15.2"
.venv/Scripts/python kaggle/kaggle_bench.py plan calibrate calib
.venv/Scripts/python kaggle/kaggle_bench.py push calib --shards 1
.venv/Scripts/python kaggle/kaggle_bench.py fetch calib --shards 1      # writes results/kaggle/calib/speed.json
.venv/Scripts/python kaggle/kaggle_bench.py plan round1 r1 --ratio 1.1
.venv/Scripts/python kaggle/kaggle_bench.py push r1 --shards 8           # 5 run at once; 5-7 pushed as slots free
./kaggle/pipeline.sh    # waits for r1, fetch, propose, round 2 (r2), select, then the long runs (long)
```

Round 2 selected `PACKER_T0=0.15` (00:47 on 2026-11-29), the lowest starting temperature
round 1 had tried. Because the best value sat at the edge of the range, a third round was added
afterwards. It checks lower values (0.03, 0.06, 0.1), repeats 0.15 and 0.25, and includes the
built-in schedule, with fresh seeds 201–220. It starts on Kaggle once the 60-minute runs have
freed the sessions:

```sh
./kaggle/round3.sh      # plan round3 r3 --configs results/tune/round3-configs.json, push, fetch,
                        # tune_screen.py select tune/round3 --output results/tune/round3-selected.json
```

It came too late to change the setting used by the local `packer-par4` and `packer-tuned`
runs and by the Kaggle 60-minute runs, which all use 0.15.

## Evaluation and report (2026-11-29, from 09:30)

The six evaluations ran in parallel once the queue had finished, so they did not
compete with timed runs. Each run's check is cached in its `evaluation.json`.

```sh
.venv/Scripts/python harness/evaluate.py results/strip
.venv/Scripts/python harness/evaluate.py results/strip-growprobe
.venv/Scripts/python harness/evaluate.py results/strip-long
.venv/Scripts/python harness/evaluate.py results/print-gap0
.venv/Scripts/python harness/evaluate.py results/print-gap2 --gap 2
.venv/Scripts/python harness/evaluate.py results/box --mode box
.venv/Scripts/python harness/render.py strip --solvers packer packer-par4 sparrow --include strip-long/packer-long
.venv/Scripts/python harness/render.py print-gap0 --solvers packer sparrow preform
.venv/Scripts/python harness/render.py print-gap2 --solvers packer preform
.venv/Scripts/python harness/render.py box --mode box --solvers packer-box pack3d
.venv/Scripts/python harness/report.py                   # results/report/RESULTS.md and charts
```

`render.py` draws each solver's best valid seed (`--include` adds the best 60-minute run
from another suite), with meshes simplified to at most 6,000 triangles for display only.
The chart colours are the reference categorical palette of the dataviz guidelines,
fixed per solver and checked for colour-blind separation in the order the bars appear.

## After the campaign (2026-11-29, from 11:00)

Changes made for the handoff (`HANDOFF.md`). None of them changes a stored result.

- `harness/prepare.py` takes the backend's sample models from `--samples`
  (default `third_party/samples`, download in `README.md`) instead of a fixed local path.
- `harness/tune_screen.py` gained `run --image` (run every configuration on another
  image) and `table` (write `screen.csv` and print the ranking without selecting).
- `harness/compare.py` prints an A/B table of two `suite/solver` pairs from their
  `evaluated.csv`.
- `docker/packer-src.Dockerfile` builds packer from the checkout's `src/` (context: the
  repository root; its own `.dockerignore` sends only `CMakeLists.txt`,
  `CMakePresets.json` and `src/`). Checked with a 30 s run of `STOYAN_2005_EX1`
  through `run_suite.py --image bench-packer-dev:local` and `evaluate.py` (valid,
  height 18.79). That scratch suite was then deleted.
