#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p results
tag="long-$(date +%s)"
echo "$tag"
sh scripts/sample-board.sh > "results/$tag.telemetry" &
monitor=$!
bash scripts/sample-long.sh "$$" >"results/$tag.thermal" &
thermal=$!
trap 'kill "$monitor" "$thermal" 2>/dev/null || true' EXIT
v012/bin/open_rknpu2_lm_infer -m "$HOME/models/community" tune --ubatch-size 256 --batches 256 --report "results/$tag-tune.json" >"results/$tag-tune.log" 2>&1
i=0
for size in 128 256 256 128; do
    python3 scripts/compare.py --label "$tag-$i-m$size" --length 3800 --output 128 --depth 2 --ub 2 --chunk "$size" --checkpoints 0 --warm 1 --reps 3
    i=$((i+1))
done
