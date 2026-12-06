#!/bin/bash
# The whole Kaggle grading job, resumable. Installed on the VM as /opt/og/code/run.sh. usage: run.sh gs://<bucket>
# Every stage writes into $W and is mirrored to the bucket, so a replacement VM (after a spot preemption or the
# 6-hour cap) pulls the checkpoint and carries on. The Kaggle token (/opt/og/kaggle_token, copied in with scp) is only
# needed for the download and is deleted as soon as the download finishes.
set -euo pipefail
B=$1; O=/opt/og; W=$O/work; C=$O/code; PY="$O/venv/bin/python -I"; NW=$(nproc)
mkdir -p $W; cd $W
log() { echo "$(date -u +%FT%TZ) $*" | tee -a $W/run.log; }
push() { gcloud storage cp -q "$@" $B/work/ >/dev/null 2>&1 || true; }
gcloud storage cp -q "$B/work/*" $W/ >/dev/null 2>&1 || true   # resume from the checkpoint, if any
log "start on $(hostname), $NW vCPU, $(cat $O/stockfish_version.txt 2>/dev/null)"

if [ ! -s moves.jsonl.gz ]; then
  log "download"
  mkdir -p $O/raw
  KAGGLE_API_TOKEN="$(cat $O/kaggle_token)" $O/venv/bin/kaggle datasets download kaggle/chess-text-gameplay -p $O/raw -q
  rm -f $O/kaggle_token
  ls -la $O/raw | tee -a run.log
  log "extract"
  Z=$(ls $O/raw/*.zip | head -1)
  $PY $C/extract.py "$Z" $W.tmp && mv $W.tmp/* $W/ && rmdir $W.tmp
  rm -rf $O/raw
  push moves.jsonl.gz games.jsonl.gz fens_all.txt extract_log.txt run.log
fi
rm -f $O/kaggle_token

# mirror the growing outputs every 3 minutes
( while true; do sleep 180; push eval14.jsonl difficulty.jsonl run.log; done ) &
SYNC=$!
trap 'kill $SYNC 2>/dev/null; push eval14.jsonl difficulty.jsonl run.log' EXIT

[ -s fens_a.txt ] || $PY $C/plan.py order-a moves.jsonl.gz fens_all.txt fens_a.txt | tee -a run.log
push fens_a.txt
log "eval14"
SF=/usr/games/stockfish $PY $C/grade.py eval14 fens_a.txt eval14.jsonl $NW 2>&1 | tee -a run.log
push eval14.jsonl
$PY $C/plan.py label moves.jsonl.gz eval14.jsonl graded_moves.jsonl.gz | tee -a run.log
push graded_moves.jsonl.gz
[ -s fens_b.txt ] || $PY $C/plan.py order-b moves.jsonl.gz eval14.jsonl fens_b.txt | tee -a run.log
push fens_b.txt
log "difficulty"
SF=/usr/games/stockfish $PY $C/grade.py difficulty fens_b.txt difficulty.jsonl eval14.jsonl $NW 2>&1 | tee -a run.log
push difficulty.jsonl
$PY $C/build_table.py difficulty.jsonl difficulty_table.csv | tee -a run.log
push difficulty_table.csv
log "ALL DONE"
push run.log
echo done > $W/DONE; push DONE
