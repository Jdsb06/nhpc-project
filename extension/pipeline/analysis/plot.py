#!/usr/bin/env python3
"""Draw report figures from the audited pipeline experiment data."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
from matplotlib.patches import FancyBboxPatch
import numpy as np

from summarize import load_csv

SERIES = (("lci", "shared", "#007766", "o"), ("lci", "dedicated", "#007766", "s"),
          ("mpi", "shared", "#a24623", "o"), ("mpi", "dedicated", "#a24623", "s"))
plt.rcParams.update({
    "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "axes.axisbelow": True, "grid.alpha": 0.24,
    "text.color": "#1c2833", "axes.labelcolor": "#1c2833", "savefig.dpi": 190,
    "pdf.fonttype": 42,
})


def read_audit(directory):
    data = json.loads((directory / "audit.json").read_text())
    if data["status"] != "pass":
        raise ValueError("plotting requires an audited pass")
    return data


def save(fig, output, name):
    fig.savefig(output / (name + ".png"), bbox_inches="tight", facecolor="white")
    fig.savefig(output / (name + ".pdf"), bbox_inches="tight", facecolor="white",
                metadata={"CreationDate": None, "ModDate": None})
    plt.close(fig)


def axes_grid(title, cols=2, width=9.2, height=3.35):
    fig, axes = plt.subplots(1, cols, figsize=(width, height), layout="constrained")
    fig.suptitle(title, x=.01, ha="left", color="#1c2833", fontsize=15, fontweight="bold")
    return fig, np.atleast_1d(axes)


def legend(ax):
    ax.legend(loc="best", frameon=False, ncol=2, fontsize=8)


def lines(ax, rows, cases, labels, metric, ylabel, scale=1, log=False):
    for library, layout, color, marker in SERIES:
        by_case = {row["case"]: row for row in rows
                   if (row["library"], row["layout"]) == (library, layout)}
        y = np.array([float(by_case[case][metric + "_mean"]) / scale for case in cases])
        sd = np.array([float(by_case[case][metric + "_sd"] or 0) / scale for case in cases])
        bars = (np.minimum(sd, .95 * y), sd) if log else sd
        ax.errorbar(range(len(cases)), y, fmt=marker + ("-" if layout == "shared" else "--"),
                    color=color, label="{} {}".format(library.upper(), layout),
                    yerr=bars, capsize=2.5, markersize=4, linewidth=1.25)
    ax.set_xticks(range(len(labels)), labels)
    ax.set_ylabel(ylabel)
    if log:
        ax.set_yscale("log")


def architecture(output):
    fig, ax = plt.subplots(figsize=(9, 3.1))
    ax.set_axis_off()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 4)
    for x, title, model in [(0.24, "Compute node A", "Linear → ReLU → Linear → ReLU"),
                            (6.90, "Compute node B", "Linear → mean squared error")]:
        ax.add_patch(FancyBboxPatch((x, 1.12), 2.85, 2.23, boxstyle="round,pad=0.13",
                                    ec="#bacbd0", fc="#edf6f4", linewidth=1.2))
        ax.text(x + 1.43, 2.98, title, ha="center", weight="bold")
        ax.text(x + 1.43, 2.55, model, ha="center", fontsize=8.4)
        ax.text(x + 1.43, 1.84, "Pinned stage and progress threads", ha="center", fontsize=7.8)
    ax.annotate("forward activations", xy=(6.73, 2.53), xytext=(3.34, 2.53), ha="left",
                va="center", color="#007766", arrowprops=dict(arrowstyle="->", color="#007766"))
    ax.annotate("activation gradients", xy=(3.27, 1.89), xytext=(6.64, 1.89), ha="right",
                va="center", color="#a24623", arrowprops=dict(arrowstyle="->", color="#a24623"))
    ax.text(5, .54, "Shared: one device or VCI per node    •    Dedicated: one resource per direction",
            ha="center", weight="bold", fontsize=9)
    ax.text(5, .15, "Both layouts use the same physical InfiniBand port on each node.", ha="center", fontsize=8)
    save(fig, output, "01-architecture")


def timeline(directory, output):
    events = [row for row in load_csv(directory, "traces") if row["case"] == "trace-4"]
    colors = {"F": "#189077", "B": "#954d88", "send": "#535e9d", "recv": "#535e9d", "wait": "#f2ac63"}
    fig, axs = plt.subplots(2, 1, figsize=(9.2, 4.8), layout="constrained")
    fig.suptitle("One measured 1F1B step", x=.01, ha="left", fontsize=16, fontweight="bold")
    for rank, ax in enumerate(axs):
        rows = [row for row in events if int(row["rank"]) == rank]
        ax.set_title("Stage {} · local monotonic time".format("AB"[rank]), loc="left", fontsize=10)
        for row in rows:
            kind, stream = row["kind"], row["stream"]
            start, end, ready = [int(row[key]) / 1000 for key in ("start", "end", "ready")]
            lane = 2 if kind in ("F", "B") else 1 - int(stream)
            if (rank, kind) in ((0, "B"), (1, "F")):
                received = next(item for item in rows if item["kind"] == "recv" and item["mb"] == row["mb"])
                wait_end = int(received["end"]) / 1000
                if wait_end > ready:
                    ax.barh(lane, wait_end - ready, left=ready, color=colors["wait"], height=.43)
            ax.barh(lane, end - start, left=start, color=colors[kind], height=.58)
            if kind in ("F", "B"):
                ax.text((start + end) / 2, lane, kind + row["mb"], color="white", ha="center",
                        va="center", fontsize=7)
                if row["phase"] in ("warmup", "drain"):
                    ax.text((start + end) / 2, lane + .44, row["phase"], ha="center", fontsize=7)
        ax.set_yticks((0, 1, 2), ("Gradient API", "Activation API", "Compute / wait"))
        ax.set_ylim(-0.5, 2.8)
        ax.set_xlabel("Microseconds from this rank’s step start")
        ax.grid(axis="y", visible=False)
    save(fig, output, "02-timeline")


def synthetic(directory, output):
    rows = load_csv(directory, "conditions")
    sizes = [1, 4, 16, 64, 256, 1024, 4096]
    cases = ["size-{}k".format(size) for size in sizes]
    labels = [str(size) for size in sizes]
    fig, axes = axes_grid("Synthetic pipeline cost by tensor size")
    lines(axes[0], rows, cases, labels, "step_mean_us", "Step time (µs)", log=True)
    lines(axes[1], rows, cases, labels, "microbatches_per_s", "Microbatches/s", log=True)
    for ax in axes:
        ax.set_xlabel("Tensor size (KiB), each direction")
    legend(axes[0])
    save(fig, output, "03-synthetic-size")

    fig, axes = axes_grid("Microbatch count and stage waiting")
    counts = ["mb-2", "mb-4", "size-1024k", "mb-16", "mb-32"]
    lines(axes[0], rows, counts, ["2", "4", "8", "16", "32"], "microbatches_per_s", "Microbatches/s")
    axes[0].set_xlabel("Microbatches per 1 MiB step")
    lines(axes[1], rows, cases, labels, "rank1_dependency_us_mean", "Stage B activation wait per step (µs)")
    axes[1].set_xlabel("Tensor size (KiB), each direction")
    legend(axes[0])
    save(fig, output, "04-microbatches-and-wait")

    fig, axes = axes_grid("Local send-completion tails")
    lines(axes[0], rows, cases, labels, "rank0_activation_send_p95_us", "Activation send p95 (µs)", log=True)
    lines(axes[1], rows, cases, labels, "rank1_gradient_send_p95_us", "Gradient send p95 (µs)", log=True)
    for ax in axes:
        ax.set_xlabel("Tensor size (KiB), each direction")
    legend(axes[0])
    save(fig, output, "05-send-tails")

    paired = load_csv(directory, "contrasts")
    indexed = {(row["library"], row["case"]): row for row in paired}
    panels = [np.array([[float(indexed[library, ("size-{}k".format(size) if us == 50
                     else "compute-{}k-{}us".format(size, us))]["step_mean_us_shared_over_dedicated_mean"])
                         for size in (64, 1024)] for us in (0, 50, 500)]) for library in ("lci", "mpi")]
    limit = max(.025, max(np.max(np.abs(panel - 1)) for panel in panels))
    fig, axes = axes_grid("Paired dedicated speedup by compute dose", height=3.65)
    for ax, panel, library in zip(axes, panels, ("LCI", "MPI")):
        im = ax.imshow(panel, cmap="RdBu", norm=TwoSlopeNorm(1, 1 - limit, 1 + limit), aspect="auto")
        ax.set_title(library, loc="left", weight="bold")
        ax.set_xticks([0, 1], ["64 KiB", "1 MiB"])
        ax.set_yticks([0, 1, 2], ["0", "50", "500"])
        ax.set_ylabel("Synthetic compute per action (µs)")
        ax.grid(False)
        for row, col in np.ndindex(panel.shape):
            value = panel[row, col]
            ax.text(col, row, "{:.3f}×".format(value), ha="center", va="center",
                    color="white" if abs(value - 1) > .55 * limit else "#20242a", weight="bold")
    fig.colorbar(im, ax=list(axes), label="Shared time / dedicated time")
    save(fig, output, "06-paired-speedup")

    fig, axes = axes_grid("Stage time breakdown at the 1 MiB operating point")
    selected = load_csv(directory, "conditions")
    for rank, ax in enumerate(axes):
        ax.set_title("Stage {}".format("AB"[rank]), loc="left", weight="bold")
        group = [next(row for row in selected if row["case"] == "size-1024k" and
                      (row["library"], row["layout"]) == (library, layout))
                 for library, layout, _, _ in SERIES]
        bottom = np.zeros(4)
        for metric, name, color in (("compute", "Compute", "#189077"), ("dependency", "Dependency", "#edac65"),
                                    ("sync", "Barrier", "#5878a4"), ("other", "Other", "#c2bdc1")):
            values = [float(row["rank{}_{}_us_mean_mean".format(rank, metric)]) for row in group]
            ax.bar(range(4), values, bottom=bottom, label=name, color=color, width=.70)
            bottom += values
        ax.set_xticks(range(4), ["LCI\nshared", "LCI\ndedicated", "MPI\nshared", "MPI\ndedicated"])
        ax.set_ylabel("Mean local step time (µs)")
    legend(axes[0])
    save(fig, output, "07-stage-breakdown")


def mlp(directory, output):
    rows = load_csv(directory, "conditions")
    fig, axes = axes_grid("Real distributed MLP throughput")
    lines(axes[0], rows, ["mlp-1k", "mlp-16k", "mlp-64k", "mlp-256k"],
          ["1", "16", "64", "256"], "samples_per_s", "Samples/s", log=True)
    axes[0].set_xlabel("Activation and gradient tensors (KiB), eight microbatches")
    lines(axes[1], rows, ["mlp-16k-mb2", "mlp-16k", "mlp-16k-mb16", "mlp-16k-serial"],
          ["2", "8", "16", "8 serial"], "samples_per_s", "Samples/s")
    axes[1].set_xlabel("Microbatches per step, 16 KiB tensors")
    legend(axes[0])
    save(fig, output, "08-mlp-throughput")

    fig, axes = axes_grid("Training loss of the deterministic CPU MLP", cols=1, width=7.0)
    rows = load_csv(directory, "loss-series")
    for case, label, color in (("mlp-1k", "1 KiB", "#007766"), ("mlp-16k", "16 KiB", "#5878a4"),
                               ("mlp-256k", "256 KiB", "#a24623")):
        steps = [row for row in rows if row["case"] == case]
        axes[0].plot([int(step["completed_step"]) for step in steps],
                     [float(step["loss"]) for step in steps], color=color, label=label)
    axes[0].set_xlabel("Completed training step, including excluded warmup")
    axes[0].set_ylabel("Mean squared error")
    legend(axes[0])
    save(fig, output, "09-training-loss")


def diagnostics(directory, output):
    rows = load_csv(directory, "conditions")
    fig, axes = axes_grid("Direction-control payload throughput")
    for ax, size in zip(axes, (64, 1024)):
        cases = ["wire-{}k-one".format(size), "wire-{}k-both".format(size)]
        lines(ax, rows, cases, ["Activation only", "Both directions"], "activation_payload_gbps",
              "Activation payload (Gb/s)")
        ax.set_title("{} KiB tensors".format(size), loc="left", weight="bold")
    legend(axes[0])
    save(fig, output, "10-direction-control")


def background(directory, output):
    rows = load_csv(directory, "conditions")
    pairs = load_csv(directory, "matched-controls")
    fig, axes = axes_grid("Pipeline training while bulk traffic shares the port", height=3.8)
    cases = ["bg-none", "bg-idle", "bg-cpu", "bg-activation-shared", "bg-activation-isolated",
             "bg-gradient-shared", "bg-gradient-isolated"]
    lines(axes[0], rows, cases, ["None", "Idle", "CPU", "A share", "A isolate", "G share", "G isolate"],
          "training_mean_us", "Local training completion (µs)")
    axes[0].tick_params(axis="x", rotation=28)
    legend(axes[0])
    for offset, (library, layout, color, marker) in enumerate(SERIES):
        data = {row["case"]: row for row in pairs if row["library"] == library and row["layout"] == layout
                and row["comparison"].endswith("bulk shared / isolated")}
        group = [data[key] for key in ("bg-activation-shared", "bg-gradient-shared")]
        axes[1].errorbar(np.arange(2) + (offset - 1.5) * .11,
                         [float(row["ratio_mean"]) for row in group],
                         yerr=[float(row["ratio_sd"]) for row in group],
                         fmt=marker, color=color, capsize=2.5)
    axes[1].axhline(1, color="#6a737d", linestyle=":", linewidth=1)
    axes[1].set_xticks([0, 1], ["Activation direction", "Gradient direction"])
    axes[1].set_ylabel("Bulk shared / isolated training time")
    save(fig, output, "11-background")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    architecture(args.output)
    for directory in sorted((args.results / "processed").iterdir()):
        info = read_audit(directory)
        if info["mode"] == "pilot":
            timeline(directory, args.output)
        elif info["mode"] == "synthetic":
            synthetic(directory, args.output)
        elif info["mode"] == "mlp":
            mlp(directory, args.output)
        elif info["mode"] == "controls":
            diagnostics(directory, args.output)
        elif info["mode"] == "background":
            background(directory, args.output)


if __name__ == "__main__":
    main()
