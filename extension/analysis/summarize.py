#!/usr/bin/env python3
"""Audit one complete NHPC run and generate trial-level and condition-level tables."""

import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path
from statistics import mean, stdev
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from run import conditions, validate_log

KEYS = ("library", "layout", "mode", "probe_bytes", "workers", "bulk_bytes")
RTT = ("mean_us", "median_us", "p95_us", "p99_us", "max_us", "sample_sd_us")
RATIOS = ("median_slowdown", "p99_slowdown")
METRICS = RTT + ("background_gbps",) + RATIOS


def read_samples(path, count):
    with path.open("rb") as stream:
        if stream.readline().strip() != b"sample,rtt_ns":
            raise ValueError(f"bad sample header in {path}")
        samples = np.loadtxt(stream, delimiter=",", dtype=np.uint64, ndmin=2)
    if samples.shape != (count, 2) or not np.array_equal(samples[:, 0], np.arange(count)):
        raise ValueError(f"bad sample count or indices in {path}")
    if np.any(samples[:, 1] == 0):
        raise ValueError(f"zero RTT in {path}")
    return samples[:, 1]


def key(row):
    return tuple(row[name] for name in KEYS)


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def trial_statistics(values):
    us = values.astype(np.float64) / 1000
    median, p95, p99 = np.quantile(us, (0.5, 0.95, 0.99))
    return dict(zip(RTT, map(float, (us.mean(), median, p95, p99, us.max(), us.std(ddof=1)))))


def audit(run, phase):
    config = json.loads((run / "matrix.json").read_text())
    completion = json.loads((run / "completion.json").read_text())
    nreps = config["repetitions"] if phase == "campaign" else 1
    expected = {(condition, rep) for condition in conditions(config, phase)
                for rep in range(1, nreps + 1)}
    if (completion["phase"] != phase or completion["status"] != "pass"
            or completion["trials"] != len(expected) or completion["repetitions"] != nreps):
        raise ValueError("complete passing run required")
    hosts = (run / "nodes").read_text().splitlines()
    manifest = (run / "manifest.jsonl").read_bytes()
    evidence = hashlib.sha256(manifest)
    seen = set()
    positions = set()
    rows = []
    samples_expected = config["samples" if phase == "campaign" else "pilot_samples"]
    warmup_expected = config["warmup" if phase == "campaign" else "pilot_warmup"]
    for line in manifest.splitlines():
        trial = json.loads(line)
        condition = key(trial)
        group = (condition, trial["trial"])
        position = trial["order"]
        if (group not in expected or group in seen or position in positions
                or trial["status"] != "pass" or trial["exit_status"] != 0
                or trial["sample_count"] != samples_expected or trial["warmup"] != warmup_expected
                or trial["job_id"] != run.name or trial["nodes"] != hosts):
            raise ValueError(f"invalid manifest row {trial['experiment_id']}")
        seen.add(group)
        positions.add(position)
        library, layout, mode, probe, workers, bulk = condition
        if trial["resource_count"] != (workers + 1 if layout == "dedicated" else 1):
            raise ValueError("incorrect manifest resource count")
        log = run / trial["log_path"]
        placement, resources, overlap, window = validate_log(log, library, layout, mode, workers, bulk, hosts)
        for name, value in (("placement", placement), ("resources", resources),
                            ("overlap", overlap), ("elapsed_ns", window["elapsed_ns"]),
                            ("bulk_payload_bytes", window["bulk_bytes"]),
                            ("bulk_delivered", window["bulk_delivered"])):
            if trial[name] != value:
                raise ValueError(f"inconsistent {name} in {trial['experiment_id']}")
        if trial["background_gbps"] != 8.0 * window["bulk_bytes"] / window["elapsed_ns"]:
            raise ValueError("inconsistent payload throughput")
        samples = read_samples(run / trial["sample_path"], samples_expected)
        if int(samples.sum()) > window["elapsed_ns"]:
            raise ValueError(f"RTTs exceed the measured window in {trial['experiment_id']}")
        evidence.update(samples.astype("<u8", copy=False).tobytes())
        evidence.update(log.read_bytes())
        info = ("experiment_id", "timestamp", "job_id", "trial", "order", "resource_count",
                "sample_count", "warmup", "elapsed_ns", "bulk_delivered", "bulk_payload_bytes",
                "background_gbps", "wall_seconds", "sample_path", "log_path")
        row = dict(zip(KEYS, condition))
        row.update({name: trial[name] for name in info})
        row.update(nodes=";".join(hosts),
                   cpu_affinity=";".join(",".join(p["cpus"].split(",")[:workers + 1]) for p in placement),
                   numa=";".join(p["numa"] for p in placement),
                   runtime=json.dumps(trial["runtime"], sort_keys=True, separators=(",", ":")))
        row.update(trial_statistics(samples))
        rows.append(row)
    if seen != expected or positions != set(range(1, len(expected) + 1)):
        raise ValueError("the experiment matrix or execution order is incomplete")
    baselines = {(r["library"], r["probe_bytes"], r["trial"]): r for r in rows if r["mode"] == "none"}
    for row in rows:
        baseline = baselines.get((row["library"], row["probe_bytes"], row["trial"]))
        for metric in ("median", "p99"):
            row[metric + "_slowdown"] = row[metric + "_us"] / baseline[metric + "_us"] if baseline else ""
    return rows, config, evidence.hexdigest()


def aggregate(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    summaries = []
    for condition, group in sorted(groups.items()):
        row = dict(zip(KEYS, condition), n_trials=len(group))
        for metric in METRICS:
            values = [r[metric] for r in group if r[metric] != ""]
            row[f"{metric}_mean"] = mean(values) if values else ""
            row[f"{metric}_trial_sd"] = stdev(values) if len(values) > 1 else ""
            row[f"{metric}_min"] = min(values) if values else ""
            row[f"{metric}_max"] = max(values) if values else ""
        summaries.append(row)
    return summaries


def contrasts(rows):
    """Pair by repetition and report dedicated/shared and LCI/MPI ratios."""
    by_condition = defaultdict(dict)
    for row in rows:
        by_condition[key(row)][row["trial"]] = row
    result = []
    metrics = ("median_us", "p95_us", "p99_us", "background_gbps")
    for comparison, index, first, second in (("dedicated_over_shared", 1, "dedicated", "shared"),
                                               ("lci_over_mpi", 0, "lci", "mpi")):
        for condition, left in sorted(by_condition.items()):
            if condition[index] != first:
                continue
            pair = (*condition[:index], second, *condition[index + 1:])
            right = by_condition.get(pair, {})
            pairs = [(left[rep], right[rep]) for rep in sorted(left.keys() & right.keys())]
            if not pairs:
                continue
            row = dict(comparison=comparison, **dict(zip(KEYS, condition)), n_pairs=len(pairs))
            for metric in metrics:
                ratios = [a[metric] / b[metric] for a, b in pairs if b[metric] > 0]
                row[f"{metric}_ratio_mean"] = mean(ratios) if ratios else ""
                row[f"{metric}_ratio_trial_sd"] = stdev(ratios) if len(ratios) > 1 else ""
            result.append(row)
    return result


def serialization_bands(rows, run):
    """Describe RTT clusters around whole 1 MiB transfer times at the measured rate."""
    baselines = {(r["library"], r["probe_bytes"], r["trial"]): r["median_us"]
                 for r in rows if r["mode"] == "none"}
    result = []
    for trial in rows:
        if trial["mode"] != "active" or trial["bulk_bytes"] != 1048576:
            continue
        baseline = baselines[(trial["library"], trial["probe_bytes"], trial["trial"])]
        us_per_transfer = 8 * trial["bulk_bytes"] / trial["background_gbps"] / 1000
        rtt = read_samples(run / trial["sample_path"], trial["sample_count"]) / 1000
        normalized = (rtt - baseline) / us_per_transfer
        nearest = np.rint(normalized)
        # The band is narrow enough to leave gaps between adjacent multiples.
        within = np.abs(normalized - nearest) <= 0.07
        fractions = [float(np.mean(within & (nearest == k))) for k in range(9)]
        row = {name: trial[name] for name in KEYS + ("experiment_id", "trial")}
        row.update(transfer_us_at_bulk_rate=us_per_transfer, baseline_median_us=baseline,
                   band_half_width_transfers=0.07,
                   fraction_near_positive_multiples=sum(fractions[1:trial["workers"] + 1]))
        row.update({f"fraction_near_{k}": fraction for k, fraction in enumerate(fractions)})
        result.append(row)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--phase", choices=("pilot", "campaign"), default="campaign")
    args = parser.parse_args()
    rows, config, evidence = audit(args.run, args.phase)
    summaries = aggregate(rows)
    args.output.mkdir(parents=True, exist_ok=True)
    write_csv(args.output / "trials.csv", rows)
    write_csv(args.output / "summary.csv", summaries)
    comparisons = contrasts(rows)
    if comparisons:
        write_csv(args.output / "contrasts.csv", comparisons)
    if args.phase == "campaign":
        write_csv(args.output / "serialization-bands.csv", serialization_bands(rows, args.run))
    checksums = {}
    for line in (args.run / "binary.sha256").read_text().splitlines():
        digest, filename = line.split(maxsplit=1)
        if len(digest) != 64 or int(digest, 16) < 0:
            raise ValueError("invalid binary checksum")
        checksums[Path(filename).name] = digest
    if set(checksums) != {"mpi_latency", "lci_latency"}:
        raise ValueError("both binary checksums are required")
    snapshot = (args.run / "snapshot").read_text().strip()
    report = dict(job_id=args.run.name, phase=args.phase, source_snapshot=snapshot,
                  binary_sha256=checksums, trials=len(rows), configurations=len(summaries),
                  samples=sum(r["sample_count"] for r in rows), repetitions=len({row["trial"] for row in rows}),
                  node_order=rows[0]["nodes"].split(";"), sample_log_manifest_sha256=evidence,
                  max_background_gbps=max(r["background_gbps"] for r in rows), status="pass")
    (args.output / "audit.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
