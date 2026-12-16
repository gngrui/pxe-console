#!/bin/bash
set -euo pipefail
export LC_ALL=C
threads=${1:-$(nproc)}
[[ $threads != 0 ]] || threads=$(nproc)
size=${2:-256}
loops=${3:-10}
[[ $threads =~ ^[1-9][0-9]{0,3}$ && $size =~ ^[1-9][0-9]{0,3}$ && $loops =~ ^[1-9][0-9]{0,2}$ ]] || exit 2
(( threads <= $(nproc) && size >= 16 && size <= 4096 && loops >= 3 && loops <= 100 )) || { echo '请检查线程数、数组大小及轮数'; exit 2; }
(( size*3*2048 < $(awk '/MemAvailable:/{print $2}' /proc/meminfo) )) || { echo '可用内存不足，三个数组需低于可用内存的一半'; exit 1; }
command -v gcc >/dev/null || { echo '请在镜像 APT 区启用 STREAM 依赖 gcc libc6-dev libgomp1'; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
src=/usr/share/pxe-stream/stream.c
echo "STREAM 5.10 | $(uname -m) | GCC $(gcc -dumpfullversion) | $threads threads | 3 x $size MiB | $loops runs"
echo '内部测试，未核验官方发布规则。每个数组建议至少为参与测试的末级缓存总量的 4 倍。'
flags=()
if ((size >= 640)); then
    case $(uname -m) in
        x86_64) flags=(-mcmodel=medium) ;;
        aarch64) flags=(-mcmodel=large -fno-pic -fno-pie -no-pie) ;;
    esac
fi
gcc "${flags[@]}" -O3 -fopenmp -DSTREAM_ARRAY_SIZE=$((size*131072)) -DNTIMES="$loops" "$src" -o "$tmp/stream" -lm
export OMP_NUM_THREADS="$threads" OMP_DYNAMIC=FALSE
if [[ -r /sys/devices/system/cpu/cpu0/topology/core_id ]]; then
    export OMP_PROC_BIND=spread OMP_PLACES=threads
else
    echo 'CPU 拓扑不可见，使用默认线程调度'
fi
"$tmp/stream" | tee "$tmp/log"
grep -q 'Solution Validates' "$tmp/log"
awk '/^(Copy|Scale|Add|Triad):/ {printf "%-9s %9.2f GB/s\n",$1,$2/1000}' "$tmp/log"
