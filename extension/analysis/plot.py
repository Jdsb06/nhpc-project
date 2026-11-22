#!/usr/bin/env python3
"""Generate the NHPC extension figures from the audited campaign and its raw samples."""

import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter
import numpy as np

from summarize import read_samples

SERIES = (("lci", "shared", "LCI shared", "#007766", "o"),
          ("lci", "dedicated", "LCI dedicated", "#007766", "s"),
          ("mpi", "shared", "MPI shared", "#a24623", "o"),
          ("mpi", "dedicated", "MPI dedicated", "#a24623", "s"))
PROBES = (8, 64, 256)
WORKERS = (0, 1, 2, 4, 8)
PRIMARY = 1048576
SECONDARY = 65536
BASELINE = "none"
plt.rcParams.update({
    "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "axes.axisbelow": True, "grid.alpha": 0.23, "grid.color": "#7a8793",
    "text.color": "#1c2833", "axes.labelcolor": "#1c2833", "savefig.dpi": 180,
    "pdf.fonttype": 42,
})


def cell(rows, library, layout, probe, workers, bulk):
    mode = "active" if workers else BASELINE
    return next(row for row in rows if row["library"] == library and row["mode"] == mode
                and (not workers or row["layout"] == layout) and int(row["probe_bytes"]) == probe
                and int(row["workers"]) == workers and int(row["bulk_bytes"]) == (bulk if workers else 0))


def point(row, metric):
    return float(row[f"{metric}_mean"]), float(row[f"{metric}_trial_sd"])


def save(fig, output, name, title, description):
    fig.suptitle(title, x=0.055, y=0.98, ha="left", va="top", fontsize=17, fontweight="bold")
    fig.text(0.055, 0.88, description, ha="left", va="top", color="#445566", fontsize=9)
    fig.subplots_adjust(left=0.09, right=0.975, top=0.775, bottom=0.20, wspace=0.32)
    for suffix in ("png", "pdf"):
        fig.savefig(output / f"{name}.{suffix}", facecolor="white")
    plt.close(fig)


def legend(fig):
    handles = [Line2D([], [], color=color, marker=marker,
                      linestyle="--" if layout == "dedicated" else "-", label=label)
               for _, layout, label, color, marker in SERIES]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 0.01), ncol=4, frameon=False)


def draw_load(rows, output, bulk, metric, ylabel, filename, title, log=False):
    fig, axes = plt.subplots(1, 3, figsize=(10.8, 4.0), sharey=True)
    grid = WORKERS[1:] if metric == "background_gbps" else WORKERS
    for ax, probe in zip(axes, PROBES):
        ax.set_title(f"{probe} B probe", loc="left", fontweight="bold")
        ax.set_xlabel("Background workers per node")
        ax.set_xticks(grid)
        if log:
            ax.set_yscale("log")
        if metric == "background_gbps":
            ax.axhline(32, color="#6a737d", linestyle=":", linewidth=1)
        if metric.endswith("slowdown"):
            ax.axhline(1, color="#6a737d", linestyle=":", linewidth=1)
        for library, layout, _, color, marker in SERIES:
            mean, sd = zip(*(point(cell(rows, library, layout, probe, n, bulk), metric) for n in grid))
            low = np.minimum(sd, np.asarray(mean) * 0.95) if log else sd
            ax.errorbar(grid, mean, yerr=(low, sd), color=color, marker=marker, markersize=4,
                        linestyle="--" if layout == "dedicated" else "-", capsize=2, linewidth=1.35)
    axes[0].set_ylabel(ylabel)
    legend(fig)
    size = "1 MiB" if bulk == PRIMARY else "64 KiB"
    note = " | Dotted line marks 32 Gb/s after line coding" if metric == "background_gbps" else ""
    if log:
        note += " | Lower error bars clipped at 5% of mean when needed"
    n = int(rows[0]["n_trials"])
    save(fig, output, filename, title, f"{size} bulk messages | Mean ± trial SD | {n} independent launches{note}")


def baseline(rows, output):
    fig, ax = plt.subplots(figsize=(7.0, 4.1))
    for library, color in (("lci", "#007766"), ("mpi", "#a24623")):
        for metric, label, marker, style in (("median_us", "median", "o", "-"), ("p99_us", "p99", "s", "--")):
            avg, sd = zip(*(point(cell(rows, library, "shared", n, 0, 0), metric) for n in PROBES))
            ax.errorbar(range(3), avg, yerr=sd, color=color, marker=marker,
                        linestyle=style, capsize=3, label=f"{library.upper()} {label}")
    ax.set_xticks(range(3), [str(n) for n in PROBES])
    ax.set_xlabel("Probe size (bytes)")
    ax.set_ylabel("RTT (µs)")
    ax.legend(frameon=False, ncol=2)
    n = int(rows[0]["n_trials"])
    save(fig, output, "01-baseline", "Small-message RTT without bulk traffic",
         f"Zero background workers | Mean ± trial SD | {n} independent launches")


def bandwidth_scatter(rows, output):
    fig, axes = plt.subplots(1, 3, figsize=(10.8, 4.0), sharey=True)
    for ax, probe in zip(axes, PROBES):
        ax.set_title(f"{probe} B probe", loc="left", fontweight="bold")
        ax.set_xlabel("Delivered bulk rate (Gb/s)")
        ax.set_yscale("log")
        for library, layout, _, color, marker in SERIES:
            group = [row for row in rows if row["library"] == library and row["layout"] == layout
                     and row["mode"] == "active" and int(row["probe_bytes"]) == probe
                     and int(row["bulk_bytes"]) == PRIMARY]
            ax.scatter([float(r["background_gbps"]) for r in group], [float(r["median_us"]) for r in group],
                       color=color, marker=marker, alpha=0.60, s=19,
                       facecolors="none" if layout == "dedicated" else color)
        ax.axvline(32, color="#6a737d", linestyle=":", linewidth=1)
    axes[0].set_ylabel("Trial median RTT (µs)")
    legend(fig)
    save(fig, output, "05-latency-throughput", "Probe latency versus measured bulk rate",
         "1 MiB bulk messages | Each point is one launch | Dotted line marks 32 Gb/s after line coding")


def distribution(trials, run, output):
    fig, axes = plt.subplots(1, 2, figsize=(9.8, 4.3), sharex=True, sharey=True)
    pooled_counts = set()
    for ax, (library, color) in zip(axes, (("lci", "#007766"), ("mpi", "#a24623"))):
        for workers, layout, label, style, linecolor in (
            (0, "shared", "No bulk", ":", "#4b5563"),
            (8, "shared", "Shared, 8 workers", "-", color),
            (8, "dedicated", "Dedicated, 8 workers", "--", color),
        ):
            group = [r for r in trials if r["library"] == library and r["layout"] == layout
                     and int(r["probe_bytes"]) == 64 and int(r["workers"]) == workers
                     and int(r["bulk_bytes"]) == (PRIMARY if workers else 0)]
            samples = np.concatenate([read_samples(run / r["sample_path"], int(r["sample_count"])) for r in group])
            pooled_counts.add(len(samples))
            rtt, counts = np.unique(samples, return_counts=True)
            survival = (len(samples) - np.cumsum(counts) + counts) / len(samples)
            ax.step(rtt / 1000, survival, where="pre", color=linecolor, linestyle=style, label=label)
        ax.set_title(library.upper(), loc="left", fontweight="bold")
        ax.set(xscale="log", yscale="log", xlabel="RTT threshold (µs)")
        ax.yaxis.set_major_formatter(FuncFormatter(lambda fraction, _: f"{100 * fraction:g}%"))
        ax.legend(frameon=False, fontsize=9)
    axes[0].set_ylabel("Samples at or above threshold")
    if len(pooled_counts) != 1:
        raise ValueError("each distribution curve requires the same sample count")
    n = pooled_counts.pop()
    save(fig, output, "06-rtt-distribution", "Latency distribution with and without bulk",
         f"64 B probe | 1 MiB bulk messages | {n:,} RTT samples pooled per curve")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("processed", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    audit = json.loads((args.processed / "audit.json").read_text())
    if audit["status"] != "pass" or audit["phase"] != "campaign" or audit["job_id"] != args.run.name:
        raise ValueError("expected the audited campaign for this run")
    with (args.processed / "summary.csv").open() as source:
        rows = list(csv.DictReader(source))
    with (args.processed / "trials.csv").open() as source:
        trials = list(csv.DictReader(source))
    args.output.mkdir(parents=True, exist_ok=True)
    baseline(rows, args.output)
    draw_load(rows, args.output, PRIMARY, "median_us", "Median RTT (µs)", "02-median-load",
              "Median probe RTT under bulk traffic", log=True)
    draw_load(rows, args.output, PRIMARY, "p99_us", "p99 RTT (µs)", "03-p99-load",
              "Tail probe RTT under bulk traffic", log=True)
    for quantile in ("median", "p99"):
        draw_load(rows, args.output, PRIMARY, quantile + "_slowdown", f"{quantile} RTT slowdown (×)",
                  "04-slowdown-" + quantile, f"{quantile.capitalize()} RTT relative to baseline", log=True)
    bandwidth_scatter(trials, args.output)
    distribution(trials, args.run, args.output)
    draw_load(rows, args.output, PRIMARY, "background_gbps", "Delivered bulk rate (Gb/s)",
              "07-bulk-throughput", "Bulk throughput alongside the probe")
    for metric, units, title in (("median_us", "Median RTT (µs)", "Median probe RTT"),
                                 ("p99_us", "p99 RTT (µs)", "Tail probe RTT"),
                                 ("background_gbps", "Delivered bulk rate (Gb/s)", "Bulk throughput")):
        draw_load(rows, args.output, SECONDARY, metric, units, "08-secondary-" + metric, title,
                  log=metric != "background_gbps")


if __name__ == "__main__":
    main()
