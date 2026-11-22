# Small-message latency during concurrent bulk communication

**Jashandeep Singh · IMT2024022**

This project reproduces the SC 2025 LCI paper's InfiniBand message-rate and bandwidth figures on NHPC, then evaluates whether dedicating a communication device or VCI protects small-message latency under bulk load.

The extension ran 684 independent two-node launches on compute01 and compute02. Each launch collected 10,000 RTTs. The sweep used 8, 64, and 256 B probes, zero to eight background workers, and 1 MiB and 64 KiB transfers. It verified CPU affinity, the actual resource mapping, and bulk progress during each measured window.

| 64 B probe, eight 1 MiB workers | Shared p99 | Dedicated p99 | Bulk rate, shared → dedicated |
| --- | ---: | ---: | ---: |
| LCI | 2,129.3 µs | 22.2 µs | 31.689 → 31.711 Gb/s |
| MPI | 6,907.4 µs | 19.8 µs | 31.540 → 31.532 Gb/s |

- Dedicated resources lowered p95 and p99 in all 48 matched bulk conditions. At high load, they protected the probe while preserving near-capacity bulk throughput.
- MPI had lower baseline RTT. LCI had lower shared p99 under 1 MiB traffic, and MPI had lower shared p99 under 64 KiB traffic. MPI also had lower absolute p99 in every dedicated comparison.
- Shared LCI's RTTs often clustered near multiples of a 1 MiB transfer time. This is consistent with queueing in the shared path. Measurements cover one node pair and leave the individual effects of software locks, progress, and NIC queues unresolved.

[Final report](../report/final-report.pdf) · [Results and figures](../docs/results-summary.md) · [Reproduction commands](../extension/README.md)
