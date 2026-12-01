#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
phase=${1:?Usage: submit.sh pilot|synthetic|mlp|controls|background-pilot|background [PASSED_PILOT_JOB]}
cluster=${PIPELINE_SSH_HOST:-nhpc}
root=${NHPC_ROOT:-/home/student4/IMT2024022/lci-reproduction}
first=${NHPC_FIRST:-compute01}
second=${NHPC_SECOND:-compute02}
pilot=${2:-}
case "$phase" in
  pilot|background-pilot) wall=00:20:00 ;;
  synthetic|mlp|controls|background)
    wall=02:00:00
    [[ "$pilot" =~ ^[0-9]+\.[a-zA-Z0-9.-]+$ ]]
    test -s "extension/pipeline/results/processed/$pilot/audit.json"
    required_pilot=pilot
    [[ "$phase" != background ]] || required_pilot=background-pilot
    python3 -c 'import json,sys; a=json.load(open(sys.argv[1])); assert a["status"] == "pass" and a["mode"] == sys.argv[2]' \
      "extension/pipeline/results/processed/$pilot/audit.json" "$required_pilot"
    ;;
  *) exit 2 ;;
esac
[[ "$root" =~ ^/[a-zA-Z0-9/_-]+/IMT2024022/[a-zA-Z0-9/_-]+$ && "$cluster" =~ ^[a-zA-Z0-9.-]+$ ]]
[[ "$first" =~ ^compute[0-9][0-9]$ && "$second" =~ ^compute[0-9][0-9]$ && "$first" != "$second" ]]
revision=$(git rev-parse HEAD)
snapshot="${revision:0:10}-$(date -u +%Y%m%dT%H%M%S)-$$"
remote="$root/pipeline"
files=(extension/pipeline/src extension/pipeline/scripts extension/pipeline/tests extension/pipeline/configs
       extension/src extension/scripts/place.py scripts/env.sh)
checksum=$(tar --exclude=__pycache__ -cf - "${files[@]}" | sha256sum | cut -d' ' -f1)
tar --exclude=__pycache__ -cf - "${files[@]}" | ssh "$cluster" "
  set -e
  mkdir -p '$remote/snapshots/$snapshot' '$remote/logs' '$remote/results'
  tar -xf - -C '$remote/snapshots/$snapshot'
"
job="$remote/snapshots/$snapshot/run.pbs"
ssh "$cluster" "cat > '$remote/snapshots/$snapshot/provenance.json'" <<INPUT
{"revision":"$revision","snapshot":"$snapshot","staged_source_sha256":"$checksum","pilot":"$pilot","pbs_selection":"$first+$second"}
INPUT
ssh "$cluster" "cat > '$job'" <<PBS
#!/bin/bash
#PBS -N pipeline_$phase
#PBS -q workq
#PBS -l select=1:ncpus=20:mpiprocs=1:mem=8gb:host=$first+1:ncpus=20:mpiprocs=1:mem=8gb:host=$second
#PBS -l place=scatter:excl
#PBS -l walltime=$wall
#PBS -S /bin/bash
#PBS -o $remote/logs/$snapshot.out
#PBS -e $remote/logs/$snapshot.err
#PBS -m n
exec bash '$remote/snapshots/$snapshot/extension/pipeline/scripts/job.sh' '$root' '$snapshot' '$phase'
PBS
ssh "$cluster" "ssh student3@localhost '/opt/pbs/bin/qsub $job'"
