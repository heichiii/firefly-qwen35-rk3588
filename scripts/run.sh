#!/bin/sh
set -eu
cd "$(dirname "$0")"
export LD_LIBRARY_PATH="$PWD"
mode=${1:?smoke or bench}
sample() {
  while true; do
    printf '%s ' "$(date -Ins)"
    sudo -n cat /sys/kernel/debug/rknpu/load | tr '\n' ' '
    for f in /sys/class/devfreq/fdab0000.npu/cur_freq /sys/class/devfreq/dmc/cur_freq /sys/devices/system/cpu/cpufreq/policy*/scaling_cur_freq /sys/class/thermal/thermal_zone0/temp; do
      tr '\n' ' ' < "$f"
    done
    echo
    sleep 1
  done
}
sample > "$mode.telemetry" &
monitor=$!
trap 'kill "$monitor" 2>/dev/null || true' EXIT
./baseline "$HOME/models/qwen3.5-4b_w8a8_rk3588.rkllm" "$mode"
