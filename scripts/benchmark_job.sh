#!/bin/bash
set -euo pipefail
source /home/student4/IMT2024022/lci-reproduction/scripts/env.sh
cd "$ROOT"
test -f build/BUILD_SUCCESS
tar -czf "results/configuration-${PBS_JOBID}.tar.gz" scripts jobs docs/software-provenance.json docs/benchmark.patch
export TMPDIR="/tmp/IMT2024022/lci-runtime-${PBS_JOBID}"
export TMP="$TMPDIR" TEMP="$TMPDIR"
export UCX_POSIX_DIR="$TMPDIR"
mkdir -p "$TMPDIR"
exec > "logs/benchmarks-${PBS_JOBID}.log" 2>&1
sort -u "$PBS_NODEFILE" > "results/nodes-${PBS_JOBID}.txt"
test "$(wc -l < "results/nodes-${PBS_JOBID}.txt")" -eq 2
while read -r node; do
  ssh -n "$node" "mkdir -p '$TMPDIR'; cd '$ROOT'; hostname; date -Is; lscpu; ibv_devinfo -v; cat /sys/class/infiniband/*/ports/1/rate; cat /sys/class/infiniband/*/device/numa_node; ulimit -a; cat /proc/self/status | sed -n '/Cpus_allowed_list/p'" > "logs/benchmark-node-${node}-${PBS_JOBID}.txt"
done < "results/nodes-${PBS_JOBID}.txt"
for vcis in 1 4 20; do
  UCX_LOG_LEVEL=info MPIR_CVAR_CH4_NUM_VCIS="$vcis" mpiexec -n 2 -ppn 1 -f "results/nodes-${PBS_JOBID}.txt" -bind-to none "$ROOT/build/mpi_probe" > "logs/mpi-probe-vci${vcis}-${PBS_JOBID}.txt" 2>&1
done
python scripts/run_benchmarks.py "results/nodes-${PBS_JOBID}.txt"
echo BENCHMARKS_SUCCESS
