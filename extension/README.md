# Mixed-message latency on InfiniBand

The extension measures 8, 64, and 256 byte request/reply RTTs while pinned worker threads send 1 MiB or 64 KiB messages. It uses the existing MPICH and LCI installations and a separate set of sources, job snapshots, and results. See the [methodology](../docs/methodology.md) and [experiment log](../docs/experiment-log.md).

## Build and run

The submission scripts use the existing `ssh nhpc` connection, private MPI/LCI installs, and PBS route. They stage each tiny source snapshot under the existing remote project within `IMT2024022`. The job builds with `mpicxx` and GCC 9.3.1 in the PBS allocation. To prepare a fresh compatible environment first follow the [reproduction setup](../README.md#reproduce).

```bash
ssh nhpc 'test -d ~/IMT2024022/lci-reproduction/install'
bash extension/scripts/submit.sh baseline   # MPI, 1,000 RTTs at 64 B
bash extension/scripts/submit.sh lci        # LCI, 1,000 RTTs at 64 B
bash extension/scripts/submit.sh pilot      # Verify mixed traffic and maps
```

Run the jobs in sequence. The submit command returns the PBS ID. Check `ssh nhpc qstat` while a job is active and inspect the job-specific `completion.json` after the pilot. The default allocation is compute01 and compute02 with exclusive placement. To reproduce on other compatible hosts, set `NHPC_FIRST` and `NHPC_SECOND` at submission. The job requires `mlx5_0:1` on both hosts and nine distinct physical cores on one NIC-local socket per host. `NHPC_ROOT` can point at an existing private installation under an `IMT2024022` directory on the compute cluster to use a different workspace with the same PBS permissions.

The executable syntax for an individual case inside a PBS allocation is:

```text
mpi_latency PROBE_BYTES WARMUP SAMPLES LAYOUT MODE WORKERS BULK_BYTES
lci_latency PROBE_BYTES WARMUP SAMPLES LAYOUT MODE WORKERS BULK_BYTES
```

Launch with the same two-rank Hydra command, rank-wrapper arguments, and runtime environment saved in a campaign manifest row. Use `shared` or `dedicated` for the layout and `none`, `idle`, or `active` for the mode. Give `none` zero workers and use zero bulk bytes for `none` or `idle`. For MPI set `MPIR_CVAR_CH4_NUM_VCIS=1` in shared mode and `WORKERS+1` in dedicated mode. A passing launch prints the sample CSV on stdout and placement, overlap, and resource evidence on stderr.

## Campaign and analysis

After the 18-case pilot reports success:

```bash
bash extension/scripts/submit.sh campaign
```

The [matrix](configs/matrix.json) specifies six randomized repetition blocks, both bulk sizes, a reused one-resource baseline for each probe size and library, and eight-worker idle controls. Each configuration has six independent launches. The job requests a three-hour PBS limit and a 150-second launch timeout. Progress and diagnostics are in `extension/logs` beneath the remote project root. Each successful job publishes `extension/results/PBS_JOB_ID/completion.json` with the trial and failure counts.

Run the following from the local project root. Replace the job ID for a new campaign.

```bash
python3 -m pip install -r extension/analysis/requirements.txt
job=31411.master.local
bash extension/scripts/collect.sh "$job"
run="extension/results/raw/$job"
out=extension/results/processed/campaign
python3 extension/analysis/summarize.py "$run" "$out"
python3 extension/analysis/plot.py "$run" "$out" extension/results/plots
python3 report/build_pdf.py report/final-report.md report/final-report.pdf
```

The analysis verifies all expected configurations, the repetition IDs, the validity of every raw RTT record, and the agreement of per-trial mapping and overlap logs with the manifest. It aborts if the campaign is incomplete. The raw data remain in the corresponding PBS job directory and a local ignored copy. The tracked campaign summary, trial statistics, contrasts, and audit provide the numerical record. Regenerating the PDF requires Lato TrueType fonts, with the path configurable via `--fonts`.

## Results

PBS job 31411 completed 684 launches and 6.84 million valid RTT samples. Raw data are available under the remote project's `extension/results/31411.master.local` and the local ignored directory copied by `collect.sh`.

- [Campaign audit](results/processed/campaign/audit.json)
- [Condition summary](results/processed/campaign/summary.csv)
- [Trial statistics and runtime metadata](results/processed/campaign/trials.csv)
- [Paired contrasts](results/processed/campaign/contrasts.csv)
- [Serialization bands](results/processed/campaign/serialization-bands.csv)
- [Results interpretation](../docs/results-summary.md)

| Figure | PNG | PDF |
| --- | --- | --- |
| Baseline RTT | [PNG](results/plots/01-baseline.png) | [PDF](results/plots/01-baseline.pdf) |
| Median RTT under load | [PNG](results/plots/02-median-load.png) | [PDF](results/plots/02-median-load.pdf) |
| p99 RTT under load | [PNG](results/plots/03-p99-load.png) | [PDF](results/plots/03-p99-load.pdf) |
| Median slowdown | [PNG](results/plots/04-slowdown-median.png) | [PDF](results/plots/04-slowdown-median.pdf) |
| p99 slowdown | [PNG](results/plots/04-slowdown-p99.png) | [PDF](results/plots/04-slowdown-p99.pdf) |
| RTT versus bulk rate | [PNG](results/plots/05-latency-throughput.png) | [PDF](results/plots/05-latency-throughput.pdf) |
| Empirical RTT distribution | [PNG](results/plots/06-rtt-distribution.png) | [PDF](results/plots/06-rtt-distribution.pdf) |
| 1 MiB bulk-rate comparison | [PNG](results/plots/07-bulk-throughput.png) | [PDF](results/plots/07-bulk-throughput.pdf) |
| 64 KiB median RTT | [PNG](results/plots/08-secondary-median_us.png) | [PDF](results/plots/08-secondary-median_us.pdf) |
| 64 KiB p99 RTT | [PNG](results/plots/08-secondary-p99_us.png) | [PDF](results/plots/08-secondary-p99_us.pdf) |
| 64 KiB bulk-rate comparison | [PNG](results/plots/08-secondary-background_gbps.png) | [PDF](results/plots/08-secondary-background_gbps.pdf) |
