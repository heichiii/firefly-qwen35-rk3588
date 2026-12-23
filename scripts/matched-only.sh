#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p results
for spec in "128 64" "512 128" "3800 128"; do
    read -r len out <<< "$spec"
    LD_LIBRARY_PATH=. ./baseline-matched "$HOME/models/qwen3.5-4b_w8a8_rk3588.rkllm" bench "$len" "$out" 4 "fixtures/ids-$len.txt" > "results/matched-w8-$len.log" 2>&1
done
