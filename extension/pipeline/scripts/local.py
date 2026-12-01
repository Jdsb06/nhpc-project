#!/usr/bin/env python3
"""Run the portable two-process correctness backend over a Unix socket pair."""
import argparse
import os
import socket
import subprocess
import time
from pathlib import Path

from run import arguments, matrix


def launch(executable, output, trial, timeout=20):
    cpus = sorted(os.sched_getaffinity(0))
    ncpus = 2 + int("background" in trial)
    if len(cpus) < ncpus:
        raise RuntimeError("not enough local logical CPUs")
    output.mkdir(parents=True)
    processes = []
    logs = []
    sockets = socket.socketpair()
    background = socket.socketpair() if trial.get("background", {}).get("activity") == "bulk" else ()
    try:
        for rank, endpoint in enumerate(sockets):
            fd = endpoint.fileno()
            pair = [cpus[(rank * ncpus + i) % len(cpus)] for i in range(ncpus)]
            env = dict(os.environ, PIPELINE_LOCAL_RANK=str(rank), PIPELINE_LOCAL_FD=str(fd),
                       NHPC_CPU_LIST=",".join(map(str, pair)))
            fds = [fd]
            if background:
                fds.append(background[rank].fileno())
                env["PIPELINE_LOCAL_BACKGROUND_FD"] = str(fds[-1])
            log = (output / ("rank{}.log".format(rank))).open("wb")
            logs.append(log)
            processes.append(subprocess.Popen([str(executable.resolve())] + arguments(trial, output),
                                              pass_fds=tuple(fds), env=env, stdout=log, stderr=log))
        for endpoint in sockets + background:
            endpoint.close()
        deadline = time.monotonic() + timeout
        for process in processes:
            process.wait(timeout=max(deadline - time.monotonic(), 0))
        if any(process.returncode for process in processes):
            raise RuntimeError("local rank failed: {}".format(output))
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
                process.wait()
        for endpoint in sockets + background:
            endpoint.close()
        for log in logs:
            log.close()


def main():
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("case")
    parser.add_argument("layout", choices=("shared", "dedicated"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    config = Path(__file__).resolve().parent.parent / "configs/matrix.json"
    trials = matrix(json.loads(config.read_text()), "pilot")
    try:
        trial = next(item for item in trials
                     if item["case"] == args.case and item["layout"] == args.layout)
    except StopIteration:
        parser.error("unknown pilot case")
    launch(args.executable, args.output, trial)


if __name__ == "__main__":
    main()
