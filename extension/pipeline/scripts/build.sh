#!/bin/bash
set -euo pipefail
root=$(cd "$(dirname "$0")/../../.." && pwd)
out=${1:?Usage: build.sh BUILD_DIR [local|cluster]}
mode=${2:-local}
mkdir -p "$out"
flags=(-std=c++17 -O3 -Wall -Wextra -Werror -pthread "-ffile-prefix-map=$root=.")
src="$root/extension/pipeline/src"
case "$mode" in
  local)
    "${CXX:-g++}" "${flags[@]}" "$src/main.cpp" "$src/local.cpp" -o "$out/pipeline_local"
    ;;
  cluster)
    install="${ROOT:?Set ROOT to the cluster project root}/install/lci"
    lci_lib="$install/lib64"
    [[ -f "$lci_lib/liblci.so" ]] || lci_lib="$install/lib"
    "${CXX:-g++}" "${flags[@]}" -isystem "$install/include" "$src/main.cpp" "$src/lci.cpp" \
      -L"$lci_lib" -llci -o "$out/pipeline_lci"
    mpicxx "${flags[@]}" "$src/main.cpp" "$src/mpi.cpp" -o "$out/pipeline_mpi"
    mpicxx "${flags[@]}" "$root/extension/src/mpi_latency.cpp" -o "$out/regression_mpi_latency"
    ;;
  *) exit 2 ;;
esac
"${CXX:-g++}" "${flags[@]}" "$root/extension/pipeline/tests/schedule.cpp" -o "$out/pipeline_schedule"
