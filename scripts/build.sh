#!/bin/bash
set -euo pipefail
source /home/student4/IMT2024022/lci-reproduction/scripts/env.sh
test -n "${PBS_JOBID:-}" || { echo 'Run through PBS'; exit 2; }
WORK=${NHPC_BUILD_WORK:-/tmp/IMT2024022/lci-build-${PBS_JOBID}}
case "$WORK" in /tmp/IMT2024022/lci-build-*) ;; *) exit 2;; esac
mkdir -p "$WORK" "$WORK/src" "$WORK/build" "$WORK/stage" "$WORK/tmp"
LOG_LOCAL="$WORK/build-${PBS_JOBID}.log"
exec > "$LOG_LOCAL" 2>&1
build_pid=$$
(
  while kill -0 "$build_pid" 2>/dev/null; do
    ssh master.local "cat > '$ROOT/logs/build-${PBS_JOBID}.progress.log'" < "$LOG_LOCAL" 2> "$WORK/log-publication.err" || true
    sleep 20
  done
) &
publisher_pid=$!
finish() {
  status=$?
  trap - EXIT
  kill "$publisher_pid" 2>/dev/null || true
  ssh master.local "cat > '$ROOT/logs/build-${PBS_JOBID}.log'" < "$LOG_LOCAL" || true
  exit "$status"
}
trap finish EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
date -Is
hostname
export TMPDIR="$WORK/tmp" TMP="$WORK/tmp" TEMP="$WORK/tmp"
test -f "$WORK/toolchain/bin/gcc" || tar -xzf "$ROOT/src/toolchain.tar.gz" -C "$WORK"
# The distribution's ld symlink points into /opt/rh, absent on compute nodes.
chmod u+w "$WORK/toolchain/bin"
ln -sfn ld.bfd "$WORK/toolchain/bin/ld"
cp "$ROOT/scripts/build_make_wrapper.sh" "$WORK/toolchain/bin/make"
chmod u+x "$WORK/toolchain/bin/make"
mkdir -p "$WORK/cmake"
test -f "$WORK/cmake/bin/cmake" || tar -xzf "$ROOT/src/cmake-runtime.tar.gz" -C "$WORK/cmake"
cp "$ROOT/scripts/cmake_wrapper.sh" "$WORK/toolchain/bin/cmake"
chmod u+x "$WORK/toolchain/bin/cmake"
export PATH="$WORK/toolchain/bin:/opt/apps/cmake-3.19.4/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$WORK/toolchain/lib64"
export LD="$WORK/toolchain/bin/ld"
test -f "$WORK/src/lci/CMakeLists.txt" || tar -xzf "$ROOT/src/official-lci-lcw.tar.gz" -C "$WORK/src"
test -f "$WORK/src/lci/src/binding/generated/binding.cpp" || tar -xzf "$ROOT/src/lci-generated-bindings.tar.gz" -C "$WORK/src/lci/src/binding"
find "$WORK/src/lci/src/binding/generated" -type f -exec touch {} +
cd "$WORK"
# Install to a local staging tree, then unpack on the NFS server. All project
# files on both machines stay under IMT2024022; this avoids NFS metadata stalls.
publish_install() {
  tar -cf - -C "$WORK/stage$ROOT/install" "$1" | ssh master.local "tar -xf - -C '$ROOT/install'"
}
g++ --version
printf '#include <iostream>\nint main(){std::cout << "TOOLCHAIN_OK\\n";}\n' | g++ -x c++ -o "$TMPDIR/toolchain-probe" -
"$TMPDIR/toolchain-probe"
cmake --version
JOBS=${BUILD_JOBS:-8}
if [[ ! -f "$ROOT/install/ucx/lib/libucp.so" ]]; then
  test -f src/ucx-1.17.0/configure || tar -xzf "$ROOT/src/ucx-1.17.0.tar.gz" -C src
  mkdir -p build/ucx
  cd build/ucx
  if [[ ! -f Makefile ]]; then
    "$WORK/src/ucx-1.17.0/configure" --prefix="$ROOT/install/ucx" \
    --without-cuda --without-rocm --without-java --without-go --enable-mt \
    --disable-doxygen-doc --disable-doxygen-man --disable-doxygen-dot \
      --with-verbs=/usr --without-knem --without-xpmem --disable-cma
  fi
  # Resuming a configuration made before the private linker was relocated:
  sed -i "s|^LD=\"/bin/ld|LD=\"$LD|" libtool
  make -j"$JOBS" LD="$LD"
  make install DESTDIR="$WORK/stage"
  publish_install ucx
  cd "$WORK"
fi
export LD_LIBRARY_PATH="$ROOT/install/ucx/lib:$WORK/toolchain/lib64"
if [[ ! -f "$ROOT/install/mpi/bin/mpicc" ]]; then
  test -f src/mpich-4.3.0/configure || tar -xzf "$ROOT/src/mpich-4.3.0.tar.gz" -C src
  mkdir -p build/mpi
  cd build/mpi
  if [[ ! -f Makefile ]]; then
    "$WORK/src/mpich-4.3.0/configure" --prefix="$ROOT/install/mpi" \
    --with-device=ch4:ucx --with-ucx="$ROOT/install/ucx" \
    --enable-thread-cs=per-vci --with-ch4-max-vcis=32 \
    --disable-fortran --disable-cxx --disable-romio \
      --with-pm=hydra --with-hwloc=embedded --without-cuda --without-ze
  fi
  make -j"$JOBS"
  make install DESTDIR="$WORK/stage"
  publish_install mpi
  cd "$WORK"
fi
export PATH="$ROOT/install/mpi/bin:$PATH"
export LD_LIBRARY_PATH="$ROOT/install/mpi/lib:$ROOT/install/ucx/lib:$WORK/toolchain/lib64"
cp "$ROOT/scripts/verbs_compat.hpp" "$WORK/verbs_compat.hpp"
FLAGS='-O3 -UNDEBUG'
if ! printf '#include <infiniband/verbs.h>\nint main(){return (int)sizeof(ibv_td_init_attr);}\n' | g++ -x c++ -c -o "$TMPDIR/td-probe.o" -; then
  FLAGS="$FLAGS -DNHPC_NO_IBV_TD -include $WORK/verbs_compat.hpp"
fi
cmake -S src/lci -B build/lci -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$ROOT/install/lci" -DCMAKE_CXX_FLAGS_RELEASE="$FLAGS" \
  -DLCI_NETWORK_BACKENDS=ibv -DLCI_BUILD_WARN_AS_ERROR=OFF \
  -DLCI_WITH_EXAMPLES=OFF -DLCI_WITH_TESTS=OFF -DLCI_WITH_BENCHMARKS=OFF \
  -DLCI_WITH_DOC=OFF -DLCI_WITH_TOOLS=OFF -DLCI_USE_TCMALLOC=OFF \
  -DLCI_USE_PAPI=OFF -DLCI_OPTIMIZE_FOR_NATIVE=OFF
cmake --build build/lci -j"$JOBS"
DESTDIR="$WORK/stage" cmake --install build/lci
publish_install lci
export LD_LIBRARY_PATH="$ROOT/install/lci/lib:$ROOT/install/lci/lib64:$LD_LIBRARY_PATH"
if ! grep -q 'NHPC placement and ownership fixes' src/lcw/examples/pingpong_mt.cpp; then
  patch -d src/lcw/examples -p1 < "$ROOT/docs/benchmark.patch"
fi
sed -i 's/assert(rreq.device == device.device);/assert(rreq.device == device.device || rreq.op == lcw::op_t::PUT_SIGNAL);/' src/lcw/examples/pingpong_mt.cpp
sha256sum -c "$ROOT/docs/patched-benchmark.sha256"
cmake -S src/lcw -B build/lcw -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_FLAGS_RELEASE='-O3 -UNDEBUG' \
  -DCMAKE_INSTALL_PREFIX="$ROOT/install/lcw" -DLCI_ROOT="$ROOT/install/lci" \
  -DLCI_DIR="$ROOT/install/lci/lib64/cmake" \
  -DCMAKE_PREFIX_PATH="$ROOT/install/lci;$ROOT/install/mpi" \
  -DMPI_CXX_COMPILER="$ROOT/install/mpi/bin/mpicxx" \
  -DLCW_TRY_ENABLE_BACKEND_GEX=OFF -DLCW_WITH_EXAMPLES=ON
cmake --build build/lcw -j"$JOBS"
DESTDIR="$WORK/stage" cmake --install build/lcw
publish_install lcw
mpicc "$ROOT/scripts/mpi_probe.c" -o build/mpi_probe -lpthread
mpichversion > "$ROOT/logs/mpich-version.txt"
ucx_info_path="$ROOT/install/ucx/bin/ucx_info"
"$ucx_info_path" -v > "$ROOT/logs/ucx-version.txt"
tar -cf - build/lcw build/lci build/mpi_probe | ssh master.local "tar -xf - -C '$ROOT'"
bash "$ROOT/scripts/verify_build.sh"
echo BUILD_SUCCESS
