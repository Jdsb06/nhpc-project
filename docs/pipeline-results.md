# Pipeline-parallel experiment results

All audited jobs ran one rank per node on compute01 and compute02 over the QDR InfiniBand cluster. The synthetic, MLP, and direction campaigns use the standard pilot with two NIC-local physical cores per node. The matched background controls use a separate pilot and three NIC-local physical cores per node. Raw records and checksums are indexed in the [pipeline README](../extension/pipeline/README.md).

| PBS job | Workload | Audited launches | Measured steps |
| --- | --- | ---: | ---: |
| [34039.master.local](../extension/pipeline/results/processed/34039.master.local/audit.json) | Standard validation pilot | 36 | 216 |
| [34040.master.local](../extension/pipeline/results/processed/34040.master.local/audit.json) | Synthetic pipeline | 480 | 57,600 |

## Synthetic pipeline

Paired shared/dedicated speedups for LCI were 1.323× at 1 MiB and 1.626× at 4 MiB with eight microbatches and 50 µs of computation per action. At 1 MiB, mean step time went from 4.491 to 3.394 ms, and the local dependency waits went from 3.664 to 2.567 ms on stage A and from 3.167 to 2.237 ms on stage B. MPI moved from 3.291 to 3.289 ms. In the same 1 MiB study, at 500 µs of compute per action, both layouts were within 0.05% in paired speed ratio for both libraries.

With a fixed shared layout, 1F1B accelerated the 1 MiB synthetic step over serialized execution by 1.359× in LCI and 1.828× in MPI. With a fixed dedicated layout, the ratios were 1.800× and 1.831×. The two allocation modes differed by about 0.1% under serialization. Under 1F1B the largest MPI penalty was at 32 microbatches, with a paired dedicated speedup of 0.969×.

[Condition statistics](../extension/pipeline/results/processed/34040.master.local/conditions.csv) · [Shared/dedicated contrasts](../extension/pipeline/results/processed/34040.master.local/contrasts.csv) · [Schedule and library contrasts](../extension/pipeline/results/processed/34040.master.local/matched-controls.csv)
