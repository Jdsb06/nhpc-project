#!/usr/bin/env python3
"""Launch independently pinned two-rank jobs within a PBS allocation."""
import argparse
import gzip
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import time
from pathlib import Path

LIBRARIES = ("lci", "mpi")
LAYOUTS = ("shared", "dedicated")


def matrix(config, phase):
    section = config[phase]
    variants = [(case, library, layout) for case in section["cases"]
                for library in LIBRARIES for layout in LAYOUTS]
    if len({case["name"] for case in section["cases"]}) != len(section["cases"]):
        raise ValueError("duplicate case names")
    rng = random.Random(config["seed"])
    order = 0
    for block in range(1, section["repetitions"] + 1):
        shuffled = variants[:]
        rng.shuffle(shuffled)
        for case, library, layout in shuffled:
            order += 1
            yield {
                "order": order, "block": block, "case": case["name"], "kind": case["kind"],
                "library": library, "layout": layout, "schedule": case.get("schedule", "1f1b"),
                "mb": case["mb"], "warmup": section["warmup"], "steps": section["steps"],
                "validate": int(phase == "pilot"),
                "shape": case.get("shape", []), "compute": case.get("compute", [0] * 4),
                "tensor": (case.get("tensor") or [4 * case["shape"][2] * case["shape"][4]] * 2),
            }


def arguments(trial, directory):
    return [str(directory), trial["layout"], trial["kind"], trial["schedule"],
            str(trial["mb"]), str(trial["warmup"]), str(trial["steps"]), str(trial["validate"])] + [
                str(number) for number in trial["tensor"] + trial["compute"]
            ] + [",".join(map(str, trial["shape"])) or "-"]


def records(path, prefix):
    with path.open() as source:
        return [dict(item.split("=", 1) for item in line.split()[1:])
                for line in source if line.startswith(prefix + " ")]


def validate_log(directory, trial, hosts, pilot):
    log = directory / "rank.log"
    placements = sorted(records(log, "PLACEMENT"), key=lambda item: int(item["rank"]))
    threads = {(int(row["rank"]), row["role"], row["cpu"]) for row in records(log, "THREAD")}
    resources = records(log, "RESOURCE")
    validation = records(log, "VALIDATED")
    if len(placements) != 2 or len(resources) != 4 or len(validation) != 2:
        raise ValueError("missing rank, mapping, or correctness evidence")
    if {int(row["rank"]) for row in validation} != {0, 1}:
        raise ValueError("missing correctness evidence for a rank")
    for rank, (host, placement) in enumerate(zip(hosts, placements)):
        if (int(placement["rank"]) != rank or host.split(".")[0] != placement["host"] or
                placement["nic_numa"] != placement["numa"] or int(placement["numa"]) < 0):
            raise ValueError("invalid physical placement or NIC-local NUMA node")
        stage, progress = placement["cpus"].split(",")
        if stage == progress or (rank, "stage", stage) not in threads or (rank, "progress", progress) not in threads:
            raise ValueError("invalid thread affinity")
        mapping = {int(row["stream"]): int(row["id"]) for row in resources if int(row["rank"]) == rank}
        dedicated = trial["layout"] == "dedicated"
        if set(mapping) != {0, 1} or len(set(mapping.values())) != (2 if dedicated else 1):
            raise ValueError("invalid stream resource assignment")
        if trial["library"] == "mpi" and mapping != ({0: 1, 1: 2} if dedicated else {0: 0, 1: 0}):
            raise ValueError("unexpected MPI VCI mapping")
    if any(int(row["checked"]) != trial["validate"] for row in validation):
        raise ValueError("unexpected correctness check mode")
    if pilot:
        if trial["library"] == "mpi":
            logs = list(directory.glob("ucx.*.log"))
            device = os.environ["UCX_NET_DEVICES"]
            if len(logs) < 2 or not all(re.search(r"(rc_verbs|rc_mlx5)/" + re.escape(device),
                                                  path.read_text()) for path in logs):
                raise ValueError("UCX RC transport missing for one or both nodes")
        else:
            marker = "Select the best device " + os.environ["UCX_NET_DEVICES"] + "."
            if log.read_text().count(marker) < 2:
                raise ValueError("LCI verbs device missing for one or both nodes")
    for rank in range(2):
        for suffix in ("steps", "events"):
            if not (directory / ("rank{}-{}.csv".format(rank, suffix))).stat().st_size:
                raise ValueError("missing measurement rows")


def launch(run, source, hosts, trial, pilot):
    trial["id"] = "{:04d}-{}-{}-{}".format(trial["order"], trial["case"],
                                          trial["library"], trial["layout"])
    directory = run / "trials" / trial["id"]
    directory.mkdir()
    executable = run / "bin" / ("pipeline_" + trial["library"])
    trial["binary_sha256"] = hashlib.sha256(executable.read_bytes()).hexdigest()
    env = os.environ.copy()
    env["MPIR_CVAR_CH4_NUM_VCIS"] = "3" if trial["layout"] == "dedicated" else "1"
    if pilot and trial["library"] == "mpi":
        env.update(UCX_LOG_LEVEL="info", UCX_LOG_FILE=str(directory / "ucx.%h.%p.log"))
    if pilot and trial["library"] == "lci":
        env.update(LCI_LOG_LEVEL="info", LCI_LOG_WHITELIST="ibv", LCI_LOG_OUTFILE="stderr")
    device = env["UCX_NET_DEVICES"].split(":")[0]
    command = ["timeout", "-k", "5", "75", "mpiexec", "-n", "2", "-ppn", "1", "-f",
               str(run / "nodes"), "-bind-to", "none", "python3",
               str(source / "extension/scripts/place.py"), device,
               ",".join(hosts), str(executable)] + arguments(trial, directory)
    trial["command"] = command
    trial["environment"] = {key: value for key, value in env.items()
                            if key.startswith(("MPIR_CVAR_", "LCI_", "UCX_"))}
    start = time.monotonic()
    try:
        with (directory / "rank.log").open("wb") as output:
            subprocess.run(command, env=env, stdout=output, stderr=subprocess.STDOUT, check=True)
        validate_log(directory, trial, hosts, pilot)
        if not pilot:
            for path in directory.glob("*.csv"):
                with path.open("rb") as data, gzip.open(str(path) + ".gz", "wb", compresslevel=2) as file:
                    shutil.copyfileobj(data, file)
                path.unlink()
        trial["status"] = "pass"
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        trial.update(status="fail", error=str(error))
    trial["wall_seconds"] = time.monotonic() - start
    return trial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("phase")
    args = parser.parse_args()
    config = json.loads((args.run / "matrix.json").read_text())
    plan = list(matrix(config, args.phase))
    hosts = (args.run / "nodes").read_text().splitlines()
    identity = json.loads((args.run / "provenance.json").read_text())
    (args.run / "trials").mkdir()
    (args.run / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    failures = 0
    with (args.run / "manifest.jsonl").open("w") as manifest:
        for trial in plan:
            trial.update(identity)
            row = launch(args.run, args.source, hosts, trial, args.phase == "pilot")
            failures += row["status"] != "pass"
            manifest.write(json.dumps(row, sort_keys=True) + "\n")
            manifest.flush()
            print(row["id"], row["status"], row.get("error", ""), flush=True)
            if failures and args.phase == "pilot":
                break
    completion = dict(mode=args.phase, trials=len(plan), finished=trial["order"], failures=failures,
                      status="fail" if failures else "pass")
    (args.run / "completion.json").write_text(json.dumps(completion, indent=2) + "\n")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
