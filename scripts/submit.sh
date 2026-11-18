#!/bin/bash
set -euo pipefail
kind=${1:?Usage: bash scripts/submit.sh inspect|build|smoke|benchmarks}
case "$kind" in inspect|build|smoke|benchmarks) ;; *) exit 2;; esac
ssh nhpc "ssh student3@localhost '/opt/pbs/bin/qsub /home/student4/IMT2024022/lci-reproduction/jobs/$kind.pbs'"
