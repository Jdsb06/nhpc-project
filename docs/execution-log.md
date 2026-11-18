# Execution ledger

The cluster login and compute clocks differ. Benchmark durations use the
original LCT `CLOCK_MONOTONIC` timer. Job IDs and launch ledgers identify runs
more reliably than comparing timestamps from different hosts.

## Inspection and isolation

- Connected through the configured `ssh nhpc` alias as `student4`.
- Used the cluster's existing `student3@localhost` PBS submission route directly,
  avoiding the wrapper's staging paths outside the roll-number directory.
- All shared project files are under
  `/home/student4/IMT2024022/lci-reproduction`; node-local scratch is under
  `/tmp/IMT2024022`. No unrelated work was changed or deleted.
- Inspection job `30840.master.local` succeeded after project-only ACL access
  corrected the initial `30839.master.local` output-directory failure.
- `/home` is shared NFS. Actual benchmark node reports in `logs/` confirm
  compute01 and compute05 each have two ten-core Xeon E5-2630 v4 sockets and
  Connect-IB MT4113 adapters, 40 Gb/s QDR, NIC NUMA node 0. compute01 exposes
  20 logical CPUs, compute05 40; the rank wrapper selects distinct physical cores.
- The initial adapter label was corrected using device ID 4113 and PSID
  INT0030100001. The login node has a different ConnectX-3 adapter.
- `numactl` is absent; worker self-pinning and first-touch allocation implement
  placement. Memory locking is unlimited. Both benchmark nodes are exclusive.

## Sources and build

- Verified the paper's Zenodo archive against its published MD5 and saved
  SHA-256 archive checksums and original per-file fingerprints.
- Cloned the official LCI and LCW repositories for comparison. Builds use the
  archived SC 2025 sources; current repository heads are provenance only.
- Generated omitted LCI bindings with the archive's official Python generator.
- Used cluster GCC 9.3.1 and CMake 3.19.4 in private cached copies. No sudo or
  system-wide installation was used. All compilation ran under PBS.
- Early builds encountered NFS extraction stalls, a compiler archive not yet
  ready, relocated binutils libraries, and an absolute linker symlink into the
  unavailable compute-node `/opt/rh` tree (`30841` through `30845`). The final
  scripts use node-local scratch, a private `lib64` path, and local `ld.bfd`.
- Build `30850.master.local` installed UCX and reached the one-hour walltime
  during MPICH compilation. `30853.master.local` resumed its objects and
  installed MPICH. Its shared CMake process stalled in NFS/RPC; caching the
  existing CMake runtime locally resolved that dependency.
- Builds `30856`, `30859`, and `30863` resolved the omitted generated bindings,
  unsupported optional verbs API declarations, and LCI's `lib64/cmake` path.
- Build `30866.master.local` compiled and installed LCI and LCW. Its final
  checksum step used an unprefixed executable name; `verify_build.sh` corrected
  that to `install/lcw/bin/lcw_pingpong_mt` and verified all linkages and hashes.
- UCX is 1.17.0, multithreading enabled, ordinary verbs transport. MPICH is
  4.3.0, CH4/UCX, per-VCI critical sections, maximum 32 VCIs. Configuration,
  version, linkage, and binary hash evidence is retained in `logs/`.

## Correctness and measured campaign

| PBS job | Purpose | Result |
| --- | --- | --- |
| `30870.master.local` | First ten-configuration correctness smoke test | Seven passed; three LCI active-message cases exposed the archive's receiver device-metadata assertion. No performance measurements were taken. |
| `30873.master.local` | Rebuild LCW with documented metadata assertion correction | Completed; canonical installed executable and dependent libraries passed linkage/hash checks. |
| `30874.master.local` | Repeat all ten smoke configurations | All passed. |
| `30875.master.local` | Full Figures 3/4/5 campaign | Completed: 78 configurations, 624 launches, 468 measured trials; zero failures. |

The LCI2 backend intentionally returns an undefined device for PUT_SIGNAL. The
correction matches the sender-side assertion and current official benchmark;
rank, length, operation, and payload checks remain enabled. The cumulative patch
and exact measured-source checksum are in `docs/`. A pristine archived source
patched with `docs/benchmark.patch` was checked against that checksum.

The successful smoke and full jobs run on compute01 and compute05. MPI probes
verify `MPI_THREAD_MULTIPLE` (provided level 3), actual VCI counts 1, 4, and 20,
rank placement on distinct nodes, and value correctness. UCX info logs show
inter-node `rc_verbs/mlx5_0:1`, with no TCP fallback.

The full runner snapshots its configuration into
`results/configuration-30875.master.local.tar.gz`. Every configuration has its
own 32-iteration correctness launch, excluded warmup, and six independent
measurement launches. Each stdout/stderr pair and exact command/environment is
retained with the JSONL execution ledger. Publication happens after each
configuration from node-local scratch to the shared project directory.

Some MPI outputs contain UCX teardown warnings that receive requests were not
returned to `ucp_requests`. The archived LCW MPI backend leaves its always-posted
active-message receive pending in `free_device`. These warnings occur after the
reported timing block; launches exit zero, and all configuration correctness
checks pass. They are preserved, not suppressed. Each repetition starts fresh
processes. The original MPI backend was retained for the measured comparison.

Only this project's failed/stalled jobs were stopped or replaced. Earlier
dependent/held submissions were cancelled before the final campaign; they
contributed no measurements. Other users' or unrelated routed jobs were untouched.

## Local verification

- Shell syntax checks and Python compilation cover the submitted scripts.
- `scripts/test_analysis.py` checks mean and sample standard deviation, and
  rejects failed, unvalidated, and incomplete measurements. Its fixture is
  temporary and is never written into the real results directory.
- Final campaign completeness, launch return codes, rank affinity, payload
  validation, six repetitions per point, and exported plots are checked before
  delivery. The final machine-readable audit is in
  `results/processed/campaign-audit.json`.
