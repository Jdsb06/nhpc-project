# Pipeline extension progress

Baseline is Git revision `3d7160b`, the formal mixed-message report on `codex/mixed-message-latency`. The new work lives on `codex/pipeline-parallel-training`. Reproduction and mixed-message results, including job `31411.master.local`, stay in their existing directories.

- [x] Inspect the historical workload, LCI and MPICH mapping, PBS route, report sources, and installed dependencies.
- [x] Confirm that cluster login, PBS, compute01 and compute02 are available for pilot preparation.
- [ ] Implement and locally validate 1F1B, serialized control, and asynchronous backends.
- [ ] Validate physical placement, transport, mapping, overlap, and training correctness in the PBS pilot.
- [ ] Run and audit the synthetic and MLP campaigns. Evaluate secondary controls if justified.
- [ ] Analyze, plot, update the report, and validate reproduction and Git delivery.

The proposed design pins a stage thread and a progress thread to two physical cores on the NIC-local NUMA node. All layouts use the same scheduling, memory, and thread policy. Host-local clocks establish overlap of outstanding API requests and computation.

The local two-process smoke tests passed all nine pilot workload shapes. The first PBS submission, `34037.master.local`, reached compute01 and compute02 and stopped during compilation. The archived LCI getter is non-const and its tag type is unsigned. Both API differences are corrected before resubmission. This job yielded no measurements.

PBS job `34038.master.local` built both backends with GCC 9.3.1. Its initial regression launch established that the compute image lacks Python 3. The placement wrapper and PBS runner now use the installed Python 2.7. Local analysis and plotting use Python 3.
