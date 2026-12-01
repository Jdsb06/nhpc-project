#!/bin/bash
set -euo pipefail
export ROOT=${1:?}
snapshot=${2:?}
phase=${3:?}
source_dir="$ROOT/pipeline/snapshots/$snapshot"
run="$ROOT/pipeline/results/${PBS_JOBID:?}"
export LC_ALL=C
export TMPDIR="$ROOT/pipeline/tmp/$PBS_JOBID" TMP="$ROOT/pipeline/tmp/$PBS_JOBID"
export TEMP="$TMPDIR" UCX_POSIX_DIR="$TMPDIR"
mkdir -p "$run" "$TMPDIR"
cd "$run"
ulimit -c 0
exec > "$run/job.log" 2>&1
trap 'rc=$?; printf "%s\n" "$rc" > "$run/job-exit"; exit "$rc"' EXIT
source "$source_dir/scripts/env.sh"
export TMPDIR="$ROOT/pipeline/tmp/$PBS_JOBID" TMP="$ROOT/pipeline/tmp/$PBS_JOBID"
export TEMP="$TMPDIR" UCX_POSIX_DIR="$TMPDIR"
export LCI_ATTR_NPACKETS=2048 PIPELINE_PLACEMENT_CORES=2
export MPIR_CVAR_CH4_NUM_VCIS=1 MPIR_CVAR_CH4_RESERVE_VCIS=0
awk '!seen[$0]++' "$PBS_NODEFILE" > "$run/nodes"
test "$(wc -l < "$run/nodes")" -eq 2
device=${UCX_NET_DEVICES%:*}
port=${UCX_NET_DEVICES##*:}
while read -r node; do
  ssh -n "$node" "set -e; hostname; lscpu; ibv_devinfo; cat /sys/class/infiniband/$device/ports/$port/rate; cat /sys/class/infiniband/$device/device/numa_node" > "$run/node-$node.txt"
done < "$run/nodes"
bash "$source_dir/extension/pipeline/scripts/build.sh" "$run/bin" cluster
sha256sum "$run/bin"/* > "$run/binary.sha256"
g++ --version > "$run/compiler.txt"
mpichversion > "$run/mpichversion.txt"
"$ROOT/install/ucx/bin/ucx_info" -v > "$run/ucx-version.txt"
ldd "$run/bin/pipeline_mpi" > "$run/mpi-linkage.txt"
ldd "$run/bin/pipeline_lci" > "$run/lci-linkage.txt"
sha256sum "$ROOT/install/lci/lib64/liblci.so" "$ROOT/install/lci/lib/liblci.so" 2>/dev/null > "$run/lci-library.sha256" || test -s "$run/lci-library.sha256"
cp "$source_dir/provenance.json" "$run/provenance.json"
cp "$source_dir/extension/pipeline/configs/matrix.json" "$run/matrix.json"
if [[ "$phase" == pilot ]]; then
  timeout -k 5 45 mpiexec -n 2 -ppn 1 -f "$run/nodes" -bind-to none \
    env PIPELINE_PLACEMENT_CORES=9 python "$source_dir/extension/scripts/place.py" "$device" \
    "$(paste -sd, "$run/nodes")" "$run/bin/regression_mpi_latency" 64 10 20 \
    > "$run/regression.csv" 2> "$run/regression.log"
  test "$(wc -l < "$run/regression.csv")" -eq 21
fi
python "$source_dir/extension/pipeline/scripts/run.py" "$run" "$source_dir" "$phase"
