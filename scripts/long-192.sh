#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p results
tag="bucket192-$(date +%s)"
echo "$tag"
bash scripts/sample-long.sh "$$" >"results/$tag.thermal" &
monitor=$!
trap 'kill "$monitor" 2>/dev/null || true' EXIT
v012/bin/open_rknpu2_lm_infer -m "$HOME/models/community" tune --ubatch-size 192 --batches 192 --report "results/$tag-tune.json" >"results/$tag-tune.log" 2>&1
python3 scripts/compare.py --label "$tag" --length 3800 --output 128 --depth 2 --ub 2 --chunk 192 --checkpoints 0 --warm 3 --reps 10
