#!/bin/sh
date -Is
uname -a
cat /etc/os-release
id
df -B1 /userdata "$HOME"
free -b
ls -l /dev/dri
sudo -n cat /sys/kernel/debug/rknpu/version /sys/kernel/debug/rknpu/load
find /usr/lib /usr/local/lib "$HOME/prj" -iname '*rkn*' -o -iname '*rkllm*'
for d in /sys/class/devfreq/* /sys/devices/system/cpu/cpufreq/policy* /sys/class/thermal/thermal_zone*; do
  echo "$d"
  for f in governor cur_freq scaling_governor scaling_cur_freq type temp; do
    [ ! -r "$d/$f" ] || { printf '%s ' "$f"; cat "$d/$f"; }
  done
done
