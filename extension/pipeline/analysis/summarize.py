#!/usr/bin/env python3
"""Audit PBS pipeline trials and compute launch-level, condition, and paired statistics."""
import argparse
import csv
import gzip
import hashlib
import itertools
import json
import math
import os
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from run import PILOTS, matrix, records, validate_log  # noqa: E402


def load_csv(directory, name):
    path = directory / (name + ".csv")
    source = path.open() if path.exists() else gzip.open(str(path) + ".gz", "rt")
    with source:
        return list(csv.DictReader(source))


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def quantile(numbers, p):
    ordered = sorted(numbers)
    index = p * (len(ordered) - 1)
    low = int(index)
    return ordered[low] + (ordered[min(low + 1, len(ordered) - 1)] - ordered[low]) * (index - low)


def union(intervals):
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def intersect(first, second):
    total = 0
    left = right = 0
    while left < len(first) and right < len(second):
        start1, end1 = first[left]
        start2, end2 = second[right]
        total += max(0, min(end1, end2) - max(start1, start2))
        if end1 < end2:
            left += 1
        else:
            right += 1
    return total


def expected_actions(rank, count, schedule):
    if rank == 1 or schedule == "serial" or count == 1:
        return [(op, mb, "steady") for mb in range(count) for op in ("F", "B")]
    steady = [action for mb in range(1, count)
              for action in [("F", mb, "steady"), ("B", mb - 1, "steady")]]
    return [("F", 0, "warmup")] + steady + [("B", count - 1, "drain")]


def timing_metrics(directory, trial, rank):
    count = trial["mb"]
    diagnostic = trial["kind"] in ("unidir", "bidir")
    background = trial.get("background", {})
    counts = {0: count}
    if trial["kind"] != "unidir":
        counts[1] = count
    if background.get("activity") == "bulk":
        counts[2] = background["messages"]
    steps = load_csv(directory, "rank{}-steps".format(rank))
    events = load_csv(directory, "rank{}-events".format(rank))
    by_step = defaultdict(list)
    for row in events:
        by_step[int(row["step"])].append(row)
    check(len(steps) == trial["steps"] and set(by_step) == set(range(len(steps))),
          "incorrect number of step records")
    delays = defaultdict(list)
    means = defaultdict(list)
    loss = []
    time_values, training_values = [], []
    for step, row in enumerate(steps):
        check(int(row["step"]) == step, "step sequence differs")
        elapsed, compute, sync, update, progress, polls = (
            int(row[key]) for key in ("elapsed", "compute", "sync", "update", "progress", "polls"))
        training = int(row.get("training", elapsed))
        background_active = int(row.get("background_active", 0))
        background_iterations = int(row.get("background_iterations", 0))
        loss.append(float(row["loss"]))
        check(elapsed > 0 and min(compute, sync, update, progress) >= 0 and polls > 0 and
              compute + sync + update <= elapsed and progress <= elapsed and
              math.isfinite(loss[-1]) and loss[-1] >= 0, "invalid timing or loss record")
        time_values.append(elapsed)
        training_values.append(training)
        if background:
            check(0 < training <= elapsed - sync and background_active >= 0 and background_iterations >= 0,
                  "invalid background or training timing")
            activity = background["activity"]
            if activity in ("none", "idle"):
                check(background_active == background_iterations == 0, "passive worker executed activity")
            if activity == "bulk":
                check(background_active > 0 and background_iterations == 0, "invalid bulk worker activity")
            means["background_active_us"].append(background_active / 1000)
            means["background_iterations"].append(background_iterations)
            means["background_drain_us"].append((elapsed - sync - training) / 1000)
        actions, transfers = [], {}
        retries = 0
        for event in by_step[step]:
            start, end, ready, mb, retry = (int(event[key]) for key in
                                           ("start", "end", "ready", "mb", "retries"))
            check(0 <= ready <= start <= end <= elapsed and 0 <= mb and retry >= 0,
                  "invalid event timing or microbatch")
            kind = event["kind"]
            if kind in ("F", "B"):
                actions.append((kind, mb, event["phase"], ready, start, end))
            else:
                stream = int(event["stream"])
                sender = background["source"] if stream == 2 else stream
                check(stream in counts and mb < counts[stream] and
                      kind == ("send" if rank == sender else "recv") and
                      (stream, mb) not in transfers, "invalid or duplicate transfer")
                if background and stream != 2:
                    check(end <= training, "pipeline transfer remained incomplete at training end")
                transfers[stream, mb] = (ready, start, end)
                channel = ("activation", "gradient", "background")[stream] + "_" + kind
                delays[channel].append((end - start) / 1000)
                delays[channel + "_dispatch"].append((start - ready) / 1000)
                retries += retry
        check(set(transfers) == {(stream, mb) for stream, limit in counts.items() for mb in range(limit)},
              "missing transfer")
        expected = [] if diagnostic else expected_actions(rank, count, trial["schedule"])
        check([entry[:3] for entry in actions] == expected, "pipeline ordering differs")
        computation, phase_times = [], {}
        previous = waits = 0
        for kind, mb, phase, ready, start, end in actions:
            check(previous <= ready, "overlapping stage compute events")
            previous = end
            computation.append((start, end))
            first, _ = phase_times.get(phase, (ready, end))
            phase_times[phase] = (first, end)
            delays["forward" if kind == "F" else "backward"].append((end - start) / 1000)
            if (rank, kind) in ((0, "B"), (1, "F")):
                stream = 1 - rank
                received = transfers[stream, mb][2]
                check(received <= start, "computation began before required tensor arrived")
                wait = max(0, received - ready)
                waits += wait
                key = "activation_wait" if stream == 0 else "gradient_wait"
                delays[key].append(wait / 1000)
            if (rank, kind) in ((0, "F"), (1, "B")):
                stream = rank
                check(end <= transfers[stream, mb][0], "send became ready before computation completed")
        check(sum(end - start for start, end in computation) == compute and
              waits + compute + sync + update <= elapsed, "inconsistent stage duration breakdown")
        flight = []
        for stream, limit in counts.items():
            stream_intervals = [transfers[stream, mb][1:] for mb in range(limit)]
            check(all(left[1] <= right[0] for left, right in zip(stream_intervals, stream_intervals[1:])),
                  "stream exceeds one outstanding request")
            flight.append(stream_intervals)
        both = intersect(*flight[:2]) if len(flight) >= 2 else 0
        any_flight = union(itertools.chain.from_iterable(flight[:2]))
        if 2 in counts:
            background_flight = flight[2]
            bg_overlap = intersect(any_flight, background_flight)
            triple = intersect(union([(max(a, c), min(b, d)) for a, b in flight[0]
                                     for c, d in flight[1] if max(a, c) < min(b, d)]),
                               background_flight)
            means["background_pipeline_overlap_us"].append(bg_overlap / 1000)
            means["background_training_overlap_us"].append(intersect([(0, training)], background_flight) / 1000)
        else:
            bg_overlap = triple = 0
        active = sum(end - start for start, end in any_flight)
        compute_overlap = intersect(computation, any_flight)
        means["duplex_us"].append(both / 1000)
        means["duplex_steps"].append(int(both > 0))
        means["outstanding_max"].append(3 if triple > 0 else 2 if both > 0 or bg_overlap > 0 else 1)
        means["api_active_us"].append(active / 1000)
        means["compute_overlap_us"].append(compute_overlap / 1000)
        means["compute_overlap_steps"].append(int(compute_overlap > 0))
        means["utilization_pct"].append(100 * compute / elapsed)
        means["compute_us"].append(compute / 1000)
        means["non_compute_us"].append((elapsed - compute - update) / 1000)
        means["dependency_us"].append(waits / 1000)
        means["sync_us"].append(sync / 1000)
        means["update_us"].append(update / 1000)
        means["other_us"].append((elapsed - waits - compute - sync - update) / 1000)
        means["progress_us"].append(progress / 1000)
        means["progress_iterations"].append(polls)
        means["post_retries"].append(retries)
        for phase in ("warmup", "steady", "drain"):
            start, end = phase_times.get(phase, (0, 0))
            means[phase + "_action_us"].append((end - start) / 1000)
    if background.get("activity") == "cpu":
        check(any(means["background_iterations"]), "CPU-only worker never executed")
    if 2 in counts:
        check(any(means["background_training_overlap_us"]), "bulk traffic never overlapped training")
    metrics = {"rank{}_{}_mean".format(rank, key): statistics.mean(values)
               for key, values in means.items()}
    for key, values in delays.items():
        metrics.update({"rank{}_{}_{}".format(rank, key, suffix): value
                        for suffix, value in quantiles(values).items()})
    return time_values, metrics, loss, training_values


def quantiles(values):
    result = {"median_us": statistics.median(values)}
    if len(values) >= 20:
        result["p95_us"] = quantile(values, .95)
    if len(values) >= 100:
        result["p99_us"] = quantile(values, .99)
    return result


def single_launch(run, trial):
    directory = run / "trials" / trial["id"]
    first, metrics_a, _, train_a = timing_metrics(directory, trial, 0)
    second, metrics_b, losses, train_b = timing_metrics(directory, trial, 1)
    # The two local durations each end at the intra-step synchronization. The
    # launch reports the larger of the local elapsed durations for each step.
    seconds = [max(a, b) / 1e9 for a, b in zip(first, second)]
    step_us = [sample * 1e6 for sample in seconds]
    total = sum(seconds)
    samples = trial["shape"][-1] if trial["shape"] else None
    batch_rate = len(seconds) * trial["mb"] / total
    result = {
        "case": trial["case"], "library": trial["library"], "layout": trial["layout"],
        "kind": trial["kind"], "block": trial["block"], "id": trial["id"],
        "tensor_a": trial["tensor"][0], "tensor_g": trial["tensor"][1],
        "compute": "/".join(map(str, trial["compute"])), "mb": trial["mb"],
        "schedule": trial["schedule"], "steps": len(seconds), "total_s": total,
        "step_mean_us": statistics.mean(step_us), "microbatches_per_s": batch_rate,
        "activation_payload_gbps": batch_rate * trial["tensor"][0] * 8 / 1e9,
    }
    result.update({"step_" + key: value for key, value in quantiles(step_us).items()})
    if "background" in trial:
        bg = trial["background"]
        training_us = [max(a, b) / 1000 for a, b in zip(train_a, train_b)]
        result.update(training_mean_us=statistics.mean(training_us), background_activity=bg["activity"],
                      background_source=bg["source"], background_isolated=bg["isolated"])
        if bg["activity"] == "bulk":
            result["background_payload_gbps"] = len(seconds) * bg["bytes"] * bg["messages"] * 8 / total / 1e9
    if trial["kind"] != "unidir":
        result["gradient_payload_gbps"] = batch_rate * trial["tensor"][1] * 8 / 1e9
    if samples is not None:
        result.update(samples_per_s=batch_rate * samples, initial_measured_loss=losses[0],
                      final_loss=losses[-1],
                      loss_sha256=hashlib.sha256(repr(losses).encode()).hexdigest())
    result.update(metrics_a)
    result.update(metrics_b)
    if trial["kind"] in ("synth", "mlp"):
        work_us = metrics_a["rank0_compute_us_mean"] + metrics_b["rank1_compute_us_mean"]
        result["stage_compute_efficiency_pct"] = 100 * work_us / (2 * result["step_mean_us"])
    return result


def aggregate(launches):
    groups = defaultdict(list)
    for row in launches:
        groups[row["case"], row["library"], row["layout"]].append(row)
    conditions = []
    fields = ("case", "kind", "library", "layout", "tensor_a", "tensor_g", "mb", "compute", "schedule",
              "background_activity", "background_source", "background_isolated")
    for _, rows in sorted(groups.items()):
        result = {key: rows[0][key] for key in fields if key in rows[0]}
        result["launches"] = len(rows)
        for key, value in rows[0].items():
            if key in fields or key in ("block", "steps") or not isinstance(value, (int, float)):
                continue
            values = [row[key] for row in rows]
            result[key + "_mean"] = statistics.mean(values)
            result[key + "_sd"] = statistics.stdev(values) if len(values) >= 2 else None
        conditions.append(result)
    return conditions


def compare(launches):
    index = {(row["case"], row["library"], row["block"], row["layout"]): row for row in launches}
    pairs = []
    keys = ("step_mean_us", "training_mean_us", "rank0_dependency_us_mean", "rank1_dependency_us_mean",
            "rank0_activation_send_p95_us", "rank1_gradient_send_p95_us",
            "rank0_activation_send_p99_us", "rank1_gradient_send_p99_us")
    for (case, library, block, layout), shared in sorted(index.items()):
        if layout != "shared":
            continue
        dedicated = index[case, library, block, "dedicated"]
        pair = {"case": case, "library": library, "block": block}
        for key in keys:
            if key in shared:
                pair[key + "_shared_minus_dedicated"] = shared[key] - dedicated[key]
                if dedicated[key] > 0:
                    pair[key + "_shared_over_dedicated"] = shared[key] / dedicated[key]
        pairs.append(pair)
    groups = defaultdict(list)
    for row in pairs:
        groups[row["case"], row["library"]].append(row)
    summaries = []
    for (case, library), rows in sorted(groups.items()):
        summary = {"case": case, "library": library, "pairs": len(rows)}
        for key in sorted(set.intersection(*(set(row) for row in rows)) - {"case", "library", "block"}):
            values = [row[key] for row in rows]
            summary[key + "_mean"] = statistics.mean(values)
            summary[key + "_sd"] = statistics.stdev(values) if len(values) >= 2 else None
            summary[key + "_min"] = min(values)
            summary[key + "_max"] = max(values)
            summary[key + "_favorable_blocks"] = sum(value > (1 if "_over_" in key else 0) for value in values)
        summaries.append(summary)
    return pairs, summaries


def matched_controls(launches, phase):
    """Measure contrasts within a block while holding other settings fixed."""
    index = {(row["case"], row["library"], row["layout"], row["block"]): row for row in launches}
    definitions = {
        "synthetic": [("serialized / 1F1B", "serial-1024k", "size-1024k", "step_mean_us")],
        "mlp": [("serialized / 1F1B", "mlp-16k-serial", "mlp-16k", "step_mean_us")],
        "controls": [("one / both directions at {} KiB".format(size), "wire-{}k-one".format(size),
                      "wire-{}k-both".format(size), "activation_payload_gbps") for size in (64, 1024)],
        "background": [
            ("idle buffer / no background buffer", "bg-idle", "bg-none", "training_mean_us"),
            ("active CPU / idle", "bg-cpu", "bg-idle", "training_mean_us"),
            ("bulk sharing activation / idle", "bg-activation-shared", "bg-idle", "training_mean_us"),
            ("bulk sharing gradient / idle", "bg-gradient-shared", "bg-idle", "training_mean_us"),
            ("activation-direction bulk shared / isolated", "bg-activation-shared",
             "bg-activation-isolated", "training_mean_us"),
            ("gradient-direction bulk shared / isolated", "bg-gradient-shared",
             "bg-gradient-isolated", "training_mean_us"),
        ],
    }
    pairs = []
    for (case, library, layout, block), row in sorted(index.items()):
        if library == "lci":
            for metric in ("step_mean_us", "rank0_dependency_us_mean", "rank1_dependency_us_mean"):
                other = index[case, "mpi", layout, block]
                pairs.append(ratio_pair("LCI / MPI", case, "LCI and MPI", layout, block,
                                        metric, row[metric], other[metric]))
        for label, numerator, denominator, metric in definitions.get(phase, ()):
            if case == numerator:
                other = index[denominator, library, layout, block]
                pairs.append(ratio_pair(label, case, library, layout, block, metric,
                                        row[metric], other[metric]))
    groups = defaultdict(list)
    for pair in pairs:
        fields = ("comparison", "case", "library", "layout", "metric")
        groups[tuple(pair[field] for field in fields)].append(pair)
    summaries = []
    for key, group in sorted(groups.items()):
        values = [row["ratio"] for row in group if row["ratio"] is not None]
        differences = [row["difference"] for row in group]
        summaries.append(dict(zip(fields, key), pairs=len(group), valid_ratios=len(values),
                              ratio_mean=statistics.mean(values) if values else None,
                              ratio_sd=statistics.stdev(values) if len(values) > 1 else None,
                              ratio_above_one=sum(value > 1 for value in values),
                              difference_mean=statistics.mean(differences),
                              difference_sd=statistics.stdev(differences) if len(differences) > 1 else None))
    return pairs, summaries


def ratio_pair(label, case, library, layout, block, metric, left, right):
    return dict(comparison=label, case=case, library=library, layout=layout, block=block,
                metric=metric, ratio=left / right if right else None, difference=left - right)


def example_records(run, phase, trials):
    if phase == "pilot":
        for trial in trials:
            if (trial["library"], trial["layout"]) != ("lci", "shared") or trial["case"] not in (
                    "trace-2", "trace-4", "trace-8"):
                continue
            for rank in range(2):
                events = load_csv(run / "trials" / trial["id"], "rank{}-events".format(rank))
                for event in events:
                    if event["step"] == "0":
                        yield dict(case=trial["case"], launch=trial["id"], rank=rank, **event)
    if phase == "mlp":
        saved = set()
        for trial in trials:
            if trial["case"] in saved:
                continue
            saved.add(trial["case"])
            for step in load_csv(run / "trials" / trial["id"], "rank1-steps"):
                yield dict(case=trial["case"], launch=trial["id"],
                           completed_step=int(step["step"]) + trial["warmup"] + 1, loss=step["loss"])


def raw_checksums(run):
    for path in sorted(run.rglob("*")):
        if path.is_file():
            digest = hashlib.sha256()
            with path.open("rb") as source:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(chunk)
            yield "{}  {}\n".format(digest.hexdigest(), path.relative_to(run))


def write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def audit(run, output, pilot=None):
    completion = json.loads((run / "completion.json").read_text())
    phase = completion["mode"]
    check(completion["status"] == "pass" and completion["failures"] == 0 and
          (run / "job-exit").read_text().strip() == "0", "PBS campaign failed")
    expected = list(matrix(json.loads((run / "matrix.json").read_text()), phase))
    manifest = (run / "manifest.jsonl").read_bytes()
    observed = [json.loads(line) for line in manifest.splitlines()]
    check(len(expected) == len(observed) == completion["trials"] == completion["finished"],
          "incomplete manifest")
    lhs = json.loads((run / "plan.json").read_text())
    check(lhs == expected, "pre-recorded randomized plan differs")
    hosts = (run / "nodes").read_text().splitlines()
    check(len(set(hosts)) == 2, "PBS allocation needs two physical hosts")
    for host in hosts:
        topology = (run / ("node-" + host + ".txt")).read_text()
        check(re.search(r"link_layer:[ \t]+InfiniBand", topology) and "PORT_ACTIVE" in topology,
              "host port did not record InfiniBand")
    provenance = json.loads((run / "provenance.json").read_text())
    hashes = {Path(path).name: digest for digest, path in
              (line.split() for line in (run / "binary.sha256").read_text().splitlines())}
    stack_files = ("compiler.txt", "mpichversion.txt", "ucx-version.txt", "lci-library.sha256")
    stack_hashes = {name: hashlib.sha256((run / name).read_bytes()).hexdigest()
                    for name in stack_files}
    if phase not in PILOTS:
        pilot_mode = "background-pilot" if phase == "background" else "pilot"
        check(pilot is not None and pilot["status"] == "pass" and pilot["mode"] == pilot_mode and
              pilot["job_id"] == provenance["pilot"] and pilot["nodes"] == hosts,
              "missing audited pilot on the same nodes")
        check(all(hashes[key] == pilot["binary_sha256"][key] for key in ("pipeline_lci", "pipeline_mpi")),
              "campaign backend binaries differ from the audited pilot")
        check(stack_hashes == pilot["stack_metadata_sha256"],
              "campaign software environment differs from the audited pilot")
    old_device = os.environ.get("UCX_NET_DEVICES")
    try:
        launches = []
        fixation = {}
        maxima = defaultdict(float)
        for plan, trial in zip(expected, observed):
            check(all(trial.get(key) == value for key, value in itertools.chain(
                    plan.items(), provenance.items())) and trial["status"] == "pass" and
                  hashes["pipeline_" + trial["library"]] == trial["binary_sha256"],
                  "trial metadata or binary identity differs")
            directory = run / "trials" / trial["id"]
            os.environ["UCX_NET_DEVICES"] = trial["environment"]["UCX_NET_DEVICES"]
            validate_log(directory, {**trial, "compressed": phase not in PILOTS}, hosts, phase in PILOTS)
            for placement in records(directory / "rank.log", "PLACEMENT"):
                rank = placement["rank"]
                check(fixation.setdefault(rank, placement) == placement, "CPU placement changed between trials")
            if trial["kind"] == "mlp" and phase == "pilot":
                for evidence in records(directory / "rank.log", "VALIDATED"):
                    for name in ("output", "loss", "activation_gradient", "parameter_gradient", "parameter"):
                        value = float(evidence[name])
                        check(math.isfinite(value) and value >= 0, "invalid MLP reference error")
                        maxima[name] = max(maxima[name], value)
            launches.append(single_launch(run, trial))
        for name in {item["case"] for item in launches if item["kind"] == "mlp"}:
            signatures = {item["loss_sha256"] for item in launches if item["case"] == name}
            check(len(signatures) == 1, "MLP loss sequence differs across configurations")
        if phase == "pilot":
            check(all(item["rank0_duplex_us_mean"] > 0 and item["rank1_duplex_us_mean"] > 0
                      for item in launches if item["kind"] == "bidir"), "full-duplex diagnostic did not overlap")
            check(all(item["rank0_compute_overlap_us_mean"] > 0 or item["rank1_compute_overlap_us_mean"] > 0
                      for item in launches if item["case"] in ("trace-4", "trace-8")),
                  "pilot has no compute and transport overlap")
    finally:
        if old_device is None:
            os.environ.pop("UCX_NET_DEVICES", None)
        else:
            os.environ["UCX_NET_DEVICES"] = old_device
    pairs, contrasts = compare(launches)
    control_pairs, control_summaries = matched_controls(launches, phase)
    checksums = "".join(raw_checksums(run))
    result = {"job_id": run.name, "mode": phase, "status": "pass", "nodes": hosts,
              "launches": len(launches), "cases": len(launches) // (expected[-1]["block"] * 4),
              "steps": sum(item["steps"] for item in launches), "world_size": 2,
              "repetitions": expected[-1]["block"], "binary_sha256": hashes,
              "stack_metadata_sha256": stack_hashes,
              "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
              "raw_checksum_list_sha256": hashlib.sha256(checksums.encode()).hexdigest(), "placement": fixation,
              "mlp_max_abs_error": dict(maxima), **provenance}
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "launches.csv", launches)
    write_csv(output / "conditions.csv", aggregate(launches))
    write_csv(output / "pairs.csv", pairs)
    write_csv(output / "contrasts.csv", contrasts)
    write_csv(output / "matched-control-pairs.csv", control_pairs)
    write_csv(output / "matched-controls.csv", control_summaries)
    if phase in ("pilot", "mlp"):
        name = "traces.csv" if phase == "pilot" else "loss-series.csv"
        write_csv(output / name, list(example_records(run, phase, observed)))
    (output / "raw-files.sha256").write_text(checksums)
    (output / "audit.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pilot", type=Path)
    args = parser.parse_args()
    pilot = json.loads(args.pilot.read_text()) if args.pilot else None
    print(json.dumps(audit(args.run, args.output, pilot), indent=2))


if __name__ == "__main__":
    main()
