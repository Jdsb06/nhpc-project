# Small-Message Latency Under Concurrent Bulk Communication on InfiniBand

**An Experimental Comparison of LCI and MPI**

Jashandeep Singh · IMT2024022 · November 2026

## Abstract

Latency-sensitive and bulk messages can compete for communication resources within the same process. This study evaluates whether dedicating those resources reduces small-message round-trip time (RTT) under concurrent bulk transfers. The experiment compares the Lightweight Communication Interface (LCI) over libibverbs with MPICH over UCX on two NHPC InfiniBand nodes. Across 114 conditions and six independent launches per condition, the campaign recorded 6.84 million RTT samples. With a 64 B probe and eight workers transferring 1 MiB messages, dedicated resources reduced the mean per-trial 99th-percentile RTT from 2,129.28 to 22.21 µs for LCI and from 6,907.40 to 19.81 µs for MPI. All four configurations delivered between 31.5 and 31.7 Gb/s of bulk payload at this operating point. The relative performance of the libraries depended on the bulk message size and resource allocation. Under the tested conditions, resource separation substantially reduced tail latency at comparable bulk throughput.

**Keywords** · InfiniBand, LCI, MPI, latency interference, tail latency

## 1. Introduction

Multithreaded communication runtimes may exchange small control messages while transferring large application buffers. These operations can share software progress paths and network interface resources. A high aggregate transfer rate can therefore coexist with substantial delays for individual control messages. Characterizing this interference requires measuring both the distribution of probe RTTs and the bulk traffic delivered during the same interval.

This study extends an NHPC reproduction of the SC 2025 evaluation by Yan and Snir. It compares LCI and MPICH under shared and dedicated resource configurations, varies the number of bulk workers, and measures median and tail RTT alongside delivered payload throughput. The primary question is whether resource separation lowers RTT under load while maintaining bulk throughput. Secondary questions concern the relative performance of the libraries, the effect of idle workers, and the evidence for contention along the shared communication path. [\[1\]](https://doi.org/10.1145/3712285.3759881)

## 2. Background and Related Work

LCI exposes devices and completion objects for asynchronous multithreaded communication. In its libibverbs backend, a device is associated with verbs queue pairs, completion queues, and receive resources. In MPICH CH4, a virtual communication interface (VCI) provides communication state and a progress context. With the UCX network module, each VCI maps to a UCX worker. Dedicated LCI devices and MPICH VCIs can separate communication contexts while continuing to use the same physical InfiniBand port. [\[1\]](https://doi.org/10.1145/3712285.3759881) [\[3\]](https://arxiv.org/abs/2005.00263)

Yan and Snir evaluated process-based message rate, multithreaded message rate, and multithreaded bandwidth on Expanse and Delta. Their evaluation also examined communication primitives and application workloads. The present study uses the shared and dedicated resource configurations to investigate the coexistence of latency-sensitive probes and bulk traffic. Zhang et al. previously characterized interference among RDMA flows on shared network interfaces and studied pacing and rate control. Here, the experimental intervention is resource allocation within one process per node. The measured RTT includes both library and network delays. [\[1\]](https://doi.org/10.1145/3712285.3759881) [\[4\]](https://arxiv.org/abs/1905.04437)

## 3. Reproduction of the SC 2025 Evaluation

### 3.1. Reproduction Methodology

The NHPC reproduction adapted Figures 3–5 from the LCI paper using the archived LCW benchmark, an LCI libibverbs build, and MPICH CH4/UCX. The process-based and multithreaded message-rate tests used 8 B active messages. The bandwidth test used matched send and receive operations with ten threads within one socket. The reproduction ran on compute01 and compute05. Each of the 78 conditions underwent payload validation and an excluded warmup, followed by six measured launches. NHPC provided two ten-core sockets per node and a 40 Gb/s signaling rate. The original Expanse configuration provided 128 cores per node and two 50 Gb/s links. [\[1\]](https://doi.org/10.1145/3712285.3759881) [\[2\]](https://doi.org/10.5281/zenodo.16930346) [Reproduction methods](../README.md)

### 3.2. Reproduction Results

The two libraries achieved comparable process-based message rates in the adapted sweep. At ten threads, LCI and MPI achieved approximately 679,000 and 143,000 messages/s with shared resources and 2.36 million and 1.98 million messages/s with dedicated resources, respectively. LCI achieved 3.94 GB/s with a shared device at a 64 KiB message size. At 1 MiB, dedicated LCI and MPI achieved 3.74 and 3.59 GB/s, respectively, under the original ping-pong throughput definition. Dedicated MPI throughput fell to 26,819 messages/s at 20 threads. Section 6.2 discusses this observation. [Reproduction statistics](../results/processed/statistics.csv)

## 4. Experimental Methodology

### 4.1. Hypotheses and Experimental Controls

The first hypothesis was that active bulk communication would increase the median, 95th-percentile (p95), and 99th-percentile (p99) RTT of small probes. The second was that dedicating communication resources would reduce the extent of this interference. Because the configurations shared a physical link, residual delay was expected under load. The experiment compared zero-worker baselines, idle-worker controls, and active-worker conditions. Comparisons at similar delivered bulk rates were used to assess how RTT varied with resource allocation and worker count.

### 4.2. Mixed-Traffic Benchmark

Each node hosted one rank. Rank 0 recorded an RTT by reading its local monotonic raw clock immediately before posting a probe and after completing receipt of the echo. Each rank validated the relevant completion metadata and compared the received payload with the expected sequence and byte pattern. Rank 0 performed its payload comparison after recording the end timestamp. Each launch included 2,000 warmup exchanges and 10,000 measured exchanges. Samples were stored in a preallocated array and emitted after measurement.

Bulk workers on rank 1 sent data to rank 0, in the same direction as the probe replies. Each worker used a bounded nonblocking operation and completed it before reusing its request or buffer. For 64 KiB messages, each worker pair used a 16-tag window and acknowledged completion before tag reuse. This bounded the number of eager deliveries awaiting consumption and preserved matching across concurrent pollers. The 1 MiB transfers used the library's rendezvous path, and LCI workers registered their 1 MiB buffers before measurement. The receiver validated bulk completion lengths and sequence numbers, with a payload sentinel or full payload check as appropriate.

Each worker pair completed at least two bulk transfers before probe warmup and advanced its receive counter in both halves of the measurement window. Rank 0 issued a stop message, the bulk senders transmitted terminal records, and both ranks joined their workers before releasing communication resources. Delivered bulk throughput was calculated from payload bytes received within the probe measurement interval. Workers in the idle control were pinned and waited on a condition variable. [Benchmark methodology](../docs/methodology.md)

### 4.3. Platform, Resource Mapping, and Analysis

**Table 1. Experimental platform and configuration.**

| Item | Configuration |
| --- | --- |
| Hosts | compute01 and compute02 on an exclusive PBS allocation |
| CPUs | Two Intel Xeon E5-2630 v4 sockets per node, ten physical cores per socket |
| Affinity | Probe on CPU 0 and up to eight workers on CPUs 1–8, all on the NIC-local NUMA node |
| Network | One 4× QDR InfiniBand port per node, 40 Gb/s signaling and 32 Gb/s after line coding |
| LCI | Archived 2.0.0-dev with libibverbs, with thread domains, ODP, and prefetch disabled |
| MPI | MPICH 4.3.0 CH4/UCX 1.17.0, inter-node rc_verbs, GCC 9.3.1 |
| Resources | One resource in shared mode and a distinct device or VCI for each communicating pair, including the probe, in dedicated mode |
| Workloads | 8, 64, and 256 B probes, 1, 2, 4, or 8 active workers, 1 MiB or 64 KiB bulk payloads, zero-worker baselines, and eight-worker idle controls |

A pilot that used reserved MPIX Stream VCIs stalled during UCX initialization. The main campaign assigned VCIs through communicators and verified the mapping from the request-pool identifiers of live inter-node receives. LCI device identifiers were recorded per rank. The 18-case pilot verified resource mapping, affinity, traffic overlap, termination, and sample validity. [\[5\]](https://arxiv.org/abs/2208.13707) · [Experiment log](../docs/experiment-log.md) · [Transport validation](../extension/logs/transport-validation.txt)

Six independently launched repetitions were organized into seeded, shuffled blocks. The zero-worker baseline was equivalent across resource layouts and was measured once per library and probe size in each repetition. For each condition, the analysis reports the mean of the six per-launch statistics. Figure error bars show one sample standard deviation across launches. Slowdown was calculated within each block by dividing the loaded statistic by the corresponding zero-worker statistic for the same library and probe size. Pooled empirical survival curves are reported separately from these per-launch estimates. [Analysis audit](../extension/results/processed/campaign/audit.json)

## 5. Results

PBS job 31411 completed 684 launches across 114 conditions, with six launches per condition and 10,000 RTTs per launch. The campaign comprised 324 primary launches, 288 secondary active launches, and 72 idle-control launches. All samples passed the audit of placement, overlap, resource mapping, and valid timing records. The binary hashes matched those from the successful pilot. [Campaign audit](../extension/results/processed/campaign/audit.json)

### 5.1. Baseline and Idle-Worker Controls

MPI had lower baseline median and p99 RTT at all three probe sizes (Figure 1). For the 64 B probe, the median was 3.90 µs for LCI and 3.21 µs for MPI, and the corresponding p99 was 8.01 and 3.99 µs. Across the 12 idle conditions, the mean paired ratios to the zero-worker baseline ranged from 0.996 to 1.027 for median RTT and from 0.836 to 1.055 for p99. Across the active conditions, the corresponding ranges were 1.83–977.91 for median RTT and 1.77–1,823.01 for p99.

![Figure 1. Baseline RTT for 8, 64, and 256 B probes.](../extension/results/plots/01-baseline.png)

### 5.2. Interference Under 1 MiB Bulk Transfers

Median and p99 RTT increased with worker count for each shared-resource configuration (Figures 2 and 3). For the 64 B probe, shared MPI p99 was 512 µs with one worker, 2,523 µs with two workers, and 6,907 µs with eight workers. The corresponding shared LCI values were 277, 544, and 2,129 µs. With eight workers and dedicated resources, mean p99 was 19.8 µs for MPI and 22.2 µs for LCI. These values represented mean paired slowdowns of 4.97 and 2.77 relative to the respective zero-worker baselines.

**Table 2. Mean per-launch latency statistics and delivered bulk throughput for a 64 B probe with eight 1 MiB workers. Each value summarizes six launches.**

| Configuration | Median (µs) | p95 (µs) | p99 (µs) | Bulk (Gb/s) |
| --- | ---: | ---: | ---: | ---: |
| LCI shared | 1,062.84 | 1,945.39 | 2,129.28 | 31.689 |
| LCI dedicated | 16.31 | 20.45 | 22.21 | 31.711 |
| MPI shared | 2,925.49 | 5,531.31 | 6,907.40 | 31.540 |
| MPI dedicated | 16.43 | 18.15 | 19.81 | 31.532 |

At this operating point, the ratio of mean shared p99 to mean dedicated p99 was 95.9 for LCI and 348.6 for MPI. Delivered bulk throughput changed by less than 0.1% for either library. Across all 12 primary active conditions per library, the mean paired dedicated-to-shared ratios for p95 and p99 were below one. [Trial statistics](../extension/results/processed/campaign/trials.csv) · [Condition summary](../extension/results/processed/campaign/summary.csv)

![Figure 2. Median RTT by resource allocation, probe size, and number of 1 MiB bulk workers.](../extension/results/plots/02-median-load.png)

![Figure 3. The 99th-percentile RTT by resource allocation, probe size, and number of 1 MiB bulk workers.](../extension/results/plots/03-p99-load.png)

![Figure 4. Delivered payload throughput for 1 MiB bulk transfers. The dotted line denotes the 32 Gb/s post-encoding reference.](../extension/results/plots/07-bulk-throughput.png)

### 5.3. Interference Under 64 KiB Bulk Transfers

Under shared allocation, LCI had lower median and p99 RTT in all 12 matched 1 MiB conditions, and MPI had lower median and p99 in all 12 matched 64 KiB conditions. For a 64 B probe with eight 64 KiB workers, dedicating resources reduced p99 from 1,890.9 to 24.0 µs for LCI and from 1,476.1 to 19.1 µs for MPI. The delivered rates remained close to 31.5 Gb/s. For the same probe with one 64 KiB worker, dedicated MPI resources increased bulk throughput from 20.41 to 25.37 Gb/s while reducing p99 from 65.75 to 10.60 µs.

Under dedicated allocation, MPI had lower absolute p99 in all 24 matched active comparisons and lower median RTT in 21. LCI had a smaller baseline-relative dedicated p99 slowdown in all 24 comparisons. Its zero-worker p99 was higher at each probe size. Across both bulk sizes, the mean paired dedicated-to-shared ratio was below one for p95 and p99 in all 48 comparisons and for median RTT in 47. [Secondary results](../docs/results-summary.md) · [Paired contrasts](../extension/results/processed/campaign/contrasts.csv)

## 6. Discussion

### 6.1. Throughput and Latency Interference

The highest observed payload rate was 31.898 Gb/s, near the post-encoding limit of 32 Gb/s. At the 64 B probe size, shared MPI delivered 31.58 Gb/s with two 1 MiB workers. Increasing the worker count to eight raised p99 from 2.52 to 6.91 ms at a comparable delivered rate. The dedicated configurations also delivered comparable bulk rates with substantially lower probe RTT. Together with the small changes in the idle controls, these observations support an association between latency interference and contention in the active shared communication path. Residual slowdown under dedicated allocation indicates that some interference persisted when communication contexts were separated. [\[6\]](https://www.infinibandta.org/wp-content/uploads/2023/01/Keysight_Infiniband_NDR_ATD_MOI_V1.1.pdf)

### 6.2. RTT Distribution and Exceptional Observations

For the 64 B probe and eight 1 MiB workers, shared LCI achieved a mean estimated bulk serialization interval of 264.7 µs per message. After subtracting the matched baseline median, an average of 98.75% of the RTTs lay in bands centered on one to eight integer multiples of this interval. Each trial used a band half-width equal to 7% of its estimated interval. At a comparable delivered rate, the dedicated LCI trials had zero RTTs in those positive-multiple bands. The clustering is consistent with probes waiting behind bulk transfers along the shared path. The measurements leave the location of the queue unresolved. [Serialization analysis](../extension/results/processed/campaign/serialization-bands.csv)

The shared LCI condition with a 64 B probe and one 1 MiB worker exhibited substantial variation in median RTT. Five trial medians were between 9.54 and 10.95 µs, while the sixth was 267.62 µs. The trial p99 values remained between 277.04 and 277.59 µs. A change in which mode contained the 50th percentile accounted for the median variation. This condition was the sole case with a mean paired dedicated-to-shared median ratio above one, at 1.021. The largest retained campaign RTT was 51.24 ms in a shared MPI trial with eight 1 MiB workers. The condition's mean p99 was 6.91 ms, with a standard deviation of 0.16 ms across launches. The specific cause of the maximum remains unresolved.

![Figure 5. Empirical survival curves for 64 B probe RTTs. Each curve pools 60,000 observations across six launches.](../extension/results/plots/06-rtt-distribution.png)

The 20-thread dedicated MPI throughput drop in the original reproduction arose under a separate workload. All six 20-thread rates were below 32,000 messages/s, while all six 16-thread rates exceeded 2.38 million messages/s. Both configurations crossed sockets. The reproduction verified the process-level VCI count, and the per-worker mapping remains unmeasured. These observations constrain explanations for the throughput drop, whose mechanism remains unresolved. [Original reproduction diagnostic](../docs/reproduction-anomaly.md)

## 7. Threats to Validity

The study used one node pair, one QDR fabric, and one software stack. Each repetition restarted the processes, and all repetitions shared the same PBS allocation. The main workload was unidirectional and used one outstanding API transfer per worker. Comparisons across 64 KiB and 1 MiB conditions also incorporate differences in the transfer protocol.

The delivered rate was derived from receiver-side payload counters. Time spent waiting on locks, NIC queue occupancy, port counters, and CPU and memory activity remain unmeasured. Dedicated allocation changes both the library progress configuration and its use of network queues or UCX workers, which limits attribution of the measured effect to any single component. The idle control estimates the effect of pinned workers and allocated channels when workers are asleep. Estimating CPU-only interference would require an active control without bulk communication. [\[6\]](https://www.infinibandta.org/wp-content/uploads/2023/01/Keysight_Infiniband_NDR_ATD_MOI_V1.1.pdf) [Detailed limitations](../docs/limitations.md)

## 8. Conclusion and Future Work

Concurrent bulk communication increased median and tail RTT for LCI and MPI on the tested QDR platform. Allocating dedicated communication resources reduced mean paired p95 and p99 across all 48 matched bulk conditions. At high concurrency with 1 MiB transfers, it reduced p99 from milliseconds to tens of microseconds while sustaining comparable bulk throughput. The relative performance of the two libraries depended on bulk message size, resource allocation, and the use of absolute or baseline-relative latency.

Future work could replicate the measurements across node pairs and fabric generations, vary the offered bulk rate and number of outstanding operations, and include an active CPU-only control. Instrumenting port, NIC, and CPU counters could help distinguish progress delays from network queueing. A separate investigation of the original 20-thread throughput drop could verify per-worker request mapping and control socket placement.

## References

1. Jiakun Yan and Marc Snir. *LCI: A Lightweight Communication Interface for Efficient Asynchronous Multithreaded Communication*. SC 2025. [DOI 10.1145/3712285.3759881](https://doi.org/10.1145/3712285.3759881)
2. Jiakun Yan and Marc Snir. *SC 2025 LCI Artifact*. Zenodo, 2025. [DOI 10.5281/zenodo.16930346](https://doi.org/10.5281/zenodo.16930346)
3. Rohit Zambre, Aparna Chandramowlishwaran, and Pavan Balaji. *How I Learned to Stop Worrying About User-Visible Endpoints and Love MPI*. ICS 2020. [arXiv 2005.00263](https://arxiv.org/abs/2005.00263)
4. Yiwen Zhang, Yue Tan, Brent Stephens, and Mosharaf Chowdhury. *RDMA Performance Isolation With Justitia*. 2019. [arXiv 1905.04437](https://arxiv.org/abs/1905.04437)
5. Hui Zhou, Ken Raffenetti, Yanfei Guo, and Rajeev Thakur. *MPIX Stream: An Explicit Solution to Hybrid MPI+X Programming*. EuroMPI/USA 2022. [arXiv 2208.13707](https://arxiv.org/abs/2208.13707)
6. Keysight Technologies. *InfiniBand NDR Active Time Domain Testing Method of Implementation*. Table 52, InfiniBand link data rates. [IBTA document](https://www.infinibandta.org/wp-content/uploads/2023/01/Keysight_Infiniband_NDR_ATD_MOI_V1.1.pdf)

## Appendix A. Reproducibility

The experiment depends on the documented MPI, UCX, and LCI installations. The submission script stages the source and experiment matrix and compiles both executables in the PBS allocation. The placement wrapper validates physical rank placement and pins probe and worker threads to the available NIC-local cores. Successful pilot completion is required before submitting the main campaign. The recorded results can be regenerated by collecting the original PBS job data and running the analysis from the local checkout.

```bash
bash extension/scripts/submit.sh pilot
# Submit after validating the pilot.
bash extension/scripts/submit.sh campaign

bash extension/scripts/collect.sh 31411.master.local
run=extension/results/raw/31411.master.local
out=extension/results/processed/campaign
python3 extension/analysis/summarize.py "$run" "$out"
python3 extension/analysis/plot.py "$run" "$out" extension/results/plots
python3 report/build_pdf.py report/final-report.md report/final-report.pdf
```

The NHPC project directory retains the experiment snapshot, binaries, raw RTT samples, runtime settings, and validation records. The repository contains the source, configuration, statistical tables, plots, and audit. To process a new campaign, use the job ID returned by PBS. [Reproduction instructions](../extension/README.md) · [Analysis audit](../extension/results/processed/campaign/audit.json)
