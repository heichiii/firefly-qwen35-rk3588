#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p results
for cfg in "ar128 128 64 0 1" "ar512 512 128 0 1" "mtp1 512 128 1 1" "dual 512 128 1 2" "k2 512 128 2 2"; do
    read -r tag len out depth ub <<< "$cfg"
    python3 scripts/compare.py --label "$tag" --length "$len" --output "$out" --depth "$depth" --ub "$ub"
done
