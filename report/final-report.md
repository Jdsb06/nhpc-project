# Small-Message Latency Interference Under Concurrent Bulk Communication

**An experimental comparison of LCI and MPI on InfiniBand**

Jashandeep Singh · IMT2024022 · November 2026

## 1. Abstract

This study measures small-message round-trip time on two NHPC InfiniBand nodes while pinned threads transfer large messages. LCI over libibverbs and MPICH over UCX were tested with shared and dedicated resources. The campaign collected 6.84 million RTTs in 684 independent launches. For a 64 B probe and eight 1 MiB workers, a dedicated resource reduced mean per-trial p99 RTT from 2,129 to 22.2 µs in LCI and from 6,907 to 19.8 µs in MPI. Delivered bulk rates remained near 31.5–31.7 Gb/s in both layouts. MPI had lower baseline RTT, while the shared-resource ranking reversed between the 1 MiB and 64 KiB workloads. Resource separation protected the probe at similar bulk rates, even as the common link approached capacity.

## 2. Introduction

A process can exchange control messages and move large application buffers at the same time. These operations may rely on the same progress engine, communication contexts, and network interface. Good bulk bandwidth then says little about how quickly a small control message comes back. This project extends a reproduction of the SC 2025 LCI paper by measuring the median and tail of small-message round-trip time (RTT) while pinned threads transfer large messages.

The comparison has two dimensions. The first is the communication backend, LCI over libibverbs or MPICH over UCX. The second is the allocation of software communication resources, shared by all threads or dedicated per lane. The bulk workload runs at the same worker counts for both libraries, and its achieved payload throughput is measured in every active trial.

## 3. Background and related work

LCI is a lightweight interface for asynchronous multithreaded communication. It exposes devices and completion objects, allowing a caller to control which resource progresses its operations. The libibverbs backend associates a device with verbs queue pairs, completion queues, and receive resources. In MPICH CH4, a virtual communication interface (VCI) supplies a communication context and progress state. On the UCX netmod it maps to a UCX worker. MPICH can place independent communicators on different VCIs in a per-VCI build. A device or VCI allocation is separate from a physical InfiniBand port. [LCI paper (1)](https://doi.org/10.1145/3712285.3759881) · [Zambre et al. (3)](https://arxiv.org/abs/2005.00263)

Earlier work on Justitia measured interference between latency-sensitive and bandwidth-sensitive RDMA flows on shared NICs and evaluated pacing and rate control. The present study varies resource allocation within one process per node. End-to-end RTT includes both the application-facing library and the shared NIC path. [Zhang et al. (4)](https://arxiv.org/abs/1905.04437)

## 4. Original paper

Yan and Snir designed LCI for asynchronous runtimes in which many threads initiate and progress communication. The SC 2025 evaluation measured process-based message rate, threaded message rate, and threaded bandwidth on Expanse and Delta. It compared shared and dedicated resources and also studied runtime building blocks and application workloads. Its microbenchmarks varied thread count or message size within one traffic type. The extension asks how those resource configurations behave when a separate workload shares the link with latency-sensitive traffic. [Yan and Snir (1)](https://doi.org/10.1145/3712285.3759881)

## 5. Reproduction methodology

The existing NHPC project adapted the paper's figures 3, 4, and 5 using the archived LCW benchmark, an LCI libibverbs build, and MPICH CH4/UCX. The process and threaded rate benchmarks used 8-byte active messages. The bandwidth benchmark used matched send and receive with ten threads within one socket. NHPC's two ten-core sockets and 40 Gb/s signaling rate differ from Expanse's 128 cores per node and two 50 Gb/s network links. The reproduction ran on compute01 and compute05. Each of the 78 conditions had a payload validation launch, an excluded warmup, and six measured independent launches. [Reproduction methods](../README.md) · [Archived artifact (2)](https://doi.org/10.5281/zenodo.16930346)

## 6. Reproduction results

Process-based message rates were comparable in the adapted sweep. At ten threads, LCI reached 679,000 messages/s with shared resources against MPI's 143,000 messages/s. With dedicated resources, the rates were 2.36 million and 1.98 million messages/s. The LCI shared-device bandwidth at 64 KiB was 3.94 GB/s. At 1 MiB, dedicated LCI and MPI achieved 3.74 and 3.59 GB/s in the original ping-pong throughput metric. The dedicated MPI message rate fell to 26,819 messages/s at 20 threads. Its cause is unresolved, and the mixed-traffic extension uses at most nine physical cores per node. The original 468 measured launches were retained. [Reproduction statistics](../results/processed/statistics.csv)

## 7. Research questions and hypotheses

1. How do median, p95, and p99 RTT change as worker count and achieved bulk rate rise?
2. Does dedicating an LCI device or MPI VCI protect the probe, and what happens to delivered bulk bandwidth?
3. Under equivalent conditions, which library has lower latency, and where does that ranking reverse?
4. How much can idle-control, matched-throughput, and near-capacity comparisons explain about software contention and the link?

The working hypotheses were that active bulk traffic increases RTT and that dedicated resources reduce the tail by separating posting and progress. Dedicated device/VCI paths still share the link, so isolated progress was expected to leave some interference near the bulk-rate ceiling. The relative ordering of the two libraries was left to measurement.

## 8. Mixed-traffic benchmark design

Exactly one rank runs on each node. Rank 0 timestamps a small request immediately before posting the send and after receiving the complete echo. Both ranks check its length, tag, sequence, and data. Rank 0 checks the reply bytes after the timestamp. It writes each RTT after the run, using a preallocated sample array and the local monotonic raw clock. Each trial includes 2,000 warmup and 10,000 measured ping-pongs.

The bulk workers on rank 1 send to rank 0 in the probe reply direction. Each worker uses a bounded nonblocking operation and progresses it before reuse. In the 64 KiB sweep, each lane uses a window of 16 tags and receives an acknowledgement before reusing those tags. This bounds eager buffers and preserves matching across concurrent pollers. The 1 MiB transfer uses the library's rendezvous path. The LCI worker pre-registers its 1 MiB buffer. The receiver validates the bulk sequence and size on every transfer and checks a payload sentinel or the entire payload.

Each lane delivers at least two bulk messages before probe warmup. Every active lane must advance its receive counter in both halves of the measurement window. Rank 0 sends a stop message, bulk lanes transmit a terminal record, and both ranks join their workers before freeing communication resources. Bandwidth is completed payload bytes within the probe interval, converted to Gb/s. Pinned idle workers wait on a condition variable.

## 9. Experimental setup

| Item | Configuration |
| --- | --- |
| Hosts | compute01 and compute02. Exclusive PBS placement. |
| CPUs | Two Intel Xeon E5-2630 v4 sockets per node, ten physical cores per socket |
| Affinity | Probe on CPU 0, bulk and idle workers on CPUs 1–8 as needed, all on the NIC-local NUMA node |
| Network | One 4× QDR InfiniBand port, 40 Gb/s signaling, 32 Gb/s after line coding |
| LCI | Archived 2.0.0-dev, libibverbs, no thread domains, ODP, or prefetch |
| MPI | MPICH 4.3.0 CH4/UCX 1.17.0, inter-node rc_verbs, GCC 9.3.1 |
| Resources | One shared resource or distinct device/VCI per lane. MPI receive request pools and LCI device UIDs recorded per rank. |
| Matrix | 8, 64, 256 B probes. 0, 1, 2, 4, 8 active workers. 1 MiB and 64 KiB bulk payloads. Eight-worker idle controls. |

A pilot with reserved MPIX Stream VCIs stalled during UCX initialization on this build. The experiment used communicator-mapped VCIs and verified them from the pool IDs of live inter-node receives. [Zhou et al. (5)](https://arxiv.org/abs/2208.13707)

The six repetitions were separately launched in seeded shuffled blocks. One physical no-worker baseline is measured per library and probe size and used for both resource layouts. Plots average per-trial statistics and show ± one sample standard deviation across launches. Slowdown ratios divide each trial by its library- and size-matched baseline from the same repetition block. An 18-case pilot verified mapping, affinity, overlap, clean termination, and data validity before the campaign. [Methodology](../docs/methodology.md) · [Experiment log](../docs/experiment-log.md) · [Transport check](../extension/logs/transport-validation.txt)

## 10. Results

Job 31411 completed 684 launches from 114 conditions, with six launches per condition and 10,000 RTTs per launch. All samples passed the local audit, including the placement, overlap, and resource records. The dataset contains 324 primary launches, 288 secondary active launches, and 72 idle control launches. Both campaign binaries matched the 18-case pilot. [Data audit](../extension/results/processed/campaign/audit.json)

### Baseline and idle controls

MPI had lower baseline median and p99 RTT at all three probe sizes. At 64 B, medians were 3.90 µs for LCI and 3.21 µs for MPI. Their p99s were 8.01 and 3.99 µs. Eight idle background workers kept the mean paired median within 0.996–1.027× of the zero-worker baseline across all 12 idle conditions. The p99 ratios were 0.836–1.055×. Active transfers moved medians to 1.83–977.91× and p99s to 1.77–1,823.01× of baseline across conditions.

![Figure 1. Baseline RTT for 8, 64, and 256 B probes.](../extension/results/plots/01-baseline.png)

### 1 MiB background transfers

Shared median and p99 RTT rose with worker count across the probe sizes. At 64 B, shared MPI p99 increased from 512 µs with one worker to 2,523 µs with two and 6,907 µs with eight. Shared LCI p99 went from 277 to 544 and 2,129 µs. Dedicated p99s at eight workers were 19.8 µs in MPI and 22.2 µs in LCI. Compared with their own idle-free baselines, these dedicated p99s still represented 4.97× and 2.77× slowdowns.

| 64 B probe, 8 workers | Median (µs) | p95 (µs) | p99 (µs) | Bulk (Gb/s) |
| --- | ---: | ---: | ---: | ---: |
| LCI shared | 1,062.84 | 1,945.39 | 2,129.28 | 31.689 |
| LCI dedicated | 16.31 | 20.45 | 22.21 | 31.711 |
| MPI shared | 2,925.49 | 5,531.31 | 6,907.40 | 31.540 |
| MPI dedicated | 16.43 | 18.15 | 19.81 | 31.532 |

The table gives the mean of six per-trial statistics. Using those means, dedicated resources reduced p99 by 95.9× for LCI and 348.6× for MPI. The reductions were achieved with changes of under 0.1% in delivered bulk rate at this operating point. For all 12 primary active conditions per library, average paired dedicated/shared p95 and p99 ratios were below 1. [Trial-level statistics](../extension/results/processed/campaign/trials.csv) · [Summary and trial SD](../extension/results/processed/campaign/summary.csv)

![Figure 2. Shared and dedicated median RTT across primary workloads.](../extension/results/plots/02-median-load.png)

![Figure 3. Shared and dedicated p99 RTT across primary workloads.](../extension/results/plots/03-p99-load.png)

![Figure 4. Bulk payload throughput approaches the 32 Gb/s reference in both layouts.](../extension/results/plots/07-bulk-throughput.png)

### 64 KiB background transfers and library ranking

With shared resources, LCI had lower median and p99 in all 12 matched 1 MiB conditions. MPI had lower absolute median and p99 in all 12 matched shared 64 KiB conditions. At 64 B and eight 64 KiB workers, switching to dedicated resources lowered p99 from 1,890.9 to 24.0 µs for LCI and from 1,476.1 to 19.1 µs for MPI. Delivered rates held close to 31.5 Gb/s. With one 64 KiB worker, MPI dedicated resources increased 64 B probe bulk throughput from 20.41 to 25.37 Gb/s while lowering p99 from 65.75 to 10.60 µs.

Dedicated MPI achieved lower absolute p99 in all 24 active dedicated comparisons and lower median in 21 of 24. LCI had lower relative dedicated p99 slowdown in every comparison because its baseline p99 was higher. Across both message sizes, mean paired dedicated/shared p95 and p99 ratios improved in all 48 comparisons. The median ratio improved in 47. [Secondary results](../docs/results-summary.md) · [Paired contrasts](../extension/results/processed/campaign/contrasts.csv)

## 11. Discussion

### Near-capacity throughput and resource-specific delay

The highest delivered payload rate was 31.898 Gb/s, close to the 32 Gb/s post-encoding limit and below the 40 Gb/s signaling rate. Shared MPI at a 64 B probe already delivered 31.58 Gb/s with two 1 MiB workers, yet p99 rose from 2.52 ms at two workers to 6.91 ms at eight. Dedicated trial latencies were much lower at similar delivered rates. The idle controls show that worker presence and resource allocation alone produced small changes. These observations point to contention or queueing in the active shared communication path as a major contributor, alongside the residual interference in dedicated configurations. The separate shares of software locks, progress, and NIC queues remain unmeasured.

### RTT clustering and variation across trials

In eight-worker shared LCI trials with 64 B probes and 1 MiB transfers, the delivered rate implied an average serialization interval of 264.7 µs per message. After subtracting the matched baseline median, an average of 98.75% of observed RTTs were within ±7% of one interval of positive integer multiples from one to eight. Dedicated LCI had zero samples in the same positive bands at a comparable rate. The discrete shared-path distribution is consistent with queueing behind whole bulk transfers. The port rates and distribution alone cannot locate the queue. [Serialization analysis](../extension/results/processed/campaign/serialization-bands.csv)

In the shared LCI one-worker case with a 64 B probe, five trial medians were 9.54–10.95 µs and the sixth was 267.62 µs. The p99 range remained 277.04–277.59 µs. Which mode crossed the 50th percentile changed the median sharply. This was the single case in which the average paired dedicated/shared median ratio slightly exceeded 1, at 1.021. The maximum raw RTT in the campaign was 51.24 ms, in a shared MPI eight-worker 1 MiB trial. The mean p99 at that point was 6.91 ± 0.16 ms across launches. The raw maximum was retained, and the cause of that particular observation remains open.

![Figure 5. Pooled empirical survival curves for 64 B RTT samples.](../extension/results/plots/06-rtt-distribution.png)

The original 20-thread dedicated MPI rate drop had a different setup. All six 20-thread rates were below 32,000 messages/s while all six 16-thread rates exceeded 2.38 million. Both layouts crossed sockets, so socket crossing alone is an incomplete explanation. The original probe verified the process-level VCI count, while per-lane mapping was unmeasured. [Original anomaly evidence](../docs/reproduction-anomaly.md)

## 12. Limitations and threats to validity

The experiment is specific to one host pair, QDR fabric, and software stack. Repetitions reset the processes while sharing the allocation. The main workload is single-direction and uses one outstanding API transfer per worker. The conclusions therefore apply to the tested mix and posting policy. The 64 KiB and 1 MiB sweeps also differ in the control protocol, making message-size comparisons descriptive.

Delivery counters reflect payload bytes at rank 0. NIC queue depth, per-port data counters, lock wait, and CPU cache and memory activity remain unmeasured. The 32 Gb/s reference excludes 8b/10b overhead and precedes packet overhead. Simultaneously changing software state and the NIC queue pairs or UCX workers limits causal attribution. Idle workers sleep, so that control tests the presence of pinned workers and allocated channels. Measuring CPU-only load would require a busy-worker control. [IBTA link rates (6)](https://www.infinibandta.org/wp-content/uploads/2023/01/Keysight_Infiniband_NDR_ATD_MOI_V1.1.pdf) · [Detailed limitations](../docs/limitations.md)

## 13. Conclusion

Concurrent bulk communication increased median and tail RTT in both libraries. Separating devices or VCIs sharply reduced interference while retaining near-capacity bulk throughput at high concurrency. At eight 1 MiB workers and a 64 B probe, all four configurations delivered about 31.5–31.7 Gb/s, while p99 fell from milliseconds in shared mode to tens of microseconds in dedicated mode. The best library depended on the bulk size, the resource layout, and whether latency was compared in absolute or baseline-relative units. The evidence supports resource separation as a latency-control technique on the tested QDR setup.

## 14. Future work

Repeat on multiple allocations and a faster fabric, and include a CPU-only busy control. Sweep the offered bulk rate and record port, NIC, and CPU counters to separate progression delays from wire utilization. Wider communication patterns could test bidirectional data and larger outstanding windows. The original 20-thread dedicated MPI throughput drop can be studied with verified request mapping and controlled one- and two-socket placement.

## 15. References

1. Jiakun Yan and Marc Snir. *LCI: A Lightweight Communication Interface for Efficient Asynchronous Multithreaded Communication*. SC 2025. [ACM DOI](https://doi.org/10.1145/3712285.3759881)
2. Jiakun Yan and Marc Snir. *SC 2025 LCI artifact*. [Zenodo archive](https://doi.org/10.5281/zenodo.16930346)
3. Rohit Zambre, Aparna Chandramowlishwaran, and Pavan Balaji. *How I Learned to Stop Worrying About User-Visible Endpoints and Love MPI*. ICS 2020. [Paper](https://arxiv.org/abs/2005.00263)
4. Yiwen Zhang, Yue Tan, Brent Stephens, and Mosharaf Chowdhury. *RDMA Performance Isolation With Justitia*. 2019. [Paper](https://arxiv.org/abs/1905.04437)
5. Hui Zhou, Ken Raffenetti, Yanfei Guo, and Rajeev Thakur. *MPIX Stream: An Explicit Solution to Hybrid MPI+X Programming*. EuroMPI/USA 2022. [Paper](https://arxiv.org/abs/2208.13707)
6. Keysight Technologies. *InfiniBand NDR Active Time Domain Testing Method of Implementation*, Table 52, InfiniBand link data rates. [IBTA document](https://www.infinibandta.org/wp-content/uploads/2023/01/Keysight_Infiniband_NDR_ATD_MOI_V1.1.pdf)

## 16. Reproducibility appendix

Use the documented private MPI, UCX, and LCI installation. The extension submission script stages its source and matrix under the project directory on NHPC, then compiles the two executables in PBS. The placement script checks the rank order and pins from the available physical cores. Check that the pilot reports zero failures before starting a campaign.

```bash
ssh nhpc
# From the local checkout after returning from SSH:
bash extension/scripts/submit.sh pilot
bash extension/scripts/submit.sh campaign
bash extension/scripts/collect.sh 31411.master.local
run=extension/results/raw/31411.master.local
out=extension/results/processed/campaign
python3 extension/analysis/summarize.py "$run" "$out"
python3 extension/analysis/plot.py "$run" "$out" extension/results/plots
python3 report/build_pdf.py report/final-report.md report/final-report.pdf
```

The source snapshot, run binaries, raw sample files, runtime settings, topology, job completion record, and per-trial worker and resource evidence are retained under the NHPC project directory. The GitHub tree includes the source, configuration, summary tables, plots, and analysis audit. The raw bundle is recovered by job ID. For a new run, replace the job ID in the commands with the ID printed by PBS. [Project README](../README.md) · [Analysis audit](../extension/results/processed/campaign/audit.json)
