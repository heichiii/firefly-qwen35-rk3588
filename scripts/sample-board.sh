#!/bin/sh
set -eu
while :; do
  printf '%s ' "$(date -Ins)"
  for f in /sys/class/thermal/thermal_zone0/temp /sys/class/devfreq/*npu/cur_freq /sys/class/devfreq/dmc/cur_freq /sys/devices/system/cpu/cpufreq/policy*/scaling_cur_freq; do
    tr '\n' ' ' < "$f"
  done
  sudo -n cat /sys/kernel/debug/rknpu/load
  sleep 3
done
