#!/bin/bash
set -eu
state=$(mktemp)
restore() {
  while read -r path original; do echo "$original" | sudo -n tee "$path" >/dev/null; done < "$state"
  rm -f "$state"
}
trap restore EXIT
trap 'exit 130' INT TERM HUP
for path in /sys/devices/system/cpu/cpufreq/policy*/scaling_governor /sys/class/devfreq/*npu/governor /sys/class/devfreq/dmc/governor; do
  echo "$path $(cat "$path")" >> "$state"
  echo performance | sudo -n tee "$path" >/dev/null
done
"$@"
