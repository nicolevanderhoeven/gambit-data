#!/bin/bash
# runs after run.sh: depth-20 label check, analysis, packing; mirrors everything to the bucket
set -uo pipefail
B=$1; O=/opt/og; W=$O/work; C=$O/code; PY="$O/venv/bin/python -I"; NW=$(nproc)
cd $W
until [ -f DONE ]; do sleep 20; done
log() { echo "$(date -u +%FT%TZ) $*" | tee -a $W/after.log; }
push() { gcloud storage cp -q "$@" $B/work/ >/dev/null 2>&1 || true; }
log "deep check"
[ -s fens_deep.txt ] || $PY $C/plan.py order-deep graded_moves.jsonl.gz 8000 fens_deep.txt moves_deep.txt | tee -a after.log
SF=/usr/games/stockfish DEEP_DEPTH=20 $PY $C/grade.py deep fens_deep.txt deep.jsonl $NW 2>&1 | tail -3 | tee -a after.log
push fens_deep.txt moves_deep.txt deep.jsonl
mkdir -p res
$O/venv/bin/python $C/deepcheck.py graded_moves.jsonl.gz moves_deep.txt deep.jsonl res/label_check_depth20.md | tee -a after.log
log "analysis"
$O/venv/bin/python $C/analysis.py graded_moves.jsonl.gz difficulty_table.csv $C/og_run_overall.csv res 200 > res/analysis_log.txt 2>&1; tail -3 res/analysis_log.txt | tee -a after.log
log "pack"
$O/venv/bin/python $C/pack.py graded_moves.jsonl.gz eval14.jsonl difficulty_table.csv res 2>&1 | tee -a after.log
gcloud storage cp -q -r res $B/work/ >/dev/null 2>&1 || true
log "AFTER DONE"; push after.log
echo done > AFTER_DONE; push AFTER_DONE
