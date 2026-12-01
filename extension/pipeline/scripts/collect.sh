#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
job=${1:?Usage: collect.sh PBS_JOB_ID}
root=${NHPC_ROOT:-/home/student4/IMT2024022/lci-reproduction}
cluster=${PIPELINE_SSH_HOST:-nhpc}
[[ "$job" =~ ^[0-9]+\.[a-zA-Z0-9.-]+$ && "$root" =~ ^/[a-zA-Z0-9/_-]+/IMT2024022/[a-zA-Z0-9/_-]+$ ]]
raw=extension/pipeline/results/raw
mkdir -p "$raw"
test ! -e "$raw/$job"
work=$(mktemp -d "$raw/.collect-$job-XXXXXX")
trap 'rmdir "$work" 2>/dev/null || true' EXIT
ssh "$cluster" "set -e; cd '$root/pipeline/results'; test -f '$job/job-exit'; tar --exclude='$job/bin' -czf - '$job'" |
  tar -xzf - -C "$work"
test -s "$work/$job/job-exit"
mv "$work/$job" "$raw/$job"
printf '%s\n' "$raw/$job"
