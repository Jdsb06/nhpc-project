# Mixed-message latency methodology

## Platform and isolation

The extension uses a separate two-rank executable for each library. It links the original private MPICH 4.3.0 CH4/UCX 1.17.0 and archived LCI 2.0.0-dev libibverbs builds. Both binaries are built under PBS with GCC 9.3.1. The scheduler requests two exclusive nodes. The default hosts are compute01 and compute02 because compute05 was occupied when the extension began. Both selected nodes report two ten-core Xeon E5-2630 v4 sockets, 20 online CPUs, and a 4× QDR InfiniBand port on NUMA node 0. The port reports 40 Gb/s signaling and has a 32 Gb/s ceiling after 8b/10b coding, before packet overhead. [IBTA link rates](https://www.infinibandta.org/wp-content/uploads/2023/01/Keysight_Infiniband_NDR_ATD_MOI_V1.1.pdf)

The Python rank wrapper checks Hydra's physical node order, selects nine distinct physical cores within the inherited affinity mask on the NIC-local socket, and passes their IDs to the executable. The probe runs on the first core and worker lane i runs on the i-th additional core. The probe pins itself before library initialization and the workers pin themselves before allocating/touching their own buffers. Every trial is rejected if the node mapping, CPU assignments, or communication resource mapping differs from the intended configuration. Exclusive compute-node placement does not reserve the cluster's whole network fabric.

## RTT

Rank 0 sends an 8, 64, or 256 byte message and rank 1 echoes it. Rank 0 reads `CLOCK_MONOTONIC_RAW` just before posting the request and after validating the reply completion's source, tag, and length. Both ranks compare all bytes against the expected sequence and pattern. Rank 0 does so after the ending timestamp, and the responder does so before replying. The loop reuses probe buffers and records RTTs to a preallocated array. Output happens after the two ranks drain traffic. The fallback clock is `CLOCK_MONOTONIC`. All reported latency is local-clock RTT, with no conversion to one-way latency.

Each independent campaign process launch does 2,000 excluded ping-pongs before recording 10,000 RTTs. There is one physical resource per library in the zero-worker condition, so a single baseline is measured per library and probe size, then reused for both layouts. In the idle control, eight pinned workers create their channels and sleep on a condition variable while the probe measures.

## Bulk traffic and overlap

One background thread on rank 1 sends continuously to its rank 0 partner on the same lane. This puts data in the same direction as the probe reply. Every worker has at most one outstanding nonblocking API call at a time. Rank 0 checks every completed bulk receive length and sequence, checks the full payload on first and final transfers, and checks the final-byte sentinel on intermediate transfers. Reused buffers are first-touched on each worker's assigned core. LCI pre-registers 1 MiB buffers, matching the intended steady-state comparison against UCX's reusable memory-registration path. Libraries may select different transfer protocols.

At 64 KiB the sender's completion can precede delivery. A window of 16 distinct tags allows the receiver to match the intended sequence despite eager completion order. The sender can reuse those tags only once an acknowledgement confirms that the receiver drained the previous window. This applies to both libraries. The 1 MiB workload keeps its original one-in-flight rendezvous design without the 64 KiB acknowledgement protocol.

Rank 0 waits for every lane to receive two regular transfers before starting probe warmup. Both ranks synchronize before that warmup. Rank 0 snapshots per-lane delivery counters at the start, midpoint, and end of the measured probe loop. Active trials must show strict counter increases on every lane in both halves. Rank 0 sends an explicit stop message after its measured loop. Rank 1 asks each worker to send a terminal record and finish its current work. All workers join before releasing transport resources. The terminal transfer and drain count are excluded from measured throughput. Measured aggregate payload in Gb/s is `8 × delivered_bytes / elapsed_ns`. The bracket includes application work between individual RTT samples. Counter snapshots and time boundaries are adjacent, and hardware wire bytes are not sampled.

## Communication resources

| Library | Shared | Dedicated |
| --- | --- | --- |
| LCI | Probe and all workers explicitly select the same device and progress it | Each lane selects a distinct device UID and explicitly progresses that device |
| MPICH | All lanes use MPI_COMM_WORLD with one implicit VCI | Probe stays on VCI 0 and each worker uses a duplicate communicator selecting VCI 1 through N |

LCI uses one application completion queue per lane for unambiguous ownership in both layouts. The shared device contains the underlying verbs completion and send/receive resources. Each LCI post and progress call uses its lane's selected device. MPI uses nonblocking point-to-point calls followed by request completion. It requires MPI_THREAD_MULTIPLE, checks the VCI settings through MPI_T, and verifies each live inter-node receive's UCX request pool on both ranks before measurement. The mapping check is specific to the MPICH 4.3.0 request handle layout. MPI global VCI polling is disabled. In dedicated mode the device/VCI change includes its progress path and can change the number of NIC queue pairs or UCX workers. All paths continue to share the same physical NIC, link, memory subsystem, and PCIe connection.

## Matrix and statistics

There are 54 distinct primary conditions (48 active and six baselines), 48 secondary active conditions, and 12 idle controls. Six seeded, shuffled repetition blocks yield 684 independent two-process launches in one allocation. Raw timestamps, trial order, CPU affinity, node names, resource mappings, byte counts, and runtime settings are retained with each PBS job ID. A trial also records the source snapshot and binaries through job-level provenance files.

Statistical summaries first compute each trial's mean, median, p95, p99, maximum and sample standard deviation across its individual RTTs. Each plot point then averages the six trial statistics and reports their sample standard deviation. Median/p99 slowdown divides equivalent trials by the physical zero-worker baseline from the same library, size, and repetition block. Dedicated/shared and LCI/MPI contrasts are similarly paired by repetition and condition. No observed outliers are removed. The distribution plot pools equal-sized groups of trials to show point-level RTT variability, while the error bars describe trial-to-trial variation.

For the 1 MiB sweep, a diagnostic computes the estimated time to transfer one bulk message at each trial's measured rate. It subtracts the paired baseline median from each RTT and reports the fraction within 7% of one transfer time of each integer multiple. This describes clustering in the RTT samples. Interpreting the clusters as queueing requires a separate check of the progress and NIC paths.
