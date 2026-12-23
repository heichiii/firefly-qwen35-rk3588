#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p results
tag="soak-$(date +%s)"
echo "$tag"
bash scripts/sample-long.sh "$$" >"results/$tag.thermal" &
monitor=$!
trap 'kill "$monitor" 2>/dev/null || true' EXIT
for size in 256 128; do
  python3 scripts/compare.py --label "$tag-m$size" --length 3800 --output 128 --depth 2 --ub 2 --chunk "$size" --checkpoints 0 --warm 3 --reps 10
done
