#!/bin/bash
export LC_ALL=C
export ROOT=${ROOT:-/home/student4/IMT2024022/lci-reproduction}
case "$ROOT" in */IMT2024022/*) ;; *) echo 'Remote ROOT must be below IMT2024022' >&2; return 2 2>/dev/null || exit 2;; esac
export TMPDIR="$ROOT/tmp"
export TMP="$TMPDIR" TEMP="$TMPDIR"
export PATH="$ROOT/install/mpi/bin:$ROOT/toolchain/bin:/opt/apps/cmake-3.19.4/bin:$PATH"
export LD_LIBRARY_PATH="$ROOT/install/mpi/lib:$ROOT/install/ucx/lib:$ROOT/install/lci/lib64:$ROOT/install/lci/lib:$ROOT/install/lcw/lib64:$ROOT/install/lcw/lib:$ROOT/toolchain/lib64:${LD_LIBRARY_PATH:-}"
export UCX_TLS=rc,sm,self
export UCX_NET_DEVICES=mlx5_0:1
export UCX_WARN_UNUSED_ENV_VARS=n
export LCT_PMI_BACKEND=pmi1
export LCI_NETWORK_BACKEND_DEFAULT=ibv
# This cluster's OFED predates the thread-domain API. Devices remain distinct.
export LCI_ATTR_IBV_TD_STRATEGY=none
export LCI_ATTR_IBV_ODP_STRATEGY=none LCI_ATTR_IBV_PREFETCH_STRATEGY=none
export LCI_ATTR_NET_MAX_SENDS=256 LCI_ATTR_NET_MAX_RECVS=256
export LCI_ATTR_PACKET_SIZE=65664
export LCI_ATTR_NPACKETS=8192
export LCW_MPI_COMP_TYPE=req LCW_MPI_NUM_COMP_MANAGERS=0 LCW_MPI_MAX_PENDING_MSG=0
export MPIR_CVAR_CH4_GLOBAL_PROGRESS=0
export HYDRA_LAUNCHER=ssh
export MPIEXEC_PORT_RANGE=30000:40000
export OMP_NUM_THREADS=1
mkdir -p "$TMPDIR"
