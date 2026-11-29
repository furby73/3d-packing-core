# packer vs. other 3D irregular packing solvers

This folder compares packer v0.0.5 with three external solvers on public and
3D-printing workloads:

- **sparrow-3d** (KU Leuven, 2025–2026) — state-of-the-art heuristic for 3D irregular
  strip packing, on the ESICUP benchmark instances it was published with;
- **pack3d** (Michael Fogleman) — open-source simulated annealing that minimises the
  bounding box, the baseline used by the SIGGRAPH 2023 spectral-packing paper;
- **Formlabs PreForm** — the free industrial auto-packer for Fuse SLS printers, driven
  through PreFormServer's local API.

To improve packer from these results, start with `HANDOFF.md`: ranked problems with
code locations, and the commands to test a change against the stored baseline.

`METHODOLOGY.md` documents every decision: solver versions and the glue code around
them, instance normalisation, how packer was fitted to each objective, CPU placement,
budgets, seeds and the independent validation. `results/report/RESULTS.md` holds the
generated tables and plots; `FINDINGS.md` summarises what they mean.

## Layout

```
comparison/
  HANDOFF.md            where packer loses, where in src/, how to test a fix
  METHODOLOGY.md        how the comparison was run
  FINDINGS.md           conclusions, packer bugs found, caveats
  docker/               bench-runner (packer + pack3d), bench-sparrow, bench-packer-tune, and packer-src (builds this checkout's src/)
  packer-tune/          v0.0.5 source archive + patch exposing the annealing schedule (METHODOLOGY §7.1)
  run_all.sh            every phase after the sparrow-3d strip runs, in order
  kaggle/               Kaggle runner: plans, notebook template, pipeline.sh (screen rounds 1-2, 60-minute runs), round3.sh
  sparrow/              headless sparrow-3d runner (sparrow_cli.cpp) and CMake
  pack3d/               pack3d deadline/export wrapper (main.go)
  harness/              Python: prepare, packer searches (1 and 4 cores), schedule screen, PreForm client, suite runner, validation, A/B compare, report
  third_party/          pinned checkouts of sparrow-3d, MeshCore and pack3d (not committed)
  data/                 ESICUP checkout and normalised OBJs (not committed; regenerate)
  bin/                  packer v0.0.5 release binary (downloaded, SHA-256 checked)
  results/              raw run directories, evaluations and the report (PreForm scene.form files not committed)
```

Every run directory `results/<suite>/<solver>/<instance>/seed<k>/` contains
`job.json` (exact command, CPU lane, start/end, wall time, exit code), the solver's raw
output (`result.json`, `best_manifest.json` or `placements.json`), `trace.csv` (every
improvement with its timestamp), `stdout`/`stderr` logs, `summary.json` (harness
statistics; packer runs also have `probes.csv` with every packer invocation) and
`evaluation.json` (the independent check). Each suite has `run.log`,
`environment-*.json` (machine, Docker, image IDs, binary and harness hashes) and
`evaluated.csv`.

Runs that ran on Kaggle (`results/tune/round*`, `results/strip-long`) have the same
layout. Their `job.json` adds `host: kaggle`, the notebook, the CPU model and the speed
ratio used to scale their budget. Notebook logs and `lscpu` output are in
`results/kaggle/<plan>/`.

## Reproduce

Requirements: Docker (Linux containers), Python 3.12, Go 1.22+, Git, and for PreForm a
Windows or macOS host. Everything below runs from this folder.

```sh
# sources and data
git clone https://github.com/JonasTollenaere/sparrow-3d.git third_party/sparrow-3d      # bf9babf
git clone --branch v0.1.5 https://github.com/JonasTollenaere/MeshCore.git third_party/MeshCore
git clone https://github.com/fogleman/pack3d.git third_party/pack3d                        # 4c6f72b
printf 'module github.com/fogleman/pack3d\n\ngo 1.22\n' > third_party/pack3d/go.mod
(cd third_party/pack3d && go mod tidy) && (cd pack3d && go mod tidy)
git clone --filter=blob:none --sparse https://github.com/ESICUP/datasets.git data/esicup
(cd data/esicup && git sparse-checkout set 3d_irregular)                                    # 154a8f0
curl -L -o bin/packer-linux https://github.com/furby73/3d-packing-core/releases/download/v0.0.5/packer-linux
S=https://raw.githubusercontent.com/Peczenko/3d-packing-backend/d6362331d77b0c268465f9e29f8a35daf8fdeb0e/infra/src/main/resources/samples
mkdir -p third_party/samples && for f in horse spot stanford-bunny; do curl -L -o third_party/samples/$f.obj $S/$f.obj; done

# images
docker build -f docker/sparrow.Dockerfile -t bench-sparrow:local .
docker build -f docker/runner.Dockerfile -t bench-runner:local .
docker build -f docker/packer-tune.Dockerfile -t bench-packer-tune:local .

# python
python -m venv .venv && .venv/Scripts/python -m pip install numpy==2.3.5 trimesh==4.8.3 python-fcl==0.7.0.11 rtree==1.4.1 scipy matplotlib
.venv/Scripts/python harness/prepare.py

# PreForm (Windows): download PreFormServer 3.65.1 and start it
#   https://downloads.formlabs.com/PreFormServer/Release/3.65.1/PreForm_Server_win_3.65.1_release_releaser_672_140371.zip
#   PreFormServer.exe --port 44388
```

The suite commands that produced `results/` are listed in `results/COMMANDS.md`.
