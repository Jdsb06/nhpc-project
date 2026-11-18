#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
ssh nhpc "ssh student3@localhost 'tar -cf - -C /home/student4/IMT2024022/lci-reproduction logs results'" | tar -xf -
python3 scripts/analyze.py .
