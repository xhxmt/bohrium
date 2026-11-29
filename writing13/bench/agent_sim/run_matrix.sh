#!/usr/bin/env bash
# usage: ./run_matrix.sh MODEL REPS PARALLEL [conditions...]
set -u
MODEL=${1:-deepseek-v4.1-flash}; REPS=${2:-3}; PAR=${3:-6}; shift 3 || true
CONDS=${*:-"skill base"}
cd "$(dirname "$0")"
: "${DEEPSEEK_API_KEY:?set DEEPSEEK_API_KEY}"; : "${DEEPSEEK_BASE_URL:=https://api.deepseek.com}"; export DEEPSEEK_API_KEY DEEPSEEK_BASE_URL
export DEEPSEEK_MODEL=$MODEL
export SIM_IMAGE=${SIM_IMAGE:-writing13-sim:latest}
TAG=$(date +%m%d-%H%M)-$MODEL
mkdir -p runs/$TAG
for c in cases/${CASE_GLOB:-*}/; do c=$(basename $c); for cond in $CONDS; do for r in $(seq 1 $REPS); do
  echo "$c $cond $r"; done; done; done |
xargs -P "$PAR" -L 1 bash -c 'python3 harness.py --case cases/$0 --condition $1 --model '"$MODEL"' --out runs/'"$TAG"'/$0/$1-r$2 > /dev/null 2> runs/'"$TAG"'/$0-$1-r$2.err; echo "done $0 $1 r$2 rc=$?"'
python3 check.py runs/$TAG | tee runs/$TAG/report.txt
