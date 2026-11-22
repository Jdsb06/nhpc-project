#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
job=${1:?Usage: extension/scripts/collect.sh PBS_JOB_ID}
[[ "$job" =~ ^[0-9]+\.[a-zA-Z0-9.-]+$ ]]
root=${NHPC_ROOT:-/home/student4/IMT2024022/lci-reproduction}
[[ "$root" =~ ^/[a-zA-Z0-9/_-]+/IMT2024022/[a-zA-Z0-9/_-]+$ ]]
raw=extension/results/raw
mkdir -p "$raw"
test ! -e "$raw/$job" || { echo "Already collected: $raw/$job" >&2; exit 1; }
work=$(mktemp -d "$raw/.collect-$job-XXXXXX")
trap 'rm -rf -- "$work"' EXIT
ssh nhpc "set -e; cd '$root/extension/results'; test -f '$job/completion.json'; tar --exclude='$job/bin' -czf - '$job'" |
  tar -xzf - -C "$work"
test -s "$work/$job/manifest.jsonl"
mv "$work/$job" "$raw/$job"
echo "$raw/$job"
