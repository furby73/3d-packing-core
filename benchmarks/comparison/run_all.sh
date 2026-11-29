#!/usr/bin/env bash
set -u
export PYTHONIOENCODING=utf-8
echo $$ > /d/tmp/run_all.pid
cd "$(dirname "$0")"
PY=.venv/Scripts/python
STRIP=$(cat /d/tmp/strip-names.txt)
STRIP15=$(for n in $STRIP; do [ "$n" != LAMAS_2022_ENGINE ] && printf '%s ' "$n"; done)
PRINT="FUSE_CHESS_2SETS FUSE_CHESS_6SETS FUSE_FIGURINES FUSEX1_ENGINE"
BOX="STOYAN_2005_EX3 EGEBLAD_2009_MERGED1 EGEBLAD_2009_MERGED3 LIU_2015_EX1 LAMAS_2022_CHESS STOYAN_2004_EX2 STOYAN_2004_EX4 FUSE_FIGURINES"
LONG="STOYAN_2005_EX3 EGEBLAD_2009_MERGED3 EGEBLAD_2009_MERGED5 LIU_2015_EX1 LAMAS_2022_CHESS STOYAN_2004_EX2 STOYAN_2004_EX4 STOYAN_2004_EX5"
ANNEAL="--algorithm anneal --probe-fraction 0.15 --max-probe 120"
LANES8="0 2 4 6 8 10 12 14"
stamp() { echo "$(date -Iseconds) $*"; }

until grep -q "done sparrow" results/strip/run.log 2>/dev/null; do sleep 30; done

stamp "phase P: packer print suites + engine rerun"
$PY harness/run_suite.py print-gap0 --solver packer --instances $PRINT --seeds 0 1 2 --budget 600 --lanes 2 4 6 --gap-rel 1e-5 --extra="$ANNEAL --grow-probe-until-fit" &
$PY harness/run_suite.py print-gap2 --solver packer --instances $PRINT --seeds 0 1 2 --budget 600 --lanes 8 10 12 --extra="$ANNEAL --grow-probe-until-fit --gap 2" &
$PY harness/run_suite.py strip-growprobe --solver packer --instances LAMAS_2022_ENGINE --seeds 0 1 2 --budget 600 --lanes 14 --gap-rel 1e-5 --extra="$ANNEAL --grow-probe-until-fit" &
wait

stamp "phase S2: sparrow print suite"
$PY harness/run_suite.py print-gap0 --solver sparrow --instances $PRINT --seeds 0 1 2 --budget 600 --workers 4 --lanes 0,2,4,6 8,10,12,14

stamp "phase B: box suite"
$PY harness/run_suite.py box --solver packer-box --instances $BOX --seeds 0 1 2 --budget 600 --lanes 0 2 4 6 --gap-rel 1e-5 --extra="--probe-fraction 0.15 --max-probe 120" &
$PY harness/run_suite.py box --solver pack3d --instances $BOX --seeds 0 1 2 --budget 600 --lanes 8 10 12 14 &
wait

stamp "phase X1: release seeds 3-4"
$PY harness/run_suite.py strip --solver packer --instances $STRIP15 --seeds 3 4 --budget 600 --lanes $LANES8 --gap-rel 1e-5 --extra="$ANNEAL"

stamp "waiting up to 90 min for the schedule selected on Kaggle"
for i in $(seq 1 180); do [ -f results/tune/selected.json ] && break; sleep 30; done
if [ ! -f results/tune/selected.json ]; then
  stamp "phase T1 (local fallback): annealing schedule screen, round 1"
  $PY harness/tune_screen.py run tune/round1 --seeds 1 2 3 4 5 6 7 8 9 10 --lanes $LANES8
  $PY harness/tune_screen.py propose tune/round1 --output results/tune/round2-configs.json --count 4
  N=$($PY -c "import json; print(len(json.load(open('results/tune/round2-configs.json'))))")
  if [ "$N" -gt 1 ]; then
    stamp "phase T2 (local fallback): round 2 with fresh seeds"
    $PY harness/tune_screen.py run tune/round2 --configs-file results/tune/round2-configs.json --seeds $(seq 101 120) --lanes $LANES8
    $PY harness/tune_screen.py select tune/round2 --output results/tune/selected.json
  else
    echo '{"selected": "default", "env": null, "note": "round 1 found no schedule better than the built-in one"}' > results/tune/selected.json
  fi
fi
TUNED=$($PY -c "import json; d = json.load(open('results/tune/selected.json')); print(' '.join(f'{k}={v:g}' for k, v in d['env'].items()) if d['selected'] != 'default' else '')")
TUNE_ARGS=""
[ -n "$TUNED" ] && TUNE_ARGS="--image tune --env $TUNED"
stamp "selected schedule: ${TUNED:-built-in (release binary)}"

stamp "phase PAR: packer on 4 cores, strip suite"
$PY harness/run_suite.py strip --solver packer-par4 --instances $STRIP15 --seeds 0 1 2 --budget 600 --workers 4 --lanes 0,2,4,6 8,10,12,14 --gap-rel 1e-5 $TUNE_ARGS --extra="$ANNEAL"

if [ -n "$TUNED" ]; then
  stamp "phase X2: tuned single core seeds 0-4"
  $PY harness/run_suite.py strip --solver packer-tuned --instances $STRIP15 --seeds 0 1 2 3 4 --budget 600 --lanes $LANES8 --gap-rel 1e-5 $TUNE_ARGS --extra="$ANNEAL"
else
  stamp "phase X2: release seeds 5-7"
  $PY harness/run_suite.py strip --solver packer --instances $STRIP15 --seeds 5 6 7 --budget 600 --lanes $LANES8 --gap-rel 1e-5 --extra="$ANNEAL"
fi

stamp "phase C: packer constructive strip"
$PY harness/run_suite.py strip --solver packer-constructive --instances $STRIP --seeds 0 1 2 --budget 600 --lanes $LANES8 --gap-rel 1e-5 --extra="--algorithm constructive --probe-fraction 0.15 --max-probe 120"
if [ ! -f results/strip-long/KAGGLE_DONE ]; then
  stamp "phase L (local fallback): packer 60 min"
  $PY harness/run_suite.py strip-long --solver packer-long --instances $LONG --seeds 0 1 --budget 3600 --lanes $LANES8 --gap-rel 1e-5 $TUNE_ARGS --extra="$ANNEAL"
fi
stamp "all phases done"
