# Benchmarks

Runs `anneal` and `constructive` on the same cases, seeds and time budgets (bin-count
objective) and checks every output independently.

## Models

Bunny (three resolutions), dragon, Happy Buddha and drill from the
[Stanford 3D Scanning Repository](https://graphics.stanford.edu/data/3Dscanrep/) (research use
with attribution; commercial use needs their permission). Spot from
[Keenan Crane's repository](https://www.cs.cmu.edu/~kmcrane/Projects/ModelRepository/) (CC0).

`download_models.py` checks archive hashes, drops unused vertices, moves the minimum corner
to the origin and scales the longest side to 1, so a gap of 0.02 is 2% of a model's size.
Nothing is repaired or simplified. Some Stanford scans are open or nonmanifold, so their
results are not certified packings of printable solids. Downloads go to `data/` (not in Git).

## Run

```sh
python3 -m venv build/bench-venv
build/bench-venv/bin/pip install -r benchmarks/requirements.txt
build/bench-venv/bin/python benchmarks/download_models.py
build/bench-venv/bin/python benchmarks/test_verify.py
build/bench-venv/bin/python benchmarks/run.py --seconds 5 --output benchmarks/results/main-5s
build/bench-venv/bin/python benchmarks/report.py benchmarks/results/main-5s
```

`run.py` options: `--only` cases from `cases.json`, `--seeds` (default 0–9), `--cpu` to pin
(default 2), `--binary`. The output directory must be new. Runs are sequential on one CPU;
the budget is wall-clock, so the same seed does not reproduce bit for bit.
`report.py` writes `benchmarks/report/` (not in Git).

## Verification

`verify.py` checks rigid transforms, bounds and every same-container pair with FCL triangle
distance, plus one point per closed component for containment (trimesh ray casting).
`test_verify.py` tests it on separated, too-close, intersecting, nested and out-of-bounds boxes.
