# Communication Resource Isolation on InfiniBand

**From tail latency to pipeline-parallel training**

This project for **Network-based Computing for HPC and AI** compares the Lightweight Communication Interface (LCI) over verbs with MPICH over UCX on a two-node QDR InfiniBand cluster. It adapts the SC 2025 LCI benchmarks, measures how bulk transfers affect small-message latency, and tests when dedicated communication resources speed up a two-stage training pipeline.

[Short paper (PDF)](report/submission/IMT2024022_NHPC_short_paper.pdf) · [Full research report (PDF)](report/final-report.pdf) · [Project summary](presentation/final-summary.md)

## Results at a glance

| Experiment | Main result | Evidence |
| --- | --- | --- |
| SC 2025 reproduction | At 10 threads with dedicated resources, LCI and MPICH reached **2.36M** and **1.98M messages/s**, respectively. | [78 configurations and 468 measured trials](results/processed/campaign-audit.json) |
| Mixed-message latency | With eight 1 MiB bulk workers, dedicating resources brought 64 B probe p99 from **2.13 ms to 22.2 µs** for LCI and **6.91 ms to 19.8 µs** for MPICH. Both sustained about **31.6 Gb/s** of bulk traffic. | [114 conditions and 6.84M round trips](docs/results-summary.md) |
| Synthetic pipeline | Dedicated LCI raised step rate **1.32× at 1 MiB** and **1.63× at 4 MiB**. The MPICH changes were under 0.1% in those cases. | [Paired results and controls](docs/pipeline-results.md#synthetic-pipeline) |
| CPU training | At a 16 KiB activation boundary, switching from serial execution to 1F1B sped up the shared layout **1.27× for LCI** and **1.24× for MPICH**. Dedication changed step time by under 0.1% in that case. | [Training results and loss traces](docs/pipeline-results.md#real-cpu-mlp) |

[![Three panels show p99 round-trip time rising as bulk workers are added with shared resources and staying low with dedicated resources.](extension/results/plots/03-p99-load.png)](extension/results/plots/03-p99-load.pdf)

*Probe p99 under 1 MiB bulk traffic, averaged over six launches per condition. Select the figure for the vector PDF.*

The pipeline audits cover **976 launches and 109,824 measured steps**, including both pilots. Direction controls and a separate bulk stream help explain which communication delays reach the training step. The reproduction also records a sharp drop for dedicated MPICH at 20 threads. Its cause remains open. [Pipeline audit index](docs/pipeline-results.md) · [20-thread MPI investigation](docs/reproduction-anomaly.md)

## Explore the experiments

| Study | Run it | Inspect the results |
| --- | --- | --- |
| SC 2025 reproduction | [Cluster setup and benchmark commands](docs/reproduction-guide.md#reproduce) | [Process rate](results/plots/figure3.pdf) · [Thread rate](results/plots/figure4.pdf) · [Bandwidth](results/plots/figure5.pdf) · [Trial data](results/raw/trials.csv) |
| Mixed-message latency | [Build, submit, and analyze](extension/README.md) | [Results](docs/results-summary.md) · [Campaign audit](extension/results/processed/campaign/audit.json) · [Condition data](extension/results/processed/campaign/summary.csv) |
| Two-stage training | [Local and cluster workflows](extension/pipeline/README.md) | [Results and audits](docs/pipeline-results.md) · [Pipeline diagram](extension/pipeline/results/plots/01-architecture.pdf) · [Synthetic scaling](extension/pipeline/results/plots/03-synthetic-size.pdf) |

## Reproduce

### Check the checkout locally

From the repository root, run the following with Python 3 and a C++17-capable `g++`. The reproduction audit reads the preserved PBS run, and the pipeline tests exercise schedule and model correctness over local Unix sockets.

```bash
python3 scripts/audit_campaign.py 30875.master.local
python3 scripts/test_analysis.py
bash extension/pipeline/scripts/test.sh extension/pipeline/build/local
```

### Run the InfiniBand benchmarks

The reported performance runs used two exclusive PBS nodes with 20 physical cores per node, one 40 Gb/s QDR InfiniBand port per node, and MPICH 4.3.0 (CH4/UCX 1.17.0) alongside the archived LCI verbs build. Follow the [benchmark reproduction guide](docs/reproduction-guide.md) to stage the sources, build the private stack, and run a smoke test before submitting measurements. The two extension guides list their own placement and pilot requirements.

## Reports and provenance

- [Short paper](report/submission/IMT2024022_NHPC_short_paper.pdf) · [LaTeX source](report/submission/IMT2024022_NHPC_short_paper.tex)
- [Full research report](report/final-report.pdf) · [Markdown source](report/final-report.md)
- [Reproduction guide](docs/reproduction-guide.md) · [Validation record](docs/final-validation.md) · [Source checksums](docs/source-sha256.txt)
- [Original SC 2025 paper by Jiakun Yan and Marc Snir](https://doi.org/10.1145/3712285.3759881) · [Archived artifact](https://doi.org/10.5281/zenodo.16930346)

The repository includes benchmark code, matrices, plots, processed results, and audit records. The original reproduction also includes raw trials and launch logs. The extension guides document how to collect their larger raw datasets from the cluster.
