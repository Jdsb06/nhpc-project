#!/bin/bash
set -euo pipefail
pipeline=$(cd "$(dirname "$0")/.." && pwd)
build=${1:?Usage: test.sh BUILD_DIR}
bash "$pipeline/scripts/build.sh" "$build"
g++ -std=c++17 -O2 -Wall -Wextra -Werror -pthread "$pipeline/tests/model.cpp" -o "$build/pipeline_model_test"
"$build/pipeline_schedule" > "$build/schedule-traces.csv"
"$build/pipeline_model_test"
ulimit -c 0
python3 "$pipeline/tests/local_test.py" "$build/pipeline_local"
