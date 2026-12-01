# Pipeline extension progress

Baseline is Git revision `3d7160b`, the formal mixed-message report on `codex/mixed-message-latency`. The new work lives on `codex/pipeline-parallel-training`. Reproduction and mixed-message results, including job `31411.master.local`, stay in their existing directories.

- [x] Inspect the historical workload, LCI and MPICH mapping, PBS route, report sources, and installed dependencies.
- [x] Confirm that cluster login, PBS, compute01 and compute02 are available for pilot preparation.
- [x] Implement and locally validate 1F1B, serialized control, and asynchronous backends.
- [x] Validate physical placement, transport, mapping, overlap, and training correctness in the PBS pilot.
- [x] Run and audit the synthetic and MLP campaigns, plus the direction and background controls.
- [x] Analyze the campaigns, regenerate the plots and report, and verify the local submission.

The proposed design pins a stage thread and a progress thread to two physical cores on the NIC-local NUMA node. All layouts use the same scheduling, memory, and thread policy. Host-local clocks establish overlap of outstanding API requests and computation.

The local two-process smoke tests passed all nine pilot workload shapes. The first PBS submission, `34037.master.local`, reached compute01 and compute02 and stopped during compilation. The archived LCI getter is non-const and its tag type is unsigned. Both API differences are corrected before resubmission. This job yielded no measurements.

PBS job `34038.master.local` built both backends with GCC 9.3.1. Its initial regression launch established that the compute image lacks Python 3. The placement wrapper and PBS runner now use the installed Python 2.7. Local analysis and plotting use Python 3.

PBS job `34039.master.local` passed all 36 pilot launches on compute01 and compute02. The independent audit verified active InfiniBand, NIC-local cores 0 and 1, both LCI device layouts, both MPI VCI layouts, request and compute overlap, schedule dependencies, and correctness. The older probe also passed its two-node MPI regression smoke test. Across two MLP shapes, maximum absolute error was 1.18 × 10⁻⁷ for outputs and 5.73 × 10⁻⁸ for updated parameters. The matrix for six blocks was recorded before campaign submission.

Primary jobs submitted on compute01 and compute02 with the passing pilot as provenance: `34040.master.local` synthetic, `34041.master.local` MLP, and `34042.master.local` direction controls. The first 107 synthetic launches passed during monitoring. The scheduled synthetic binaries matched the pilot SHA-256 values. The optional three-core background controls passed local tests, including idle, CPU-only, both traffic directions, and isolated or shared resource mapping. They use separate PBS jobs and binaries from the primary experiments.

PBS accepted the separate background pilot as `34043.master.local`. The primary synthetic job had passed 204 launches at the latest check, and the MLP, direction-control, and background-pilot jobs were queued on the same two nodes. The historical mixed-message campaign was independently reprocessed to a temporary directory. Its condition summaries and paired contrasts match the preserved files byte for byte. The portable pipeline and numerical tests and the reproduction's analysis integrity test passed.

Synthetic job `34040.master.local` passed the independent audit on 480 launches and 57,600 measured steps. All 2,417 collected data and metadata files are indexed by job-specific checksums. The 1 MiB and 4 MiB synthetic cases showed LCI paired speedups of 1.323× and 1.626× with eight microbatches, while MPI changed by less than 0.1% at those sizes. The MLP job began on the same nodes after the synthetic job ended.

The real MLP job `34041.master.local` passed 168 launches and 20,160 measured steps. The audit found matching pilot binaries, stable placement, and identical per-shape loss sequences across all four configurations and repetitions. All five portable tests also passed under AddressSanitizer and UndefinedBehaviorSanitizer. The original reproduction re-audit passed with 468 measured launches.

The direction-control job `34042.master.local` passed 96 independent launches and 11,520 measured steps. At 1 MiB, the shared layouts delivered 29.86 Gb/s per direction for LCI and 30.24 Gb/s per direction for MPI when both directions were active. The separate background pilot began after this job with the same physical node pair.

The three-core background pilot `34043.master.local` passed all 28 launches. The audit checked the idle and CPU workloads, overlap of active bulk requests with training, and the third stream mapping in both directions. The six-block background campaign was submitted after validating the pilot.

PBS accepted the final background campaign as `34044.master.local`. It uses the same compute nodes and the audited background pilot as its binary and software-stack reference.

The background campaign `34044.master.local` passed all 168 launches and 20,160 measured steps. Isolating the activation-direction bulk resource improved the synthetic training interval by 1.33× for LCI and up to 1.94× for MPI. The six audited jobs retained 976 launches and 109,824 measured steps including pilots. All raw file checksums passed, and the six audit records agree with their raw manifests. The preserved reproduction, original probe data, and historical plots were compared against the baseline. The report contains 19 verified figures, the full results, analysis commands, and the AI assistance disclosure.
