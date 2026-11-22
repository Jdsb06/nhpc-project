#!/bin/bash
set -euo pipefail
export ROOT=${1:?}
snapshot=${2:?}
mode=${3:?}
export TMPDIR="/tmp/IMT2024022/latency-${PBS_JOBID:?}"
export TMP="$TMPDIR" TEMP="$TMPDIR" UCX_POSIX_DIR="$TMPDIR"
export LC_ALL=C
exec > "$ROOT/extension/logs/$snapshot.job.log" 2>&1
export PATH="$ROOT/install/mpi/bin:$ROOT/toolchain/bin:$PATH"
export LD_LIBRARY_PATH="$ROOT/install/mpi/lib:$ROOT/install/ucx/lib:$ROOT/install/lci/lib64:$ROOT/install/lci/lib:$ROOT/toolchain/lib64"
export UCX_TLS=rc,sm,self UCX_NET_DEVICES=mlx5_0:1
export LCT_PMI_BACKEND=pmi1 LCI_NETWORK_BACKEND_DEFAULT=ibv
export LCI_ATTR_IBV_TD_STRATEGY=none LCI_ATTR_IBV_ODP_STRATEGY=none LCI_ATTR_IBV_PREFETCH_STRATEGY=none
export LCI_ATTR_NET_MAX_SENDS=256 LCI_ATTR_NET_MAX_RECVS=256
export LCI_ATTR_PACKET_SIZE=65664 LCI_ATTR_NPACKETS=8192
export MPIR_CVAR_CH4_GLOBAL_PROGRESS=0 MPIR_CVAR_CH4_NUM_VCIS=1 MPIR_CVAR_CH4_RESERVE_VCIS=0
export HYDRA_LAUNCHER=ssh MPIEXEC_PORT_RANGE=30000:40000 OMP_NUM_THREADS=1

source_dir="$ROOT/extension/snapshots/$snapshot"
run="$ROOT/extension/results/$PBS_JOBID"
mkdir -p "$run" "$TMPDIR"
awk '!host[$0]++' "$PBS_NODEFILE" > "$run/nodes"
test "$(wc -l < "$run/nodes")" -eq 2
device=${UCX_NET_DEVICES%:*}
while read -r node; do
  ssh -n "$node" "set -e; mkdir -p '$TMPDIR'; hostname; lscpu; ibv_devinfo; cat /sys/class/infiniband/'$device'/ports/1/rate; cat /sys/class/infiniband/'$device'/device/numa_node" > "$run/node-$node.txt"
done < "$run/nodes"
hostlist=$(paste -sd, "$run/nodes")
build="$run/bin"
mkdir -p "$build"
if [[ "$mode" != baseline ]]; then
  lci_lib="$ROOT/install/lci/lib64"
  [[ -f "$lci_lib/liblci.so" ]] || lci_lib="$ROOT/install/lci/lib"
  g++ -std=c++17 -O3 -Wall -Wextra -Werror -pthread \
    -isystem "$ROOT/install/lci/include" "$source_dir/src/lci_latency.cpp" \
    -L"$lci_lib" -llci -o "$build/lci_latency"
fi
if [[ "$mode" != lci ]]; then
  mpicxx -std=c++17 -O3 -Wall -Wextra -Werror -pthread "$source_dir/src/mpi_latency.cpp" -o "$build/mpi_latency"
  mpichversion > "$run/mpichversion.txt"
fi
sha256sum "$build"/* > "$run/binary.sha256"
g++ --version > "$run/compiler.txt"
cp "$source_dir/configs/matrix.json" "$run/matrix.json"
printf '%s\n' "$snapshot" > "$run/snapshot"
if [[ "$mode" == baseline || "$mode" == lci ]]; then
  library=mpi
  if [[ "$mode" == lci ]]; then
    library=lci
    export LCI_LOG_LEVEL=info LCI_LOG_WHITELIST=ibv LCI_LOG_OUTFILE=stderr
  else
    export UCX_LOG_LEVEL=info UCX_LOG_FILE="$run/ucx.%h.%p.log"
  fi
  timeout -k 15 60 mpiexec -n 2 -ppn 1 -f "$run/nodes" -bind-to none \
    python "$source_dir/scripts/place.py" "$device" "$hostlist" "$build/${library}_latency" 64 100 1000 \
    > "$run/$library-baseline.csv" 2> "$run/$library-baseline.log"
  test "$(wc -l < "$run/$library-baseline.csv")" -eq 1001
  if [[ "$library" == lci ]]; then
    test "$(grep -Fc "Select the best device ${UCX_NET_DEVICES}." "$run/lci-baseline.log")" -eq 2
  fi
  echo BASELINE_SUCCESS
else
  python "$source_dir/scripts/run.py" "$run" "$source_dir" "$mode"
fi
