#!/usr/bin/env python
"""Launch independently pinned two-rank jobs within a PBS allocation."""
from __future__ import print_function

import argparse
import glob
import gzip
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from os.path import join

clock = getattr(time, "monotonic", time.time)


def read(path, binary=False):
    with open(path, "rb" if binary else "r") as source:
        return source.read()


def write_json(path, data):
    with open(path, "w") as output:
        json.dump(data, output, indent=2)
        output.write("\n")

LIBRARIES = ("lci", "mpi")
LAYOUTS = ("shared", "dedicated")
PILOTS = ("pilot", "background-pilot")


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
        # Python 2 and Python 3 implement shuffle differently. Use the same
        # Fisher-Yates draws when the laptop independently audits the plan.
        for i in range(len(shuffled) - 1, 0, -1):
            j = int(rng.random() * (i + 1))
            shuffled[i], shuffled[j] = shuffled[j], shuffled[i]
        for case, library, layout in shuffled:
            order += 1
            trial = {
                "order": order, "block": block, "case": case["name"], "kind": case["kind"],
                "library": library, "layout": layout, "schedule": case.get("schedule", "1f1b"),
                "mb": case["mb"], "warmup": section["warmup"], "steps": section["steps"],
                "validate": int(phase in PILOTS),
                "shape": case.get("shape", []), "compute": case.get("compute", [0] * 4),
                "tensor": (case.get("tensor") or [4 * case["shape"][2] * case["shape"][4]] * 2),
            }
            if "background" in case:
                trial["background"] = case["background"]
            yield trial


def arguments(trial, directory):
    args = [str(directory), trial["layout"], trial["kind"], trial["schedule"],
            str(trial["mb"]), str(trial["warmup"]), str(trial["steps"]), str(trial["validate"])] + [
                str(number) for number in trial["tensor"] + trial["compute"]
            ] + [",".join(map(str, trial["shape"])) or "-"]
    if "background" in trial:
        bg = trial["background"]
        args.extend(str(bg[key]) for key in ("activity", "source", "isolated", "messages", "bytes"))
    return args


def records(path, prefix):
    with open(str(path)) as source:
        return [dict(item.split("=", 1) for item in line.split()[1:])
                for line in source if line.startswith(prefix + " ")]


def validate_log(directory, trial, hosts, pilot):
    directory = str(directory)
    log = join(directory, "rank.log")
    placements = sorted(records(log, "PLACEMENT"), key=lambda item: int(item["rank"]))
    threads = {(int(row["rank"]), row["role"], row["cpu"]) for row in records(log, "THREAD")}
    resources = records(log, "RESOURCE")
    validation = records(log, "VALIDATED")
    background = trial.get("background")
    streams = 2 + int(background is not None)
    if len(placements) != 2 or len(resources) != 2 * streams or len(validation) != 2:
        raise ValueError("missing rank, mapping, or correctness evidence")
    if {int(row["rank"]) for row in validation} != {0, 1}:
        raise ValueError("missing correctness evidence for a rank")
    for rank, (host, placement) in enumerate(zip(hosts, placements)):
        if (int(placement["rank"]) != rank or host.split(".")[0] != placement["host"] or
                placement["nic_numa"] != placement["numa"] or int(placement["numa"]) < 0):
            raise ValueError("invalid physical placement or NIC-local NUMA node")
        cpus = placement["cpus"].split(",")
        roles = ("stage", "progress", "background")[:streams]
        if len(set(cpus)) != streams or len(cpus) != streams or any(
                (rank, role, cpu) not in threads for role, cpu in zip(roles, cpus)):
            raise ValueError("invalid thread affinity")
        mapping = {int(row["stream"]): int(row["id"]) for row in resources if int(row["rank"]) == rank}
        dedicated = trial["layout"] == "dedicated"
        if set(mapping) != set(range(streams)) or (mapping[0] != mapping[1]) != dedicated:
            raise ValueError("invalid stream resource assignment")
        wanted = {0: 1, 1: 2} if dedicated else {0: 0, 1: 0}
        if background:
            isolated = background["isolated"]
            if isolated and mapping[2] in (mapping[0], mapping[1]):
                raise ValueError("background resource is not isolated")
            if not isolated and mapping[2] != mapping[background["source"]]:
                raise ValueError("background resource does not match the selected stream")
            wanted[2] = (3 if dedicated else 1) if isolated else wanted[background["source"]]
        if trial["library"] == "mpi" and mapping != wanted:
            raise ValueError("unexpected MPI VCI mapping")
    if any(int(row["checked"]) != trial["validate"] for row in validation):
        raise ValueError("unexpected correctness check mode")
    if pilot:
        if trial["library"] == "mpi":
            logs = glob.glob(join(directory, "ucx.*.log"))
            device = os.environ["UCX_NET_DEVICES"]
            transport = r"inter-node[^\n]*?(rc_verbs|rc_mlx5)/" + re.escape(device)
            if len(logs) < 2 or not all(re.search(transport, read(path)) for path in logs):
                raise ValueError("UCX RC transport missing for one or both nodes")
        else:
            marker = "Select the best device " + os.environ["UCX_NET_DEVICES"] + "."
            if read(log).count(marker) < 2:
                raise ValueError("LCI verbs device missing for one or both nodes")
    for rank in range(2):
        for suffix in ("steps", "events"):
            name = "rank{}-{}.csv".format(rank, suffix)
            if trial.get("compressed"):
                name += ".gz"
            if not os.path.getsize(join(directory, name)):
                raise ValueError("missing measurement rows")


def launch(run, source, hosts, trial, pilot):
    trial["id"] = "{:04d}-{}-{}-{}".format(trial["order"], trial["case"],
                                          trial["library"], trial["layout"])
    directory = join(run, "trials", trial["id"])
    os.mkdir(directory)
    executable = join(run, "bin", "pipeline_" + trial["library"])
    trial["binary_sha256"] = hashlib.sha256(read(executable, True)).hexdigest()
    env = os.environ.copy()
    isolation = trial.get("background", {}).get("isolated", 0)
    env["MPIR_CVAR_CH4_NUM_VCIS"] = str(1 + 2 * (trial["layout"] == "dedicated") + isolation)
    if "background" in trial:
        env["PIPELINE_PLACEMENT_CORES"] = "3"
    if pilot and trial["library"] == "mpi":
        env.update(UCX_LOG_LEVEL="info", UCX_LOG_FILE=join(directory, "ucx.%h.%p.log"))
    if pilot and trial["library"] == "lci":
        env.update(LCI_LOG_LEVEL="info", LCI_LOG_WHITELIST="ibv", LCI_LOG_OUTFILE="stderr")
    device = env["UCX_NET_DEVICES"].split(":")[0]
    command = ["timeout", "-k", "5", "75", "mpiexec", "-n", "2", "-ppn", "1", "-f",
               join(run, "nodes"), "-bind-to", "none", "python",
               join(source, "extension/scripts/place.py"), device,
               ",".join(hosts), str(executable)] + arguments(trial, directory)
    trial["command"] = command
    trial["environment"] = {key: value for key, value in env.items()
                            if key.startswith(("MPIR_CVAR_", "LCI_", "UCX_"))}
    start = clock()
    try:
        with open(join(directory, "rank.log"), "wb") as output:
            subprocess.check_call(command, env=env, stdout=output, stderr=subprocess.STDOUT)
        validate_log(directory, trial, hosts, pilot)
        if not pilot:
            for path in glob.glob(join(directory, "*.csv")):
                with open(path, "rb") as data, gzip.open(path + ".gz", "wb", compresslevel=2) as file:
                    shutil.copyfileobj(data, file)
                os.unlink(path)
        trial["status"] = "pass"
    except (IOError, OSError, ValueError, subprocess.CalledProcessError) as error:
        trial.update(status="fail", error=str(error))
    trial["wall_seconds"] = clock() - start
    return trial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run")
    parser.add_argument("source")
    parser.add_argument("phase")
    args = parser.parse_args()
    config = json.loads(read(join(args.run, "matrix.json")))
    plan = list(matrix(config, args.phase))
    hosts = read(join(args.run, "nodes")).splitlines()
    identity = json.loads(read(join(args.run, "provenance.json")))
    os.mkdir(join(args.run, "trials"))
    write_json(join(args.run, "plan.json"), plan)
    failures = 0
    with open(join(args.run, "manifest.jsonl"), "w") as manifest:
        for trial in plan:
            trial.update(identity)
            row = launch(args.run, args.source, hosts, trial, args.phase in PILOTS)
            failures += row["status"] != "pass"
            manifest.write(json.dumps(row, sort_keys=True) + "\n")
            manifest.flush()
            print(row["id"], row["status"], row.get("error", ""))
            sys.stdout.flush()
            if failures and args.phase in PILOTS:
                break
    completion = dict(mode=args.phase, trials=len(plan), finished=trial["order"], failures=failures,
                      status="fail" if failures else "pass")
    write_json(join(args.run, "completion.json"), completion)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
