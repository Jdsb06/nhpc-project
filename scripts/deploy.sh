#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=/home/student4/IMT2024022/lci-reproduction
test -f upstream/official-lci-lcw.tar.gz || tar -czf upstream/official-lci-lcw.tar.gz -C upstream/sc25-adae lci lcw
tar -cf - scripts jobs docs README.md | ssh nhpc "mkdir -p '$ROOT/tmp' '$ROOT/logs' '$ROOT/results' '$ROOT/src' '$ROOT/build' '$ROOT/install'; tar -xf - -C '$ROOT'"
for file in official-lci-lcw.tar.gz lci-generated-bindings.tar.gz mpich-4.3.0.tar.gz ucx-1.17.0.tar.gz; do
  ssh nhpc "mkdir -p '$ROOT/src'; cat > '$ROOT/src/$file'" < "upstream/$file"
done
# Match the cluster's pre-existing, configured student4 -> student3 PBS route.
# Grant access only to this reproduction's directory.
ssh nhpc "setfacl -m u:student3:rwx '$ROOT'; setfacl -d -m u:student3:rwx '$ROOT'; find '$ROOT' -type d -user student4 -exec setfacl -d -m u:student3:rwx {} +; find '$ROOT' -user student4 -exec setfacl -m u:student3:rwX {} +"
