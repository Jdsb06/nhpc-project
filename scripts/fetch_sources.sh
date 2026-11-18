#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p upstream docs
curl -L --fail https://zenodo.org/api/records/16930346/files/sc25-adae.zip/content -o upstream/sc25-adae.zip
curl -L --fail https://www.mpich.org/static/downloads/4.3.0/mpich-4.3.0.tar.gz -o upstream/mpich-4.3.0.tar.gz
curl -L --fail https://github.com/openucx/ucx/releases/download/v1.17.0/ucx-1.17.0.tar.gz -o upstream/ucx-1.17.0.tar.gz
sha256sum -c docs/source-sha256.txt
unzip -oq upstream/sc25-adae.zip 'sc25-adae/lci/*' 'sc25-adae/lcw/*' 'sc25-adae/scripts/*' -d upstream
(cd upstream/sc25-adae/lci/src/binding && python3 generate_binding.py)
tar -czf upstream/lci-generated-bindings.tar.gz -C upstream/sc25-adae/lci/src/binding generated
tar -czf upstream/official-lci-lcw.tar.gz -C upstream/sc25-adae lci lcw
