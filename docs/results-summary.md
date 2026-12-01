# Mixed-message results on InfiniBand

PBS job `31411.master.local` completed all 684 launches on compute01 and compute02 with zero failures. Six launches per condition produced 6,840,000 audited RTT samples across 114 conditions. This includes 54 distinct primary conditions, 48 secondary active conditions, and 12 idle controls. The pilot is separate. [Campaign audit](../extension/results/processed/campaign/audit.json) · [Analysis tables](../extension/results/processed/campaign/summary.csv)

## Baseline

Values are means of six per-trial quantiles, in µs.

| Probe | LCI median | MPI median | LCI p99 | MPI p99 |
| ---: | ---: | ---: | ---: | ---: |
| 8 B | 3.733 | 2.991 | 7.801 | 3.841 |
| 64 B | 3.902 | 3.213 | 8.008 | 3.989 |
| 256 B | 5.434 | 4.608 | 11.676 | 5.424 |

The eight-worker idle controls had median slowdowns of 0.996–1.027× and p99 slowdowns of 0.836–1.055×. Active transfers increased mean per-trial median RTT by 1.83–977.91× and p99 by 1.77–1,823.01× versus the paired baseline across both bulk sizes. [Baseline graph](../extension/results/plots/01-baseline.pdf) · [Paired trial statistics](../extension/results/processed/campaign/trials.csv)

## Primary comparison at eight 1 MiB workers

The probe was 64 B. Values are the mean ± sample standard deviation across six launches. RTT is in µs and payload throughput is in Gb/s.

| Configuration | Median RTT | p95 RTT | p99 RTT | Bulk rate |
| --- | ---: | ---: | ---: | ---: |
| LCI shared | 1,062.84 ± 2.81 | 1,945.39 ± 136.58 | 2,129.28 ± 1.22 | 31.689 ± 0.011 |
| LCI dedicated | 16.31 ± 0.03 | 20.45 ± 0.03 | 22.21 ± 0.29 | 31.711 ± 0.038 |
| MPI shared | 2,925.49 ± 6.51 | 5,531.31 ± 106.89 | 6,907.40 ± 158.01 | 31.540 ± 0.036 |
| MPI dedicated | 16.43 ± 0.06 | 18.15 ± 0.80 | 19.81 ± 1.16 | 31.532 ± 0.064 |

Using the ratio of these six-launch averages, dedication lowered p99 by 95.9× in LCI and 348.6× in MPI. The bulk-rate changes were under 0.1% in both examples. The largest delivered rate in any trial was 31.898 Gb/s, close to the 32 Gb/s 4× QDR post-encoding ceiling. At the 64 B probe size, shared MPI already delivered 31.58 Gb/s with two 1 MiB workers. Increasing the worker count to eight raised mean p99 from 2.52 ms to 6.91 ms at a similar delivered rate. [Median load](../extension/results/plots/02-median-load.pdf) · [p99 load](../extension/results/plots/03-p99-load.pdf) · [Throughput](../extension/results/plots/07-bulk-throughput.pdf)

Across the two bulk sizes, the mean paired dedicated/shared ratio was below 1 for p95 and p99 in all 48 matched conditions. For median it was below 1 in 47. The exception was LCI with a 64 B probe and one 1 MiB worker, where shared RTT was bimodal. Five shared launches had medians between 9.54 and 10.95 µs while one had a 267.62 µs median. All six shared p99s were near 277 µs. The paired median ratio was 1.021 despite a lower mean median in the dedicated layout. [Paired contrasts](../extension/results/processed/campaign/contrasts.csv)

## Library ordering and the 64 KiB sweep

MPI had lower median and p99 RTT at all three baseline sizes. Under shared 1 MiB traffic, LCI had lower median and p99 in all 12 probe-size and worker-count comparisons. Under shared 64 KiB traffic, MPI had lower absolute median and p99 in all 12 comparisons. With dedicated resources, MPI had lower absolute p99 under both bulk sizes in all 24 combinations. Its median led in 21 of 24. LCI's higher baseline p99 gave it a smaller *relative* dedicated p99 slowdown in all 24 comparisons, even while MPI's absolute p99 was lower.

The 64 KiB sweep also showed sharp tail reductions after dedicating resources. For a 64 B probe and eight workers, LCI p99 changed from 1,890.94 to 23.99 µs and MPI changed from 1,476.06 to 19.11 µs. Their bulk rates remained close to 31.5 Gb/s. At one worker in the 64 KiB MPI case with a 64 B probe, dedication increased delivered throughput from 20.41 to 25.37 Gb/s while reducing p99 from 65.75 to 10.60 µs. [64 KiB median](../extension/results/plots/08-secondary-median_us.pdf) · [64 KiB p99](../extension/results/plots/08-secondary-p99_us.pdf) · [64 KiB throughput](../extension/results/plots/08-secondary-background_gbps.pdf)

## Interpreting the interference

With a 64 B probe and eight 1 MiB workers, 98.75% of shared LCI RTTs fell within a narrow band around one through eight estimated bulk serialization times after subtracting the paired baseline median. The average estimated interval was 264.7 µs. Dedicated LCI had zero samples in those positive bands at a similar bulk rate. This structure is consistent with the shared path letting large-message work delay the probe in roughly whole-transfer increments. The data establish that the resource layout matters at similar delivered rates and that the link approached capacity. Lock wait, progress delays, and NIC queueing remain possible contributors whose shares were unmeasured. [Serialization band data](../extension/results/processed/campaign/serialization-bands.csv) · [RTT distribution](../extension/results/plots/06-rtt-distribution.pdf) · [Latency vs throughput](../extension/results/plots/05-latency-throughput.pdf)

The largest raw RTT was 51.24 ms for a 64 B probe in shared MPI with eight 1 MiB workers, repetition 3. Shared MPI's mean p99 for that condition was 6.91 ms with a 0.16 ms trial SD. All observations were retained. The exact cause of the rare maximum remains unresolved. The [original 20-thread anomaly](reproduction-anomaly.md) concerns a separate workload and also remains unresolved at the mechanism level.
