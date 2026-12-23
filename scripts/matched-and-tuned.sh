#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p results
# Run only once the untuned sweep has finished and the board is idle.
v012/bin/open_rknpu2_lm_infer -m "$HOME/models/community" tune --batches 1,2,4,128 --report results/tune.json >results/tune.log 2>&1
for cfg in "tuned-ar 0 1" "tuned-dual 1 2" "tuned-k2 2 2" "tuned-k3 3 2"; do
    read -r tag depth ub <<< "$cfg"
    python3 scripts/compare.py --label "$tag" --ub "$ub" --depth "$depth"
done
bash scripts/matched-only.sh
