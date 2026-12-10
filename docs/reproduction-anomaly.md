# The original 20-thread MPI rate drop

In the adapted Figure 4 measurement, MPICH with dedicated VCIs dropped from 2,422,982 ± 24,121 messages/s at 16 threads to 26,819 ± 2,951 at 20 threads, about a 90-fold reduction in the mean. At 16 threads, all six rates exceeded 2.38 million messages/s. At 20 threads, all six fell between about 24,000 and 31,200 messages/s. Both configurations passed the separate payload check, and all measured launches exited successfully. [Original trial data](../results/raw/trials.csv) · [Run manifest](../results/run-30875.master.local/manifest.jsonl)

| Configuration | 16 threads, messages/s | 20 threads, messages/s |
| --- | ---: | ---: |
| MPI dedicated | 2,422,982 | 26,819 |
| MPI shared | 127,625 | 69,189 |
| LCI dedicated | 2,754,102 | 1,559,052 |
| LCI shared | 512,079 | 432,075 |

Both thread counts used both sockets. The 16-thread run pinned one worker per core on CPUs 0–15, and the 20-thread run occupied all cores on CPUs 0–19. The other three Figure 4 configurations slowed by less than a factor of two at 20 threads, so the large drop was specific to dedicated MPICH in this sweep. The MPICH pre-run probe verified multithreaded support, inter-node `rc_verbs` communication, and 20 VCIs at the process level. The mapping of individual benchmark requests to those VCIs remains unmeasured. [16-thread placement](../results/run-30875.master.local/f4_mpi_dedicated-vci_16_8_measurement_1.err) · [20-thread placement](../results/run-30875.master.local/f4_mpi_dedicated-vci_20_8_measurement_1.err) · [20-VCI probe](../logs/mpi-probe-vci20-30875.master.local.txt)

## Why dedicated MPICH could slow down

The archived MPICH 4.3.0 UCX backend creates one UCX worker per VCI. In `ucx_init.c`, `all_vcis_address_exchange()` adds UCX endpoints for the local–remote VCI pairs, skipping the existing (0, 0) pair. Counting that existing pair, the number of endpoint entries per peer rises from 16 × 16 = 256 to 20 × 20 = 400, an increase of 56.25%. Active hardware queue count and occupancy were unmeasured. Initialization is outside the benchmark timer. [Source provenance](source-sha256.txt) · [Measured setup](execution-log.md)

One hypothesis is that the larger UCX resource footprint and full core occupancy slowed progress on some workers. In the archived LCW backend, each worker polls MPI completions with `MPI_Test`. The ping-pong uses a one-message window, and the reported rate divides the total message count by elapsed time through the final synchronization. If one worker makes unusually slow progress, the other workers wait for it and its delay reduces the reported aggregate rate. The 20-thread measurements establish a slowdown in that timed interval. They do not locate the delay in a particular worker, communication operation, or barrier.

Each 16-thread launch printed 32 teardown warnings about pending receives, and each 20-thread launch printed 40. In both cases that is one standing receive per device per rank, printed after timing. The warning counts track the device count. The sweep increased the numbers of workers and VCIs together, so it cannot identify which caused the drop. A targeted check would hold the number of active workers and their placement fixed while varying the number of provisioned VCIs, verify their live request mappings, and record each worker’s completion time before the final barrier. The mixed-message extension uses different communication calls and stays within nine cores per node. Its verified mappings apply to that workload. [Original setup and warnings](execution-log.md)
