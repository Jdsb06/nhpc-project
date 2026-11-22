#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mode=${1:?Usage: extension/scripts/submit.sh baseline|lci|pilot|campaign}
case "$mode" in
  baseline|lci|pilot) walltime=00:15:00 ;;
  campaign) walltime=03:00:00 ;;
  *) exit 2 ;;
esac
root=${NHPC_ROOT:-/home/student4/IMT2024022/lci-reproduction}
first=${NHPC_FIRST:-compute01}
second=${NHPC_SECOND:-compute02}
[[ "$root" =~ ^/[a-zA-Z0-9/_-]+/IMT2024022/[a-zA-Z0-9/_-]+$ ]]
[[ "$first" =~ ^compute[0-9][0-9]$ && "$second" =~ ^compute[0-9][0-9]$ && "$first" != "$second" ]]
# Stage only extension source, configuration and scripts into a new snapshot.
snapshot=$(git rev-parse --short HEAD)-$(date -u +%Y%m%dT%H%M%S)-$$
remote="$root/extension"
tar --exclude=__pycache__ -cf - extension/src extension/scripts extension/configs | ssh nhpc "
  set -e
  mkdir -p '$remote/snapshots/$snapshot' '$remote/logs' '$remote/results'
  tar -xf - -C '$remote/snapshots/$snapshot' --strip-components=1
"
job="$remote/snapshots/$snapshot/run.pbs"
ssh nhpc "cat > '$job'" <<PBS
#!/bin/bash
#PBS -N latency_$mode
#PBS -q workq
#PBS -l select=1:ncpus=20:mpiprocs=1:mem=8gb:host=$first+1:ncpus=20:mpiprocs=1:mem=8gb:host=$second
#PBS -l place=scatter:excl
#PBS -l walltime=$walltime
#PBS -S /bin/bash
#PBS -o $remote/logs/$snapshot.out
#PBS -e $remote/logs/$snapshot.err
#PBS -m n
exec bash '$remote/snapshots/$snapshot/scripts/job.sh' '$root' '$snapshot' '$mode'
PBS
ssh nhpc "ssh student3@localhost '/opt/pbs/bin/qsub $job'"
