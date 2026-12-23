#!/bin/bash
set -eu
echo "unix_s soc_mC cpu0_kHz cpu4_kHz cpu6_kHz npu_Hz ddr_Hz cpu0_cap_kHz cpu4_cap_kHz cpu6_cap_kHz MemAvailable_kB"
while kill -0 "$1" 2>/dev/null; do
  readfiles=(/sys/class/thermal/thermal_zone0/temp /sys/devices/system/cpu/cpufreq/policy*/scaling_cur_freq /sys/class/devfreq/*npu/cur_freq /sys/class/devfreq/dmc/cur_freq /sys/devices/system/cpu/cpufreq/policy*/scaling_max_freq)
  printf '%s ' "$(date +%s.%N)"
  for f in "${readfiles[@]}"; do read -r value < "$f"; printf '%s ' "$value"; done
  awk '/MemAvailable:/ {print $2}' /proc/meminfo
  sleep 1
done
