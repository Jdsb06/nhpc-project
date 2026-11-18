#!/bin/bash
work=${NHPC_BUILD_WORK:-/tmp/IMT2024022/lci-build-${PBS_JOBID}}
exec "$work/cmake/bin/cmake" "$@"
