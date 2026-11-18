#!/bin/bash
# Keep high-volume compiler output off compute-side NFS; preserve it in full.
case "${1:-}" in
  -j*|install)
    work=${NHPC_BUILD_WORK:-/tmp/IMT2024022/lci-build-${PBS_JOBID}}
    case "$work" in /tmp/IMT2024022/lci-build-*) ;; *) exit 2;; esac
    label=${1//[^a-zA-Z0-9_-]/_}
    component=${PWD##*/}
    name="make-${PBS_JOBID}-${component}-${label}.log"
    log="$work/$name"
    printf 'COMPILATION_LOG_LOCAL=%s\n' "$log"
    /usr/bin/make "$@" > "$log" 2>&1
    status=$?
    ssh master.local "cat > '$ROOT/logs/$name'" < "$log"
    tail -n 12 "$log"
    exit "$status"
    ;;
  *) exec /usr/bin/make "$@";;
esac
