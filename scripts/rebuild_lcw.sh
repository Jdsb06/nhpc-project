#!/bin/bash
set -euo pipefail
source /home/student4/IMT2024022/lci-reproduction/scripts/env.sh
test -n "${PBS_JOBID:-}"
export NHPC_BUILD_WORK=/tmp/IMT2024022/lci-build-30845.master.local
WORK="$NHPC_BUILD_WORK"
export TMPDIR="$WORK/tmp" TMP="$WORK/tmp" TEMP="$WORK/tmp"
export PATH="$ROOT/install/mpi/bin:$WORK/toolchain/bin:$WORK/cmake/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$WORK/toolchain/lib64:$LD_LIBRARY_PATH"
cd "$WORK"
exec > "$WORK/rebuild-lcw-${PBS_JOBID}.log" 2>&1
finish() {
  status=$?
  trap - EXIT
  ssh master.local "cat > '$ROOT/logs/rebuild-lcw-${PBS_JOBID}.log'" < "$WORK/rebuild-lcw-${PBS_JOBID}.log" || true
  exit "$status"
}
trap finish EXIT
cp "$ROOT/src/lcw/examples/pingpong_mt.cpp" src/lcw/examples/pingpong_mt.cpp
sha256sum -c "$ROOT/docs/patched-benchmark.sha256"
cmake --build build/lcw --target pingpong_mt -j 4
DESTDIR="$WORK/stage" cmake --install build/lcw
tar -cf - -C "$WORK/stage$ROOT/install" lcw | ssh master.local "tar -xf - -C '$ROOT/install'"
bash "$ROOT/scripts/verify_build.sh"
echo LCW_REBUILD_SUCCESS
