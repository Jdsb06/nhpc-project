# The original 20-thread MPI rate drop

In the adapted Figure 4 measurement, MPICH with dedicated VCIs dropped from 2,422,982 ± 24,121 messages/s at 16 threads to 26,819 ± 2,951 at 20 threads, a 90.4-fold reduction in the mean. At 16 threads, all six rates exceeded 2.38 million messages/s. At 20 threads, all six fell between 24,003 and 31,191 messages/s. The two ranges are far apart even when the comparison uses the slowest 16-thread trial and the fastest 20-thread trial. [Original trial data](../results/raw/trials.csv)

| Configuration | 16 threads, messages/s | 20 threads, messages/s |
| --- | ---: | ---: |
| MPI dedicated | 2,422,982 | 26,819 |
| MPI shared | 127,625 | 69,189 |
| LCI dedicated | 2,754,102 | 1,559,052 |
| LCI shared | 512,079 | 432,075 |

Both thread counts crossed sockets, using distinct CPUs 0–15 and 0–19 on both nodes. The 20-VCI prereun probe negotiated MPI_THREAD_MULTIPLE, read back 20 VCIs, verified inter-node communication, and used `rc_verbs`. That probe reported the process-level count. It left per-thread request-to-VCI mapping unmeasured. [16-thread placement](../results/run-30875.master.local/f4_mpi_dedicated-vci_16_8_measurement_1.err) · [20-thread placement](../results/run-30875.master.local/f4_mpi_dedicated-vci_20_8_measurement_1.err) · [20-VCI probe](../logs/mpi-probe-vci20-30875.master.local.txt)

The archived LCW MPI backend posts a standing active-message receive per device. In the preserved logs, the 16-thread launches each printed 32 pending-receive warnings on teardown and the 20-thread launches each printed 40. Both are one warning per device per rank, so warning counts track resource count. The observations leave resource pressure, progress under full-core occupancy, per-thread mapping, and scheduling as possible contributors. The switch from 16 to 20 threads changes both load and core occupancy. The mixed-message extension stays within nine cores per node and uses direct two-sided sends and receives, so its verified VCI mappings describe a separate workload. [Original setup and warnings](execution-log.md)
