# Pipeline-parallel experiment results

All audited jobs ran one rank per node on compute01 and compute02 over the QDR InfiniBand cluster. The synthetic, MLP, and direction campaigns use the standard pilot with two NIC-local physical cores per node. The matched background controls use a separate pilot and three NIC-local physical cores per node. Raw records and checksums are indexed in the [pipeline README](../extension/pipeline/README.md).

| PBS job | Workload | Audited launches | Measured steps |
| --- | --- | ---: | ---: |
| [34039.master.local](../extension/pipeline/results/processed/34039.master.local/audit.json) | Standard validation pilot | 36 | 216 |
| [34040.master.local](../extension/pipeline/results/processed/34040.master.local/audit.json) | Synthetic pipeline | 480 | 57,600 |
| [34041.master.local](../extension/pipeline/results/processed/34041.master.local/audit.json) | Real CPU MLP | 168 | 20,160 |
| [34042.master.local](../extension/pipeline/results/processed/34042.master.local/audit.json) | Direction controls | 96 | 11,520 |
| [34043.master.local](../extension/pipeline/results/processed/34043.master.local/audit.json) | Background validation pilot | 28 | 168 |
| [34044.master.local](../extension/pipeline/results/processed/34044.master.local/audit.json) | Background campaign | 168 | 20,160 |

The four campaigns comprise 912 launches and 109,440 measured steps. With both pilots included, the independent audits cover 976 launches and 109,824 measured steps.

## Synthetic pipeline

Paired shared/dedicated speedups for LCI were 1.323× at 1 MiB and 1.626× at 4 MiB with eight microbatches and 50 µs of computation per action. At 1 MiB, mean step time went from 4.491 to 3.394 ms, and the local dependency waits went from 3.664 to 2.567 ms on stage A and from 3.167 to 2.237 ms on stage B. MPI moved from 3.291 to 3.289 ms. In the same 1 MiB study, at 500 µs of compute per action, both layouts were within 0.05% in paired speed ratio for both libraries.

With a fixed shared layout, 1F1B accelerated the 1 MiB synthetic step over serialized execution by 1.359× in LCI and 1.828× in MPI. With a fixed dedicated layout, the ratios were 1.800× and 1.831×. The two allocation modes differed by about 0.1% under serialization. Under 1F1B the largest MPI penalty was at 32 microbatches, with a paired dedicated speedup of 0.969×.

[Condition statistics](../extension/pipeline/results/processed/34040.master.local/conditions.csv) · [Shared/dedicated contrasts](../extension/pipeline/results/processed/34040.master.local/contrasts.csv) · [Schedule and library contrasts](../extension/pipeline/results/processed/34040.master.local/matched-controls.csv)

## Real CPU MLP

All six launches per library and layout produced identical loss sequences for each model case. At 16 KiB with eight microbatches, mean throughput was 79.5 to 79.9 thousand samples/s across layouts. With a fixed shared layout, 1F1B accelerated this case by 1.267× for LCI and 1.239× for MPI over serialized training. Across the seven MLP cases, the largest paired dedicated gain was 1.018× for MPI at 1 KiB. The largest LCI difference across cases was a 0.22% slowdown in the paired speed ratio at 256 KiB.

[MLP condition statistics](../extension/pipeline/results/processed/34041.master.local/conditions.csv) · [Paired MLP contrasts](../extension/pipeline/results/processed/34041.master.local/contrasts.csv) · [Training loss by step](../extension/pipeline/results/processed/34041.master.local/loss-series.csv)

## Direction controls

At 1 MiB, dependency-free bidirectional traffic with the shared layout delivered 29.86 Gb/s per direction in LCI and 30.24 Gb/s per direction in MPI. In each stack the bidirectional activation rate was within about 2.1% of the one-direction rate, and dedication changed the two-direction rate by about 0.1% or less.

[Direction condition statistics](../extension/pipeline/results/processed/34042.master.local/conditions.csv) · [Paired direction comparisons](../extension/pipeline/results/processed/34042.master.local/matched-controls.csv)

## Background interference

Holding the pipeline's own shared layout fixed, isolating the background stream gave paired synthetic training speedups of 1.332× for LCI and 1.945× for MPI in the activation direction, and 1.199× for LCI and 1.849× for MPI in the gradient direction. CPU-only activity changed mean paired training time by at most 0.25% relative to idle. Active bulk delayed stage dependencies, and the application interval improved when the bulk resource was isolated. The fixed-work outer step includes the bulk drain, so its improvement was smaller.

[Background condition statistics](../extension/pipeline/results/processed/34044.master.local/conditions.csv) · [Matched background contrasts](../extension/pipeline/results/processed/34044.master.local/matched-controls.csv)
