#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/.."
PY=.venv/Scripts/python
KB="$PY kaggle/kaggle_bench.py"
stamp() { echo "$(date -Iseconds) $*"; }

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

stamp "waiting for the 60-minute runs to finish"
until [ -f results/strip-long/KAGGLE_DONE ]; do sleep 60; done
stamp "round 3: starting temperature below and around 0.15"
$KB plan round3 r3 --ratio 1.1 --configs results/tune/round3-configs.json
push_all r3 5
wait_done r3 5
$KB fetch r3 --shards 5
$PY harness/tune_screen.py select tune/round3 --output results/tune/round3-selected.json
stamp "round 3 done"
