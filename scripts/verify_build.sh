#!/bin/bash
set -euo pipefail
source /home/student4/IMT2024022/lci-reproduction/scripts/env.sh
test -x "$ROOT/install/lcw/bin/lcw_pingpong_mt"
test -x "$ROOT/build/mpi_probe"
ldd -r "$ROOT/install/lcw/bin/lcw_pingpong_mt" > "$ROOT/logs/benchmark-linkage.txt" 2>&1
ldd -r "$ROOT/build/mpi_probe" > "$ROOT/logs/probe-linkage.txt" 2>&1
if grep -E -q 'not found|undefined symbol' "$ROOT/logs/benchmark-linkage.txt" "$ROOT/logs/probe-linkage.txt"; then
  cat "$ROOT/logs/benchmark-linkage.txt" "$ROOT/logs/probe-linkage.txt"
  exit 2
fi
sha256sum "$ROOT/install/lcw/bin/lcw_pingpong_mt" \
  "$ROOT/install/lcw/lib64/liblcw.so" \
  "$ROOT/install/lci/lib64/liblci.so" \
  "$ROOT/install/lci/lib64/liblct.so" \
  "$ROOT/build/mpi_probe" > "$ROOT/logs/binary-sha256.txt"
touch "$ROOT/build/BUILD_SUCCESS"
echo LINKAGE_AND_HASHES_OK
