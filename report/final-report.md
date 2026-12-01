# Communication Resource Isolation on InfiniBand

**From Small-Message Latency to Pipeline-Parallel Training with LCI and MPI**

Jashandeep Singh · IMT2024022 · Networking in High Performance Computing · December 2026

## Abstract

Latency-sensitive and bulk messages can compete for communication resources within the same process. This study evaluates whether dedicating those resources reduces small-message round-trip time (RTT) under concurrent bulk transfers. The experiment compares the Lightweight Communication Interface (LCI) over libibverbs with MPICH over UCX on two InfiniBand compute nodes. Across 114 conditions and six independent launches per condition, the campaign recorded 6.84 million RTT samples. With a 64 B probe and eight workers transferring 1 MiB messages, dedicated resources reduced the mean per-trial 99th-percentile RTT from 2,129.28 to 22.21 µs for LCI and from 6,907.40 to 19.81 µs for MPI. All four configurations delivered between 31.5 and 31.7 Gb/s of bulk payload at this operating point. The relative performance of the libraries depended on the bulk message size and resource allocation. Under the tested conditions, resource separation substantially reduced tail latency at comparable bulk throughput. In an eight-microbatch synthetic 1F1B pipeline, dedicated LCI improved step throughput by 1.32× at 1 MiB and 1.63× at 4 MiB, and the corresponding MPI layouts were within 0.1%. LCI layout changes were below 0.3% across seven real CPU MLP cases. A small MPI case improved by 1.8%. At 16 KiB, pipelining the real MLP improved training by 1.27× for shared LCI and 1.24× for shared MPI over serialized execution. In a separate synthetic control, isolating activation-direction bulk traffic improved the training interval by up to 1.33× for LCI and 1.94× for MPI.

**Keywords** · InfiniBand, LCI, MPI, latency interference, pipeline parallelism, neural network training

## 1. Introduction

Multithreaded communication runtimes may exchange small control messages while transferring large application buffers. These operations can share software progress paths and network interface resources. A high aggregate transfer rate can therefore coexist with substantial delays for individual control messages. Characterizing this interference requires measuring both the distribution of probe RTTs and the bulk traffic delivered during the same interval.

This NHPC course project extends a reproduction of the SC 2025 evaluation by Yan and Snir. It compares LCI and MPICH under shared and dedicated resource configurations, varies the number of bulk workers, and measures median and tail RTT alongside delivered payload throughput. The primary question is whether resource separation lowers RTT under load while maintaining bulk throughput. Secondary questions concern the relative performance of the libraries, the effect of idle workers, and the evidence for contention along the shared communication path. [\[1\]](https://doi.org/10.1145/3712285.3759881)

The application study asks whether reducing communication delay reduces pipeline stage stalls and changes complete training-step time. It separates the effect of pipeline scheduling, the use of both communication directions, and the assignment of logical communication resources. The tests include a configurable synthetic workload and a small two-stage CPU neural network.

## 2. Background and Related Work

LCI exposes devices and completion objects for asynchronous multithreaded communication. In its libibverbs backend, a device is associated with verbs queue pairs, completion queues, and receive resources. In MPICH CH4, a virtual communication interface (VCI) provides communication state and a progress context. With the UCX network module, each VCI maps to a UCX worker. Dedicated LCI devices and MPICH VCIs can separate communication contexts while continuing to use the same physical InfiniBand port. [\[1\]](https://doi.org/10.1145/3712285.3759881) [\[3\]](https://arxiv.org/abs/2005.00263)

Yan and Snir evaluated process-based message rate, multithreaded message rate, and multithreaded bandwidth on Expanse and Delta. Their evaluation also examined communication primitives and application workloads. The present study uses the shared and dedicated resource configurations to investigate the coexistence of latency-sensitive probes and bulk traffic. Zhang et al. previously characterized interference among RDMA flows on shared network interfaces and studied pacing and rate control. Here, the experimental intervention is resource allocation within one process per node. The measured RTT includes both library and network delays. [\[1\]](https://doi.org/10.1145/3712285.3759881) [\[4\]](https://arxiv.org/abs/1905.04437)

## 3. Reproduction of the SC 2025 Evaluation

### 3.1. Reproduction Methodology

The reproduction adapted Figures 3–5 from the LCI paper using the archived LCW benchmark, an LCI libibverbs build, and MPICH CH4/UCX. The process-based and multithreaded message-rate tests used 8 B active messages. The bandwidth test used matched send and receive operations with ten threads within one socket. The reproduction ran on compute01 and compute05. Each of the 78 conditions underwent payload validation and an excluded warmup, followed by six measured launches. The compute cluster provided two ten-core sockets per node and a 40 Gb/s signaling rate. The original Expanse configuration provided 128 cores per node and two 50 Gb/s links. [\[1\]](https://doi.org/10.1145/3712285.3759881) [\[2\]](https://doi.org/10.5281/zenodo.16930346) [Reproduction methods](../README.md)

### 3.2. Reproduction Results

The two libraries achieved comparable process-based message rates in the adapted sweep. At ten threads, LCI and MPI achieved approximately 679,000 and 143,000 messages/s with shared resources and 2.36 million and 1.98 million messages/s with dedicated resources, respectively. LCI achieved 3.94 GB/s with a shared device at a 64 KiB message size. At 1 MiB, dedicated LCI and MPI achieved 3.74 and 3.59 GB/s, respectively, under the original ping-pong throughput definition. Dedicated MPI throughput fell to 26,819 messages/s at 20 threads. Section 6.2 discusses this observation. [Reproduction statistics](../results/processed/statistics.csv)

![Figure R1. Adapted paper Figure 3. Process-based message rate.](../results/plots/figure3.png)

![Figure R2. Adapted paper Figure 4. Multithreaded message rate.](../results/plots/figure4.png)

![Figure R3. Adapted paper Figure 5. Multithreaded bandwidth under the original ping-pong definition.](../results/plots/figure5.png)

## 4. Mixed-Message Experimental Methodology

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

## 5. Mixed-Message Results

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

## 6. Mixed-Message Discussion

### 6.1. Throughput and Latency Interference

The highest observed payload rate was 31.898 Gb/s, near the post-encoding limit of 32 Gb/s. At the 64 B probe size, shared MPI delivered 31.58 Gb/s with two 1 MiB workers. Increasing the worker count to eight raised p99 from 2.52 to 6.91 ms at a comparable delivered rate. The dedicated configurations also delivered comparable bulk rates with substantially lower probe RTT. Together with the small changes in the idle controls, these observations support an association between latency interference and contention in the active shared communication path. Residual slowdown under dedicated allocation indicates that some interference persisted when communication contexts were separated. [\[6\]](https://www.infinibandta.org/wp-content/uploads/2023/01/Keysight_Infiniband_NDR_ATD_MOI_V1.1.pdf)

### 6.2. RTT Distribution and Exceptional Observations

For the 64 B probe and eight 1 MiB workers, shared LCI achieved a mean estimated bulk serialization interval of 264.7 µs per message. After subtracting the matched baseline median, an average of 98.75% of the RTTs lay in bands centered on one to eight integer multiples of this interval. Each trial used a band half-width equal to 7% of its estimated interval. At a comparable delivered rate, the dedicated LCI trials had zero RTTs in those positive-multiple bands. The clustering is consistent with probes waiting behind bulk transfers along the shared path. The measurements leave the location of the queue unresolved. [Serialization analysis](../extension/results/processed/campaign/serialization-bands.csv)

The shared LCI condition with a 64 B probe and one 1 MiB worker exhibited substantial variation in median RTT. Five trial medians were between 9.54 and 10.95 µs, while the sixth was 267.62 µs. The trial p99 values remained between 277.04 and 277.59 µs. A change in which mode contained the 50th percentile accounted for the median variation. This condition was the sole case with a mean paired dedicated-to-shared median ratio above one, at 1.021. The largest retained campaign RTT was 51.24 ms in a shared MPI trial with eight 1 MiB workers. The condition's mean p99 was 6.91 ms, with a standard deviation of 0.16 ms across launches. The specific cause of the maximum remains unresolved.

![Figure 5. Empirical survival curves for 64 B probe RTTs. Each curve pools 60,000 observations across six launches.](../extension/results/plots/06-rtt-distribution.png)

The 20-thread dedicated MPI throughput drop in the original reproduction arose under a separate workload. All six 20-thread rates were below 32,000 messages/s, while all six 16-thread rates exceeded 2.38 million messages/s. Both configurations crossed sockets. The reproduction verified the process-level VCI count, and the per-worker mapping remains unmeasured. These observations constrain explanations for the throughput drop, whose mechanism remains unresolved. [Original reproduction diagnostic](../docs/reproduction-anomaly.md)

## 7. Mixed-Message Threats to Validity

The study used one node pair, one QDR fabric, and one software stack. Each repetition restarted the processes, and all repetitions shared the same PBS allocation. The main workload was unidirectional and used one outstanding API transfer per worker. Comparisons across 64 KiB and 1 MiB conditions also incorporate differences in the transfer protocol.

The delivered rate was derived from receiver-side payload counters. Time spent waiting on locks, NIC queue occupancy, port counters, and CPU and memory activity remain unmeasured. Dedicated allocation changes both the library progress configuration and its use of network queues or UCX workers, which limits attribution of the measured effect to any single component. The idle control estimates the effect of pinned workers and allocated channels when workers are asleep. Estimating CPU-only interference would require an active control without bulk communication. [\[6\]](https://www.infinibandta.org/wp-content/uploads/2023/01/Keysight_Infiniband_NDR_ATD_MOI_V1.1.pdf) [Detailed limitations](../docs/limitations.md)

## 8. Pipeline-Parallel Training

The pipeline tests whether logical allocation changes how long a stage waits for its inputs and how much useful training it completes. Activations travel from node A to node B. Their gradients travel from node B to node A. Most pipeline cases use equal tensor sizes in both directions. This differs from the mixed-message benchmark, where probe replies and several bulk workers competed in the same direction. Each pipeline stream has at most one outstanding local request. The direction control changes only whether the reverse exchange is active, while the serialized pipeline control keeps both directions and changes whether different microbatches can overlap.

### 8.1. Scheduling and Computation

The pipeline uses the non-interleaved one-forward, one-backward (1F1B) schedule described by Narayanan et al. Stage A warms up with one forward. It alternates the next forward with the previous backward, then drains the last backward. Stage B processes each forward and backward in order. The activation receive completes before stage B uses it, and the corresponding gradient receive completes before stage A's backward pass. The scheduler preposts receives where dependencies allow. The benchmark keeps each microbatch's communication buffers and saved activations through completion. The serialized control runs each forward/backward chain before stage A starts the next one. [\[7\]](https://arxiv.org/abs/2104.04473)

The synthetic workload uses a local clock-bounded busy-wait per compute action, with independent durations for the two stages and passes. The real workload is an FP32 CPU multilayer perceptron. Stage A owns two dense layers with ReLU activations, and stage B owns the dense output layer and mean squared error. It uses deterministic initial parameters, generated inputs, and generated targets. The model accumulates gradients using the complete minibatch's loss normalization and applies one SGD update per completed step at a learning rate of 0.025.

![Figure 6. The two stages use the same physical InfiniBand links under both logical resource layouts.](../extension/pipeline/results/plots/01-architecture.png)

### 8.2. Communication Resources and Validation

The primary tests ran on compute01 and compute02, each with dual ten-core Intel Xeon E5-2630 v4 sockets and one 4× QDR InfiniBand port. Each rank used CPU 0 for the stage and CPU 1 for communication progress, both on the NIC-local NUMA node. LCI used the archived libibverbs build. MPI used MPICH 4.3.0 CH4/UCX 1.17.0 with inter-node RC verbs. Both builds used GCC 9.3.1.

LCI mapped the two streams to one device in shared mode and two distinct device IDs in dedicated mode. Each stream used a separate software completion object in both layouts. LCI used 65,664 B packets and 2,048 packet buffers for the pipeline, carried messages through 64 KiB on the eager path, and registered backing slabs for larger messages. MPICH routed shared traffic through VCI 0. The dedicated configuration selected communicators through live receive request-pool IDs and verified activation VCI 1 and gradient VCI 2. The pipeline checked pending production receive pools again when a live request was available. Both backends used the same schedule, buffers, two cores, and request limit.

Pilot job `34039.master.local` passed 36 launches. The audit checked physical rank placement, CPU affinity, transport, tensor matching, resource mapping, and timestamp order. The synthetic pilot compared complete tensor payloads. The CPU pilot compared full-batch FP64 forward outputs, loss, activation gradients, accumulated parameter gradients, and updated parameters with the distributed FP32 workload over multiple updates. The largest absolute differences across the tested shapes were 1.18 × 10⁻⁷ for outputs, 2.40 × 10⁻⁹ for loss, 7.86 × 10⁻¹⁰ for activation gradients, 1.44 × 10⁻⁸ for accumulated parameter gradients, and 5.73 × 10⁻⁸ for updated parameters. The portable test also checked numerical gradients by finite differences. [Pilot audit](../extension/pipeline/results/processed/34039.master.local/audit.json)

In the shared LCI 64 KiB pilot, the two local request streams overlapped for a mean of 36.5 µs per step at stage A and 11.3 µs at stage B. Computation coincided with an outstanding request for 352.8 and 221.2 µs per step, respectively. These are descriptive results from six steps in one launch. [Pilot launch statistics](../extension/pipeline/results/processed/34039.master.local/launches.csv)

![Figure 7. A measured four-microbatch step in the LCI shared pilot. Purple and green show backward and forward computation, orange shows dependency waits, and blue shows outstanding local requests. The ranks have separate time axes.](../extension/pipeline/results/plots/02-timeline.png)

### 8.3. Main Experiments and Timing

The primary trials used six independently launched, seeded and shuffled blocks. Each launch included 15 excluded warmup steps and 120 measured steps. Synthetic cases spanned 1 KiB to 4 MiB tensors, two to 32 microbatches, 0 to 500 µs per computation action, stage imbalance, and unequal activation and gradient sizes. The real MLP used 1, 16, 64, and 256 KiB boundaries. The default sweep used eight microbatches of 8, 32, 64, or 128 samples, respectively. The 16 KiB case also used two and 16 microbatches and an eight-microbatch serialized control. The direction-only diagnostic used 64 KiB and 1 MiB messages.

The primary step time is the larger of the two local durations from stage dispatch through transfer completion, model update where applicable, and the end-of-step barrier. Reported payload and training rates use the fixed amount of measured work divided by elapsed time. A local stage wait begins at the action and ends when the required receive completes if it is still outstanding. It can include peer readiness and software progress. Send latency is an API post-to-observed-completion duration. Overlap means outstanding local request windows overlap with each other or with computation. Wire-level timing would require synchronization or transport instrumentation. All summaries and paired ratios use independent launches as the units, and figure error bars show one standard deviation across launches or paired blocks as applicable. [Pipeline methodology](../docs/pipeline-methodology.md)

A separate secondary control keeps the synthetic workload fixed at eight 64 KiB microbatches with 50 µs per computation action. It pins a third worker to core 2 on the same NUMA node. Passive conditions leave the third worker without network work. The CPU-only condition runs a cache-local integer workload. The bulk conditions add eight 1 MiB transfers per step in the activation or gradient direction, using a shared or separate logical resource for the background stream. The suite measures the primary training interval through local pipeline completion and records the outer step including background drain separately. [Background controls](../docs/pipeline-methodology.md)


## 9. Pipeline Results

### 9.1. Synthetic Pipeline

PBS job `34040.master.local` passed all 480 independent launches across 20 cases and four library/layout combinations. The audit covered 57,600 measured steps and verified the pilot binaries, software stack, node order, CPU placement, tensor sequence, and timing constraints. Table 3 shows the 1 MiB operating point with eight microbatches and 50 µs per action. [Audit and condition statistics](../extension/pipeline/results/processed/34040.master.local/audit.json) · [Paired contrasts](../extension/pipeline/results/processed/34040.master.local/contrasts.csv)

**Table 3. Synthetic 1 MiB, eight-microbatch 1F1B pipeline.** Step time is the mean ± sample SD over six launches. Wait and send values are means of per-launch statistics.

| Layout | Step (ms) | Microbatches/s | Wait A/B (ms per step) | Send p99 A/G (µs) |
| --- | ---: | ---: | ---: | ---: |
| LCI shared | 4.491 ± 0.002 | 1,781 | 3.664 / 3.167 | 443.8 / 445.7 |
| LCI dedicated | 3.394 ± 0.001 | 2,357 | 2.567 / 2.237 | 289.3 / 288.3 |
| MPI shared | 3.291 ± 0.001 | 2,431 | 2.466 / 2.140 | 281.4 / 280.8 |
| MPI dedicated | 3.289 ± 0.001 | 2,432 | 2.465 / 2.140 | 281.6 / 281.8 |

LCI's dedicated layout gave a paired step-time speedup of 1.323× at 1 MiB and 1.626× at 4 MiB. It was faster in all six blocks at both sizes. At 1 MiB, the activation send p95 fell from 442.0 to 286.3 µs and the gradient send p95 from 442.8 to 285.8 µs. The summed local stage waits fell by 1.097 ms on A and 0.930 ms on B. At 4 MiB, send p99 fell from about 2.03 to 1.09 ms in either direction. MPI's paired speedup was 1.001× at 1 MiB and 1.000× at 4 MiB, with closely matched waits and send tails. MPI shared was slightly faster than LCI dedicated at both large sizes.

![Figure 8. Complete synthetic step time and useful microbatch rate across the symmetric tensor sweep.](../extension/pipeline/results/plots/03-synthetic-size.png)

The LCI benefit at 1 MiB increased from 1.148× at two microbatches to 1.382× at 32. It remained visible under stage imbalance, at 1.132× with stage A heavier and 1.083× with stage B heavier. At one 1 MiB boundary and one 64 KiB boundary, speedups were within 0.12% of unity for LCI. At 500 µs of computation per action, both layouts took about 11.3 ms per step at 1 MiB and the speedup was within 0.05% of unity for either library. At 64 KiB and 50 µs of compute, LCI activation send p95 improved from 12.9 to 11.5 µs while total step time grew from 1.259 to 1.268 ms and both stages waited longer. The 64 KiB, zero-compute case showed a 3.0% decrease in LCI's paired speed ratio and a 1.4% increase in MPI's. With 32 microbatches at 1 MiB, MPI's dedicated speed ratio fell to 0.969×, with about 0.50 ms more local dependency time on each stage.

![Figure 9. Microbatch throughput at 1 MiB and activation wait across the tensor sweep.](../extension/pipeline/results/plots/04-microbatches-and-wait.png)

![Figure 10. Local completion p95 for activation and gradient sends.](../extension/pipeline/results/plots/05-send-tails.png)

![Figure 11. Paired shared time divided by dedicated time at two tensor sizes and three compute durations.](../extension/pipeline/results/plots/06-paired-speedup.png)

The serialized 1 MiB control isolates the scheduling effect. With the shared layout held fixed, 1F1B accelerated the step by 1.359× for LCI and 1.828× for MPI. With the dedicated layout held fixed, the ratios were 1.800× and 1.831×. Shared and dedicated step times in the serialized control differed by about 0.1% for both libraries. At 1 MiB under shared 1F1B, the synthetic work occupied 18.0% of the two stage CPUs' step time for LCI and 24.6% for MPI. LCI dedicated raised occupation to 23.8% by shortening the step while leaving compute work fixed. At 1 MiB under 1F1B, both streams were outstanding together on each rank in every measured step. The LCI shared and dedicated layouts had nearly the same compute-overlap time, about 0.76 ms on A and 0.80 ms on B. LCI still reduced total stage waiting and observed completion latency, with zero post retries at that operating point. The serialized schedule still allowed a preposted gradient receive to overlap an activation send on stage A, but stage B recorded no simultaneous request windows. These controls associate LCI's large-tensor benefit with overlapping requests whose completion times matter to stage dependencies. They leave the exact queue and protocol-level mechanism unresolved. [Matched scheduling controls](../extension/pipeline/results/processed/34040.master.local/matched-controls.csv)

![Figure 12. Local 1 MiB step time broken down into computation, dependency wait, end barrier, and remaining work.](../extension/pipeline/results/plots/07-stage-breakdown.png)


### 9.2. Real CPU Training

PBS job `34041.master.local` passed all 168 launches across seven MLP cases and four library/layout combinations, for 20,160 measured training steps. For each case the measured loss series was identical across the four configurations and all six repetitions. The 16 KiB 1F1B and serial cases also produced the same loss sequence. For that shape, mean loss over the first and last ten measured steps was 0.0900 and 0.0853. The curves fluctuate between minibatches from the deterministic fixture. [MLP audit](../extension/pipeline/results/processed/34041.master.local/audit.json) · [Loss records](../extension/pipeline/results/processed/34041.master.local/loss-series.csv)

**Table 4. Real MLP throughput with eight microbatches in 1F1B.** Values are mean thousands of samples per second across six launches.

| Boundary | LCI shared | LCI dedicated | MPI shared | MPI dedicated |
| --- | ---: | ---: | ---: | ---: |
| 1 KiB | 385.5 | 385.6 | 401.4 | 408.6 |
| 16 KiB | 79.6 | 79.5 | 79.9 | 79.8 |
| 64 KiB | 67.7 | 67.6 | 68.1 | 68.0 |
| 256 KiB | 21.7 | 21.6 | 21.6 | 21.7 |

Changing the layout moved mean LCI paired step speed by less than 0.3% in every MLP case. For MPI, the 1 KiB case gave a 1.018× speedup in all six blocks. MPI's advantage was 0.4% at 16 KiB and two microbatches, and within 0.3% in the other cases. With eight microbatches at 16 KiB, LCI's dedicated layout lowered activation send p95 from 6.20 to 5.85 µs while the mean step stayed near 3.22 ms. At this case, stage B spent about 2.05 ms per step awaiting activations, compared with 17 to 29 µs spent awaiting gradients at stage A across the four configurations. Stage A used about 3.17 ms of forward and backward compute, while stage B used about 0.59 ms. The local waits reflect this imbalance and the pipeline dependencies. The tensor-size sweep also changes arithmetic and minibatch size.

The same 16 KiB shared-layout MLP step was 1.267× faster under 1F1B than in the serial control for LCI and 1.239× faster for MPI. Each scheduling benefit held in all six blocks. In this measured CPU workload, scheduling made a larger difference than assigning separate devices or VCIs. [MLP condition statistics](../extension/pipeline/results/processed/34041.master.local/conditions.csv) · [Matched controls](../extension/pipeline/results/processed/34041.master.local/matched-controls.csv)

![Figure 13. CPU MLP sample throughput by tensor size and by microbatch count at 16 KiB.](../extension/pipeline/results/plots/08-mlp-throughput.png)

![Figure 14. Measured MLP training loss by step. Each curve uses an identical sequence across libraries and layouts for that shape.](../extension/pipeline/results/plots/09-training-loss.png)


### 9.3. Direction and Workload Controls

The direction-control job `34042.master.local` passed 96 independent launches and 11,520 measured steps. With pipeline dependencies removed and both directions active at 1 MiB, shared LCI carried 29.86 Gb/s per direction, and shared MPI carried 30.24 Gb/s per direction. The individual direction rates were within about 2.1% of the corresponding one-direction tests. Dedicated resources changed the two-direction rates by about 0.1% or less. Summing the two payload rates gives approximately 59.7 and 60.5 Gb/s, respectively, across both directions. The 32 Gb/s post-encoding reference applies to each direction. [Direction-control audit](../extension/pipeline/results/processed/34042.master.local/audit.json) · [Direction contrasts](../extension/pipeline/results/processed/34042.master.local/matched-controls.csv)

The 64 KiB exchange lost more per-direction bandwidth when a reverse exchange was added. With sharing, activation throughput went from 24.52 to 13.08 Gb/s for LCI and from 23.64 to 20.90 Gb/s for MPI. The direction-only experiment can sustain concurrent large transfers in a shared logical layout. Together with the serialized and asymmetric controls, this points to the scheduling and request-completion pattern as an important qualifier for LCI's 1F1B benefit. The available measurements leave the precise implementation mechanism open.

![Figure 15. Payload throughput in the activation direction for dependency-free exchanges. The both-directions case also sends the same amount of payload in the reverse direction.](../extension/pipeline/results/plots/10-direction-control.png)


### 9.4. Controlled Background Interference

The background pilot `34043.master.local` passed 28 launches, and the six-block campaign `34044.master.local` passed all 168 launches and 20,160 measured steps. The idle buffer changed mean paired training time by at most 0.06% relative to no background buffer. The active CPU-only worker changed it by at most 0.25% relative to idle. In contrast, eight concurrent 1 MiB transfers sharing the activation resource increased training time over idle by 1.46–1.47× for LCI and 2.23× for MPI. The active bulk requests overlapped the pipeline's local request windows. [Background pilot audit](../extension/pipeline/results/processed/34043.master.local/audit.json) · [Campaign audit](../extension/pipeline/results/processed/34044.master.local/audit.json)

**Table 5. Background isolation with the pipeline streams' own shared layout fixed.** The training interval ends at local pipeline completion. Values use six launches per case.

| Bulk direction | Library | Shared bulk resource (ms) | Isolated bulk resource (ms) | Paired speedup |
| --- | --- | ---: | ---: | ---: |
| Activation | LCI | 1.842 | 1.383 | 1.332× |
| Activation | MPI | 2.468 | 1.269 | 1.945× |
| Gradient | LCI | 1.658 | 1.383 | 1.199× |
| Gradient | MPI | 2.327 | 1.258 | 1.849× |

The improvement held in all six blocks for both libraries and both bulk directions, including when the pipeline streams already used separate resources. With activation-direction bulk sharing and the pipeline's own layout shared, isolating the third stream cut MPI's activation send p95 from 282.6 to 51.8 µs and stage B's activation wait from 1.568 to 0.366 ms per step. For LCI, activation send p95 moved from 17.0 to 17.5 µs while stage B's wait fell from 0.927 to 0.463 ms. The two libraries therefore show different send-completion responses even as the dependency waits came down. In this suite the intervention isolates the high-volume background stream from the pipeline stream that travels in the same direction.

The fixed-work outer step also includes the time to finish all bulk traffic. In the activation-direction example with the pipeline layout shared, that duration fell from 2.437 to 2.407 ms for LCI and from 2.472 to 2.358 ms for MPI. Those differences are smaller than the training-interval effects because bulk work can continue after the pipeline finishes. This secondary case uses synthetic stage computation and a fixed injected traffic block. [Background condition statistics](../extension/pipeline/results/processed/34044.master.local/conditions.csv) · [Paired background comparisons](../extension/pipeline/results/processed/34044.master.local/matched-controls.csv)

![Figure 16. Training completion under matched idle, CPU-only, and background-traffic conditions. A and G indicate activation and gradient directions.](../extension/pipeline/results/plots/11-background.png)


## 10. Discussion and Threats to Validity

The mixed-message experiment and the pipeline experiment answer different questions. The probes experienced same-direction bulk interference, and the reported 95.9× and 348.6× p99 reductions describe those probes. The training pipeline carries mostly matched activation and gradient tensors in opposite directions and limits outstanding requests per stream. Scheduling alone can improve overlap and throughput. The synthetic results isolate an additional gain for LCI when both large directions are active and completion delays reach stage dependencies, while the measured CPU training spends much of that path on computation. Shorter send completion matters to the application when it shortens a dependency wait long enough to affect the end of the step.

The main campaigns used one QDR node pair, one archived LCI build and MPICH/UCX stack, a pinned polling core per rank, and one outstanding operation per stream. Repeated launches share the same hardware allocation. The real experiment uses a small CPU MLP and generated examples. Its sizes change both tensor bytes and arithmetic, and its end-of-step barrier is part of the declared timing interval. These settings limit generalization to other fabrics, library versions, multi-stage schedules, and accelerator workloads. Large synthetic transfers may switch network protocols. UCX chose the MPI protocols through its installed defaults. Distinguishing internal progress delays, fabric queuing, and actual on-wire overlap requires additional transport instrumentation.

## 11. Conclusion and Future Work

Concurrent bulk communication increased median and tail RTT for LCI and MPI on the tested QDR platform. Allocating dedicated communication resources reduced mean paired p95 and p99 across all 48 matched bulk conditions. At high concurrency with 1 MiB transfers, it reduced p99 from milliseconds to tens of microseconds while sustaining comparable bulk throughput. The relative performance of the two libraries depended on bulk message size, resource allocation, and the use of absolute or baseline-relative latency.

The synthetic pipeline shows when separating LCI devices can improve end-to-end step throughput. The largest observed paired gain was 1.63× at 4 MiB. The CPU training study instead shows that better scheduling can dominate resource allocation at smaller tensor sizes or when one stage's computation determines progress. When a third stream injected same-direction bulk traffic, isolating that stream reduced local stage waits and shortened synthetic training for both libraries. The observed effects apply to the workloads and stacks measured here.

Follow-up work could use instrumented verbs and UCX counters to locate queuing under overlapping large transfers, compare additional node pairs and fabrics, and test deeper or GPU-backed pipelines. The adapted paper's 20-thread MPI anomaly remains a separate investigation.

## AI Assistance

The author used OpenAI Codex to help implement and debug the experimental software, prepare and submit PBS jobs, audit and analyze measurements, generate figures, and edit this report. The numerical and benchmark outputs were recorded by the programs described here, and the source, configurations, and audit records accompany the report.

## References

1. Jiakun Yan and Marc Snir. *LCI: A Lightweight Communication Interface for Efficient Asynchronous Multithreaded Communication*. SC 2025. [DOI 10.1145/3712285.3759881](https://doi.org/10.1145/3712285.3759881)
2. Jiakun Yan and Marc Snir. *SC 2025 LCI Artifact*. Zenodo, 2025. [DOI 10.5281/zenodo.16930346](https://doi.org/10.5281/zenodo.16930346)
3. Rohit Zambre, Aparna Chandramowlishwaran, and Pavan Balaji. *How I Learned to Stop Worrying About User-Visible Endpoints and Love MPI*. ICS 2020. [arXiv 2005.00263](https://arxiv.org/abs/2005.00263)
4. Yiwen Zhang, Yue Tan, Brent Stephens, and Mosharaf Chowdhury. *RDMA Performance Isolation With Justitia*. 2019. [arXiv 1905.04437](https://arxiv.org/abs/1905.04437)
5. Hui Zhou, Ken Raffenetti, Yanfei Guo, and Rajeev Thakur. *MPIX Stream: An Explicit Solution to Hybrid MPI+X Programming*. EuroMPI/USA 2022. [arXiv 2208.13707](https://arxiv.org/abs/2208.13707)
6. Keysight Technologies. *InfiniBand NDR Active Time Domain Testing Method of Implementation*. Table 52, InfiniBand link data rates. [IBTA document](https://www.infinibandta.org/wp-content/uploads/2023/01/Keysight_Infiniband_NDR_ATD_MOI_V1.1.pdf)

7. Deepak Narayanan et al. *Efficient Large-Scale Language Model Training on GPU Clusters Using Megatron-LM*. SC 2021. [arXiv 2104.04473](https://arxiv.org/abs/2104.04473)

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

The project directory on the cluster retains the experiment snapshot, binaries, raw RTT samples, runtime settings, and validation records. The repository contains the source, configuration, statistical tables, plots, and audit. To process a new campaign, use the job ID returned by PBS. [Reproduction instructions](../extension/README.md) · [Analysis audit](../extension/results/processed/campaign/audit.json)

The pre-pipeline report source and PDF are preserved at Git revision 3d7160b. The pipeline uses separate PBS jobs and result directories. The [pipeline README](../extension/pipeline/README.md) lists local tests, submission and collection commands, checksum verification, and plot generation. The [pipeline branch on GitHub](https://github.com/Jdsb06/nhpc-project/tree/codex/pipeline-parallel-training) contains the analysis tables, plot sources, and runnable code.

## Appendix B. Reanalyzing the Pipeline Campaigns

Use the standard pilot for the synthetic, CPU training, and direction-control audits. The background campaign uses its own pilot with the third worker. Both groups used compute01 and compute02. For each job, the audit verifies the prespecified block order, all rank records, timing constraints, and binary and stack checksums. The processed directories contain launch statistics, condition summaries, paired comparisons, and checksums for the raw job files. The raw data are also retained in the project directory on the compute cluster. [Pipeline results index](../docs/pipeline-results.md) · [Command reference](../extension/pipeline/README.md)

```bash
base=extension/pipeline/results
analysis=extension/pipeline/analysis
bash extension/pipeline/scripts/test.sh extension/pipeline/build/local

for id in 34039 34040 34041 34042 34043 34044; do
  job=$id.master.local
  test -d "$base/raw/$job" || bash extension/pipeline/scripts/collect.sh "$job"
  pilot_args=()
  case "$id" in
    34039|34043) pilot=$job ;;
    *) pilot_args=(--pilot "$base/processed/$pilot/audit.json") ;;
  esac
  python3 "$analysis/summarize.py" "$base/raw/$job" "$base/processed/$job" "${pilot_args[@]}"
done

python3 "$analysis/plot.py" "$base" "$base/plots"
python3 report/build_pdf.py report/final-report.md report/final-report.pdf
```
