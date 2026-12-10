# Two-stage training pipeline

This experiment for Network-based Computing for HPC and AI measures what changes when forward activations and backward gradients share or use separate logical communication resources. It includes a synthetic pipeline with configurable compute and a CPU MLP trained with actual forward and backward operations. The [experiment methodology](../../docs/pipeline-methodology.md) specifies the timing, validation, and statistical units. The [project report](../../report/final-report.md) connects the application results to the SC 2025 reproduction and the mixed-message experiment.

## Build and validate locally

From the repository root on Linux, with Python 3 and a C++17 compiler:

```bash
bash extension/pipeline/scripts/test.sh extension/pipeline/build/local

python3 extension/pipeline/scripts/local.py \
  extension/pipeline/build/local/pipeline_local trace-4 shared /tmp/pipeline-trace-4
python3 extension/pipeline/scripts/local.py \
  extension/pipeline/build/local/pipeline_local mlp-small dedicated /tmp/pipeline-mlp-small
```

Choose fresh output paths for each launch. The local launcher uses two processes and Unix sockets to test scheduling, payload lifetime, trace production, and numerical correctness. The standalone numerical test also checks every weight and bias against finite differences on a small full-batch fixture. Local timings are for debugging.

## Run on the compute cluster

Use the installation described in the [reproduction README](../../README.md), with the archived verbs LCI build and MPICH CH4/UCX compiled for per-VCI locking. The submitter builds both backends with GCC inside the PBS allocation and captures versions, dynamic linkages, node topology, source revision, and binary hashes. Placement and trial launch use the compute nodes' Python 2.7. Collection, audit, and plotting use Python 3 with NumPy and Matplotlib for figures.

The default SSH alias is `nhpc`. By default, PBS selects compute01 and compute02 exclusively, with one rank per node. The scripts use `/home/student4/IMT2024022/lci-reproduction` for source snapshots, binaries, temporary files, logs, and raw results. To reproduce on an authorized installation or different compatible hosts, set `NHPC_ROOT`, `NHPC_FIRST`, and `NHPC_SECOND` before submission. Compile a new pilot with the source and installation that will be used for the campaigns. The audit checks that both campaign executables match the pilot SHA-256 hashes.

```bash
# Submit the standard pilot, then record the printed PBS job ID.
bash extension/pipeline/scripts/submit.sh pilot
ssh nhpc qstat

# After the job ends, collect it and verify that the audit reports pass.
base=extension/pipeline/results
pilot=YOUR_PILOT_ID
bash extension/pipeline/scripts/collect.sh "$pilot"
python3 extension/pipeline/analysis/summarize.py "$base/raw/$pilot" "$base/processed/$pilot"

# Record each new PBS ID and wait for its job to finish.
bash extension/pipeline/scripts/submit.sh synthetic "$pilot"
bash extension/pipeline/scripts/submit.sh mlp "$pilot"
bash extension/pipeline/scripts/submit.sh controls "$pilot"

job=YOUR_CAMPAIGN_ID
bash extension/pipeline/scripts/collect.sh "$job"
python3 extension/pipeline/analysis/summarize.py "$base/raw/$job" "$base/processed/$job" \
  --pilot "$base/processed/$pilot/audit.json"
```

The optional background campaign has its own pilot and audit:

```bash
bash extension/pipeline/scripts/submit.sh background-pilot
bg_pilot=YOUR_BACKGROUND_PILOT_ID
bash extension/pipeline/scripts/collect.sh "$bg_pilot"
python3 extension/pipeline/analysis/summarize.py "$base/raw/$bg_pilot" "$base/processed/$bg_pilot"
bash extension/pipeline/scripts/submit.sh background "$bg_pilot"

job=YOUR_BACKGROUND_CAMPAIGN_ID
bash extension/pipeline/scripts/collect.sh "$job"
python3 extension/pipeline/analysis/summarize.py "$base/raw/$job" "$base/processed/$job" \
  --pilot "$base/processed/$bg_pilot/audit.json"
```

Read the job-specific `job.log` and `job-exit` on the shared filesystem for build, launch, or verification failures. Each rank has an auditable timing record, and failed attempts stay in their own PBS directories. After a new audit, regenerate figures and the report. The PDF builder requires Markdown, ReportLab, and the Lato font family.

```bash
python3 extension/pipeline/analysis/plot.py "$base" "$base/plots"
python3 report/build_pdf.py report/final-report.md report/final-report.pdf
```

The figure generator can regenerate the report figures from the committed processed results. The underlying rank event files and logs stay under `results/raw/<JOB_ID>` in this checkout and under `$NHPC_ROOT/pipeline/results/<JOB_ID>` on the cluster. In each collected raw directory, `sha256sum -c` with the matching processed `raw-files.sha256` verifies every downloaded file. The source and PDF of the pre-pipeline report are preserved at Git revision `3d7160b`.

## Recorded jobs

The [audited results index](../../docs/pipeline-results.md) links every PBS job to its provenance and data. The exact code snapshot for the synthetic, MLP, and direction runs was Git revision `3c9d5d9`, which uses the same binaries as standard pilot `34039.master.local`. The background pilot `34043.master.local` validates the later third-stream implementation. To reanalyze an existing job, use its recorded ID with the collection and audit commands above.

## Resource mapping

The two ranks use identical bounded progress loops and stage placement. LCI gives the streams one shared device or two distinct devices and always uses separate completion objects per stream. The MPI build uses the existing MPICH CH4/UCX communicator-selection method and tests live receive request-pool IDs. In the primary shared layout both streams use VCI 0. The dedicated layout assigns VCI 1 to activations and VCI 2 to gradients. Both logical layouts use the same physical InfiniBand port per node. The background suite separately controls whether its third stream shares the resource used by pipeline messages in the same direction or uses another device or VCI.
