# LCI vs MPI on InfiniBand

The project contains the SC 2025 reproduction, the mixed-message latency study, and a two-stage training pipeline experiment.

- [Build, run, and analyze the latency extension](extension/README.md)
- [Build, run, and analyze the training pipeline](extension/pipeline/README.md)
- [Mixed-message findings and figures](docs/results-summary.md)
- [Final research report](report/final-report.pdf) and [professor-facing summary](presentation/final-summary.md)
- [Historical reproduction and mixed-message validation](docs/final-validation.md)
- [Pipeline results and audit index](docs/pipeline-results.md)
- [Latency experiment methodology](docs/methodology.md)
- [PBS experiment log](docs/experiment-log.md)

## Research reports

This work was completed for Networking in High Performance Computing (NHPC). The
[project report](report/final-report.pdf) combines the SC 2025 reproduction, the
[mixed-message latency experiment](extension/README.md), and the
[two-stage training pipeline](extension/pipeline/README.md). The original
mixed-message report is preserved at Git revision `3d7160b`.

## SC 2025 reproduction

This project adapts Section 6.2, Figures 3, 4, and 5 of Jiakun Yan and Marc Snir,
**LCI: a Lightweight Communication Interface for Efficient Asynchronous
Multithreaded Communication**, SC 2025,
[DOI 10.1145/3712285.3759881](https://doi.org/10.1145/3712285.3759881).

## Execution status

**Completed on the InfiniBand cluster.** PBS job `30875.master.local` finished with zero failed
launches: **78 configurations, 78 correctness checks, 78 excluded warmups, and
468 measured trials**. Every plotted point has six successful independent
launches. Figure 3 has 14 points, Figure 4 has 28, and Figure 5 has 36.

Two-node smoke job `30874.master.local` passed all ten configurations. MPI probes
confirmed `MPI_THREAD_MULTIPLE`, actual 1/4/20 VCIs, and inter-node `rc_verbs`.
The final [campaign audit](results/processed/campaign-audit.json) passes;
measured binary checksums were unchanged after the campaign.

| Deliverable | Location |
| --- | --- |
| Process-based rate | [PNG](results/plots/figure3.png), [PDF](results/plots/figure3.pdf) |
| Thread-based rate | [PNG](results/plots/figure4.png), [PDF](results/plots/figure4.pdf) |
| Thread-based bandwidth | [PNG](results/plots/figure5.png), [PDF](results/plots/figure5.pdf) |
| Six-run means and sample standard deviations | [Statistics CSV](results/processed/statistics.csv) |
| All 468 measured trials | [Raw CSV](results/raw/trials.csv) |
| Commands, environments, stdout/stderr | [Full execution ledger](results/run-30875.master.local/manifest.jsonl) |
| Setup history and verification | [Execution log](docs/execution-log.md) |

The remote working installation remains at
`/home/student4/IMT2024022/lci-reproduction/install`, with the measured executable
at `install/lcw/bin/lcw_pingpong_mt`. The local delivery archive is
`lci-nhpc-reproduction.tar.gz`; it contains scripts, source archives, extracted
LCI/LCW sources, logs, results, plots, and this report. GCC/CMake are supplied by
the cluster and are cached privately using the commands below. The delivery
manifest and sidecar checksum describe the preserved pre-extension archive.

## Sources and provenance

The benchmark and LCI sources come from the paper's
[archived artifact](https://doi.org/10.5281/zenodo.16930346), `sc25-adae.zip`.
The archive's published MD5 is `43c696d936ef40c8ae46c07c0d4a73cc` and was verified.
SHA-256 checksums for all three downloaded archives are in
[`docs/source-sha256.txt`](docs/source-sha256.txt).

The official [LCI](https://github.com/uiuc-hpc/lci) and
[LCW](https://github.com/JiakunYan/lcw) repositories were cloned for inspection.
The builds use the archived sources to avoid API drift. The original matrix is
`upstream/sc25-adae/scripts/scripts/lcw_pingpong/sc25/run.py`.
The archive omits generated API bindings. `fetch_sources.sh` runs its official
generator locally with Python 3, and deploys the resulting C++ files, avoiding a
Python 3 requirement on the compute nodes. Their hashes are recorded in
`docs/generated-bindings.sha256`.

## Hardware and software

| Item | Paper: SDSC Expanse | Compute cluster: measured allocation |
| --- | --- | --- |
| CPU | 2 x AMD EPYC 7742 | 2 x Intel Xeon E5-2630 v4 |
| Physical cores/socket | 64 | 10 |
| Physical cores/node | 128 | 20 |
| Logical CPUs | Platform dependent | 20 or 40, depending on SMT setting |
| NIC | Mellanox ConnectX-6 | compute01 and compute05: Connect-IB, MT4113, PSID INT0030100001 |
| Link | HDR, 2 x 50 Gb/s | Inspected compute nodes: 40 Gb/s QDR |
| Scheduler | Slurm | PBS Professional 14.0.1, workq |
| MPI | MPICH 4.3.0 | Private MPICH 4.3.0 compiled and installed, CH4/UCX, per-VCI |
| UCX | 1.17.0 | Private 1.17.0 installed and version verified; system 1.5.0 |
| Compiler | Artifact Spack toolchain | Cluster GCC 9.3.1, copied into project |
| libibverbs | rdma-core 43.0 | Mellanox OFED 4.3 on inspected compute nodes |

The login node is `master.local`, with a different NIC (`mlx4_0`, ConnectX-3,
40 Gb/s FDR10). Its network specifications are **not** the compute-node
specifications. Actual benchmark nodes receive separate environment reports.
The inspected adapter's PSID `INT0030100001` and device ID 4113 map to Connect-IB
in [NVIDIA's Intel adapter table](https://network.nvidia.com/support/firmware/intel/).
Some node wall clocks disagree; performance timing uses `CLOCK_MONOTONIC`
inside the original LCT implementation, and does not subtract clocks across nodes.

The cluster's default GCC is 4.8.5 and CMake 2.8.12.2. GCC 9.3.1 is installed
on the login node but absent on the inspected compute nodes. CMake 3.19.4 is
available in `/opt/apps/cmake-3.19.4/bin`. Default Intel MPI is 2018; installed
MPICH 3.2.1 uses `ch3:nemesis` and cannot supply the CH4 VCI comparison.

## Methodology

All communication measurements use the official LCW `examples/pingpong_mt.cpp`.
`put` means **active messages**, not the separate RDMA put bandwidth primitive.
Every sender process/thread has a counterpart on the other node. The original
benchmark times both halves of ping-pong and reports a unidirectional rate:

```
messages/s = iterations * worker_threads * total_MPI_ranks / (2 * seconds)
bandwidth_MB/s = messages/s * message_bytes / 1,000,000
```

This is the paper's aggregate ping-pong throughput metric. It is not a streaming
bandwidth test. Both send and receive windows are 1, as in the artifact.

| Figure | Processes/node | Threads/process | Operation | Sizes | Iterations |
| --- | --- | --- | --- | --- | --- |
| 3 | 1, 2, 4, 8, 10, 16, 20 | 1 | Active message (`put`) | 8 B | 100,000 |
| 4 | 1 | 1, 2, 4, 8, 10, 16, 20 | Active message (`put`) | 8 B | 100,000 |
| 5 | 1 | 10 | Nonblocking send/recv | 16 B through 1 MiB, factors of 4 | 1,000 |

Figure 5 uses 10 threads to remain within one socket, following the paper's
rationale for using 64 threads on its 64-core socket. Figures 3 and 4 include
both the single-socket endpoint (10) and full-node endpoint (20), without using
SMT siblings as extra physical cores.

Figures 4 and 5 compare LCI shared device, LCI device per thread, MPICH shared
VCI, and MPICH dedicated VCIs. MPICH is configured with `per-vci` critical
sections and up to 32 VCIs. The default communicator VCI selection distributes
the LCW per-device duplicated communicators across VCIs. Shared runs use one
device and one VCI. Dedicated runs set `MPIR_CVAR_CH4_NUM_VCIS` to the number
of threads, with `MPIR_CVAR_CH4_GLOBAL_PROGRESS=0`. LCW applies the paper's
`mpi_assert_no_any_tag` and `mpi_assert_allow_overtaking` communicator hints.

For each of 78 configurations, the runner first performs a 32-iteration payload
and completion correctness check (`--test-mode 1`), then an excluded warmup
launch, then six independent measured launches (`--test-mode 0`). Checks remain
enabled in release builds with `-UNDEBUG`. The MPI probe checks the provided
thread level is `MPI_THREAD_MULTIPLE`, node placement, and an exchanged value.
Failed validation prevents measurements of that configuration. Every launch has
a timeout, stdout/stderr, its exact command, and relevant environment recorded.

Workers pin themselves to distinct physical cores **before** device/buffer
allocation. Global initialization runs on the first selected core; first-touch
placement of worker allocations follows each worker's socket. No extra progress
thread is used. An explicit rank wrapper chooses physical cores from `lscpu`
within the inherited CPU affinity mask and refuses oversubscription. Process
mode uses block rank ordering so the paper's `rank + nranks/2` pairing crosses
nodes. Figure 5 occupies the first socket; NIC NUMA locality is recorded.

## Source adaptations

[`docs/benchmark.patch`](docs/benchmark.patch) records changes to the official
benchmark, generated by [`scripts/patch_benchmark.py`](scripts/patch_benchmark.py):

1. Release received active-message buffers in performance mode. The archive
   frees them only inside `if (test_mode)`, otherwise leaking per iteration.
2. Release per-size send and receive allocations after measurement.
3. Pin each worker before initialization using the physical-core list supplied
   by the rank wrapper; disable the original parent-thread pinning race.
4. Accept undefined device metadata for active-message completions. The LCI2
   backend deliberately returns a null device for PUT_SIGNAL; the archive's
   receiver assertion incorrectly required a non-null matching device. The
   operation, source rank, length, and payload checks remain enabled. This is
   consistent with the sender-side check and the current official LCW benchmark.

The cluster's old verbs headers lack thread domains, MR prefetch advice, and
standard implicit-ODP declarations. `verbs_compat.hpp` supplies declarations for
these unsupported optional APIs when a compile probe detects the old headers;
accidental use returns ENOTSUP or fails the implicit-ODP capability check.
It does not emulate a communication backend. Paging and prefetch are disabled.
Runtime
`LCI_ATTR_IBV_TD_STRATEGY=none` disables that unavailable optimization. Dedicated
LCI devices still have separate QPs, CQs, and receive resources. This difference
from the paper must be considered when interpreting results.

LCI and LCW use C++17 with `-O3 -UNDEBUG`; LCI debug logging and native CPU
optimization are disabled. MPICH's recorded configure output reports `-O2`.
TCMalloc and hardware-counter dependencies are disabled. No system-wide changes
or sudo are used.
The packet size follows the artifact (65,664 bytes); the pool is limited to
8,192 packets in all modes to keep the full-node runs within their memory
allocation. The original artifact also uses 8,192 packets in process mode but
leaves the larger default in thread mode. This resource-size adaptation is
recorded with every launch. UCX detects ordinary verbs support with the old OFED
headers; modern mlx5 direct-verbs APIs are unavailable.

## Directory and scheduler rules

Local development files live directly in this project. Remote shared files are
confined to `/home/student4/IMT2024022/lci-reproduction`. Local build scratch on
allocated nodes is `/tmp/IMT2024022/lci-build-$PBS_JOBID`; temporary paths are
redirected there. Installed files, results, and scripts remain under the shared
project root. No unrelated `IMT2024022` work is changed or deleted.

The pre-existing `~/bin/qsub` wrapper routes student4 submissions through
`student3@localhost`. That wrapper normally creates project staging/output files
outside `IMT2024022`. These scripts use the same existing PBS route directly,
with script and output paths inside this project. ACL access is granted only to
this project. Scheduler-owned spool files are managed by PBS itself.

Do not launch the benchmarks on the login node. The PBS benchmark job requests
two exclusive nodes, 20 physical-core workers maximum per node, and a three-hour
limit. Builds request eight CPUs and 12 GB. Source downloads and packaging are
lightweight login-node setup; compilation runs under PBS.

NFS metadata creation proved very slow from compute nodes. Builds therefore use
node-local scratch and publish staged installations by unpacking on the shared
filesystem server. Build scratch is preserved for diagnosing failures.

## Reproduce

On the local development machine:

```bash
bash scripts/fetch_sources.sh
bash scripts/deploy.sh
```

Before the first build, package the existing GCC installation on `nhpc`:

```bash
ssh nhpc
cd /home/student4/IMT2024022/lci-reproduction
mkdir -p tmp logs results src build install jobs scripts
# Copy readable compiler files from the cluster installation, without system changes.
cp -a /opt/rh/devtoolset-9/root/usr toolchain
# The optional staprun binary may be unreadable; gcc/g++/libexec/includes are required.
tar -czf src/toolchain.tar.gz toolchain
tar -czf src/cmake-runtime.tar.gz -C /opt/apps/cmake-3.19.4 \
  bin/cmake bin/ctest bin/cpack share/cmake-3.19
```

Submit from the local project:

```bash
bash scripts/submit.sh inspect
bash scripts/submit.sh build
ssh nhpc 'tail -40 ~/IMT2024022/lci-reproduction/logs/build-<JOBID>.log'
# During a running build, the periodically published log has .progress.log.
# Wait for build/BUILD_SUCCESS and check the build log before submitting.
bash scripts/submit.sh smoke
# Wait for the smoke job's completion.json: failures must equal zero.
bash scripts/submit.sh benchmarks
# Inspect qstat and logs until the experiment job completes.
bash scripts/collect.sh
python3 scripts/audit_campaign.py <JOBID>
```

Update the two explicit host names in `jobs/benchmarks.pbs` if cluster policy or
availability requires different nodes. Keep physical-core and socket limits
consistent with the recorded topology. Do not substitute TCP silently if RDMA
initialization fails.

## Results and analysis

`results/run-<JOBID>/manifest.jsonl` is the execution ledger; each trial has its
own `.out` and `.err`. `scripts/analyze.py` produces:

- `results/raw/trials.csv`: successful measurements with validated configurations.
- `results/processed/statistics.csv`: means and sample standard deviations
  (`n-1` denominator), only for points with six distinct successful trials.
- `results/processed/exclusions.json`: failed, malformed, and incomplete points.
- `results/plots/figure{3,4,5}.{png,pdf}`: means with standard-deviation error bars.

No plot is generated when no complete measurements exist. Failed or missing
series are not interpolated, copied from the paper, or replaced with simulated
data. Different PBS jobs are kept separate; analyze each campaign separately if
more than one complete campaign is collected.

## Measured findings

Values below are **mean +/- sample standard deviation**, with six measured
launches per point. Message rates use decimal millions of messages/s; bandwidth
uses decimal MB/s. The full CSV contains every size and worker count.

### Figure 3: separate single-thread processes

| Processes/node | LCI, million messages/s | MPICH UCX, million messages/s |
| --- | --- | --- |
| 10 | 2.086 +/- 0.036 | 2.093 +/- 0.028 |
| 16 | 2.730 +/- 0.060 | 2.828 +/- 0.037 |
| 20 | 2.213 +/- 0.227 | 2.273 +/- 0.353 |

The two libraries have similar process-based rates. Both reach their highest
measured rate at 16 processes and decline at 20; the full-node endpoint also
has greater run-to-run variation. At 20 processes LCI's mean is 0.974 times MPI's.

### Figure 4: one multithreaded process per node

| Configuration | 10 threads, million messages/s | 20 threads, million messages/s |
| --- | --- | --- |
| LCI shared | 0.679 +/- 0.004 | 0.432 +/- 0.025 |
| LCI dedicated | 2.363 +/- 0.019 | 1.559 +/- 0.528 |
| MPICH shared | 0.143 +/- 0.001 | 0.0692 +/- 0.0020 |
| MPICH dedicated VCIs | 1.979 +/- 0.011 | 0.0268 +/- 0.0030 |

At the ten-core single-socket endpoint, LCI is 4.74 times MPICH with shared
resources and 1.19 times MPICH with dedicated resources. LCI's dedicated
thread-based rate there is 1.13 times its own process-based rate. Dedicated
resources improve scaling for both libraries through 16 threads: LCI reaches
2.754 +/- 0.036 and MPICH 2.423 +/- 0.024 million messages/s.

At 20 threads, MPICH dedicated VCIs drops sharply in **all six** measured runs;
LCI dedicated also declines and its standard deviation is 34% of its mean.
The raw results retain these observations. Physical-core affinity, two-node
placement, actual 20-VCI support, and correctness were verified. This experiment
does not isolate the cause of the drop. In particular, crossing sockets alone
cannot explain it, because 16 threads already spans both sockets. The 58.1-fold
LCI/MPI dedicated ratio at this endpoint should be read together with that
anomaly, rather than generalized as the normal dedicated-resource speedup.

### Figure 5: ten threads on one socket

| Configuration | Bandwidth at 1 MiB, MB/s |
| --- | --- |
| LCI shared | 2,420.37 +/- 37.95 |
| LCI dedicated | 3,736.66 +/- 43.40 |
| MPICH shared | 1,964.75 +/- 5.36 |
| MPICH dedicated VCIs | 3,589.95 +/- 15.18 |

Dedicated-resource bandwidth is similar for large messages: at 1 MiB LCI's mean
is 1.041 times MPICH's. Shared-resource LCI is 1.232 times MPICH at that size.
Both dedicated curves approach a plateau of roughly 3.6-4.0 GB/s on the 40 Gb/s
link. For small messages, shared-resource contention has a much larger effect;
use the full log-scale plot and CSV to compare those points.

These results support the paper's qualitative benefit from communication
resource separation on this cluster, with substantial full-node scaling
limitations. They do not reproduce the original machine's absolute rates.

## Validation and preserved failures

The full campaign has no excluded measurements. `exclusions.json` has exactly
three entries, all failed correctness launches from the earlier smoke job
`30870.master.local`, before the documented receiver metadata correction.
Those smoke results are preserved for provenance and contribute no statistics.
The corrected smoke job and all 78 full-campaign correctness checks pass.

The archived MPI backend emits UCX pending-receive teardown warnings after its
timing blocks. All MPI launches exit zero. The backend leaves an always-posted
active-message receive when destroying a device, including in send/receive mode;
this source behavior and the original warnings are preserved. See the execution
log for details. The benchmark's timed block excludes teardown.

To re-run local analysis and its integrity check without cluster access:

```bash
python3 scripts/analyze.py .
python3 scripts/audit_campaign.py 30875.master.local
python3 scripts/test_analysis.py
```

The local analysis environment used Python 3.14.4 and Matplotlib 3.11.1;
`scripts/analyze.py` uses only the Python standard library plus Matplotlib.
The cluster runner and rank wrapper support its Python 2.7 environment.
PDF exports were rendered with Poppler and visually checked alongside the PNGs.
`bash scripts/package.sh` verifies archive hashes and the campaign, then creates
the delivery archive and its SHA-256 sidecar. `docs/delivery-files.sha256` checks
scripts, documentation, logs, raw outputs, and plots inside that archive.

## Scope and limitations

This is a hardware-adapted reproduction of the paper's InfiniBand experiments,
not a reproduction of its absolute rates or 128-core scaling. It omits GASNet-EX,
Slingshot, and application benchmarks. The mixed-message experiment is documented separately above.
Only the MPICH UCX transport is in scope for this implementation; the paper also
contains an OFI baseline. All reported findings use the executed results and
recorded configuration. The available hardware has 20 physical cores/node and
ten cores per socket, so the bandwidth experiment uses ten threads rather than 64. Different
CPU/NIC generations, 40 Gb/s instead of 100 Gb/s networking, old verbs support,
disabled thread domains/ODP/prefetch, and the reduced threaded packet pool limit
direct quantitative comparison with the paper. CPU frequency/governor and
system services were not modified. The six launches per configuration share one
exclusive PBS allocation and execute in a fixed order; standard deviations
quantify within-campaign variation, not cross-day or cross-allocation variation.
