#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p results
python3 scripts/long-retrieval.py
sha256sum results/long-retrieval-inputs.json
tag="retrieval-$(date +%s)"
echo "$tag"
for size in 128 256; do
  python3 scripts/compare.py --label "$tag-m$size" --length 3800 --output 64 --depth 2 --ub 2 --chunk "$size" --checkpoints 0 --warm 0 --reps 1 --long-retrieval
done
