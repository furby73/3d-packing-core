#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/.."
PY=.venv/Scripts/python
KB="$PY kaggle/kaggle_bench.py"
stamp() { echo "$(date -Iseconds) $*"; }
R1_PUSH_LOG=${R1_PUSH_LOG:?set to the output log of "kaggle_bench.py push r1 --shards 8", which pushes shards 5-7 as slots free}

wait_done() {
  local name=$1 shards=$2
  while true; do
    local busy=0
    for s in $(seq 0 $((shards - 1))); do
      st=$(.venv/Scripts/kaggle kernels status "pechenko/packer-bench-$name-$s" 2>&1)
      case "$st" in *COMPLETE*|*ERROR*|*CANCEL*) ;; *) busy=1 ;; esac
    done
    [ $busy = 0 ] && break
    sleep 60
  done
  for s in $(seq 0 $((shards - 1))); do stamp "$(.venv/Scripts/kaggle kernels status "pechenko/packer-bench-$name-$s" 2>&1)"; done
}

push_all() {
  local name=$1 shards=$2
  for s in $(seq 0 $((shards - 1))); do
    until out=$($KB push "$name" --shards "$shards" --only "$s" 2>&1); echo "$out" | grep -q "successfully pushed"; do sleep 60; done
    stamp "$out"
  done
}

stamp "waiting for round 1 (8 notebooks)"
until grep -c "successfully pushed" "$R1_PUSH_LOG" 2>/dev/null | grep -q 3; do sleep 60; done
wait_done r1 8
$KB fetch r1 --shards 8
$PY harness/tune_screen.py propose tune/round1 --output results/tune/round2-configs.json --count 4
N=$($PY -c "import json; print(len(json.load(open('results/tune/round2-configs.json'))))")
if [ "$N" -gt 1 ]; then
  stamp "round 2: $N settings"
  $KB plan round2 r2 --ratio 1.1 --configs results/tune/round2-configs.json
  push_all r2 5
  wait_done r2 5
  $KB fetch r2 --shards 5
  $PY harness/tune_screen.py select tune/round2 --output results/tune/selected.json
else
  echo '{"selected": "default", "env": null, "note": "round 1 found no schedule better than the built-in one"}' > results/tune/selected.json
fi
stamp "selected: $(cat results/tune/selected.json | head -c 300)"

stamp "60-minute runs"
$KB plan long long --ratio 1.1 --selected results/tune/selected.json
push_all long 5
wait_done long 5
$KB fetch long --shards 5
touch results/strip-long/KAGGLE_DONE
stamp "kaggle pipeline done"
