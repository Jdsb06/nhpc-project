#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Keep the private toolchain on NHPC; sources, evidence, and rebuild scripts travel.
for file in upstream/sc25-adae.zip upstream/mpich-4.3.0.tar.gz upstream/ucx-1.17.0.tar.gz upstream/official-lci-lcw.tar.gz upstream/lci-generated-bindings.tar.gz; do
  test -f "$file"
done
sha256sum -c docs/source-sha256.txt
sha256sum -c docs/derived-artifacts.sha256
python3 scripts/audit_campaign.py 30875.master.local
python3 - <<'PY'
from pathlib import Path
import hashlib
paths = [Path('README.md'),Path('.gitignore'),Path('3712285.3759881.pdf')]
for directory in ['scripts','jobs','docs','logs','results']:
    paths.extend(p for p in Path(directory).rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name!='delivery-files.sha256')
Path('docs/delivery-files.sha256').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p)+'\n' for p in sorted(paths)))
PY
tar --exclude='__pycache__' --exclude='*.pyc' -czf lci-nhpc-reproduction.tar.gz \
  README.md .gitignore 3712285.3759881.pdf scripts jobs docs logs results \
  upstream/sc25-adae upstream/sc25-adae.zip upstream/mpich-4.3.0.tar.gz \
  upstream/ucx-1.17.0.tar.gz upstream/official-lci-lcw.tar.gz \
  upstream/lci-generated-bindings.tar.gz
sha256sum lci-nhpc-reproduction.tar.gz > lci-nhpc-reproduction.tar.gz.sha256
