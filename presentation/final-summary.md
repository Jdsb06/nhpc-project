# Communication resource isolation on InfiniBand

**Jashandeep Singh · IMT2024022 · Networking in High Performance Computing**

## Reproduction and mixed-message traffic

The project reproduced adapted message-rate and bandwidth figures from the SC 2025 LCI paper, then tested whether dedicated communication resources protect latency under same-direction bulk traffic. The mixed-message study ran 684 two-node launches on compute01 and compute02 and recorded 6.84 million round trips.

| 64 B probe, eight 1 MiB workers | Shared p99 | Dedicated p99 | Bulk rate, shared → dedicated |
| --- | ---: | ---: | ---: |
| LCI | 2,129.3 µs | 22.2 µs | 31.689 → 31.711 Gb/s |
| MPI | 6,907.4 µs | 19.8 µs | 31.540 → 31.532 Gb/s |

Dedicated resources lowered p95 and p99 in all 48 matched bulk conditions. Shared LCI's RTT samples clustered near integer multiples of the 1 MiB transfer time. This pattern is consistent with waiting in the shared path, and the queue location remains unresolved.

## Pipeline-parallel training

Two CPU stages use 1F1B scheduling. Stage A sends activations and stage B returns gradients. An isolated layout uses distinct LCI devices or verified MPICH VCIs on the same physical port. The synthetic and MLP campaigns used six launches per condition and 120 measured steps per launch.

- **Synthetic pipeline.** With eight microbatches, dedicated LCI improved step rate by 1.32× at 1 MiB and 1.63× at 4 MiB. At 1 MiB the mean step fell from 4.49 to 3.39 ms, and both stages waited less. MPI speed was within 0.1% at both sizes.
- **Real CPU MLP.** At 16 KiB, simply using 1F1B instead of serial execution sped up shared LCI by 1.27× and shared MPI by 1.24×. Resource isolation changed that case by less than 0.1%. The largest MLP gain was 1.8% with MPI at 1 KiB. All configurations produced identical loss sequences for matched shapes.
- **Direction control.** A dependency-free 1 MiB exchange sustained about 30 Gb/s in each direction under sharing. The large LCI improvement in the synthetic 1F1B schedule depends on the workload's completion and dependency pattern.

- **Background interference.** With injected activation-direction bulk traffic and the pipeline layout held fixed, isolating the third stream made synthetic training complete 1.33× faster in LCI and 1.94× faster in MPI. The full step still included the bulk drain, so its benefit was smaller. The CPU-only control had little effect.

The deployment question is how much communication delay reaches the end of the application step. Probe p99 improvements describe the mixed-message workload. The measured training benefits depend on tensor size, simultaneous requests, and where stage computation consumes time.

[Final report](../report/final-report.pdf) · [Pipeline findings](../docs/pipeline-results.md) · [Mixed-message results](../docs/results-summary.md) · [Pipeline reproduction commands](../extension/pipeline/README.md)
