#!/bin/bash
# The confirmation's main run, as pre-registered (../preregistration.md). All six cells run at the same time.
# usage: run_main.sh <work_dir>      env: ENV_FILE (provider keys, read by run.sh only), PY (Python with the SDKs)
#   <work_dir>/runs is the spend ledger (smoke tests and the dry run are already in it); main runs go to
#   <work_dir>/runs/main/<cell>, logs to <work_dir>/logs. Every runner shares the USD 450 cap through the ledger.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
RAW="$HERE/../raw"; PILOT="$HERE/../../within-position-pilot/raw"
W=$1; mkdir -p "$W/runs/main" "$W/logs" "$W/plan"
CAP=450; RESERVE=3
export GEMINI_MODEL=gemini-3.8-flash GEMINI_PRICE_IN=0.75 GEMINI_PRICE_OUT=3.75

"${PY:-python3}" "$HERE/plan.py" phase1 "$PILOT/positions.jsonl.gz" "$PILOT/difficulty.jsonl.gz" "$W/plan/phase1.jsonl"
gunzip -c "$RAW/positions_natural.jsonl.gz" > "$W/plan/natural.jsonl"

run() {  # run <setting> <positions> <cell dir> <budget> <workers>
  "$HERE/run.sh" "$1" "$2" "$W/runs/main/$3" --k 8 --workers "$5" --budget-usd "$4" \
    --cap-usd $CAP --ledger-root "$W/runs" --reserve-usd $RESERVE --tag main >> "$W/logs/main-$3.log" 2>&1 || echo "exit $? ($3)" >> "$W/logs/main-$3.log"
}
hard() {  # hard <setting> <budget> <workers>: phase 1 (the pilot's positions), then phase 2 (extra positions the budget buys)
  run "$1" "$W/plan/phase1.jsonl" "hard-$1" "$2" "$3"
  "${PY:-python3}" "$HERE/plan.py" phase2 "$W/plan/phase1.jsonl" "$RAW/positions_hard_extra.jsonl.gz" "$W/runs/main/hard-$1" "$2" \
    "$W/plan/phase2-$1.jsonl" >> "$W/logs/main-hard-$1.log" 2>&1
  run "$1" "$W/plan/phase2-$1.jsonl" "hard-$1" "$2" "$3"
}
hard opus-medium 174 16 &
hard sonnet-high 106 16 &
hard gemini-medium 77 24 &
hard sonnet-low 66 16 &
run haiku-medium "$W/plan/natural.jsonl" natural-haiku-medium 9.5 16 &
run luna-medium "$W/plan/natural.jsonl" natural-luna-medium 5.5 16 &
wait
echo "main run finished $(date -u +%FT%TZ)" >> "$W/logs/main-done.log"
