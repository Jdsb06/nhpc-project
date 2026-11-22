#!/usr/bin/env python
"""Run bounded, independently launched NHPC latency trials (Python 2.7 compatible)."""
from __future__ import print_function

import csv
import datetime
import json
import os
import random
import re
import subprocess
import sys
import time

LIBRARIES = ('mpi', 'lci')
LAYOUTS = ('shared', 'dedicated')


def conditions(config, phase):
    if phase == 'pilot':
        for library in LIBRARIES:
            yield library, 'shared', 'none', 64, 0, 0
            for layout in LAYOUTS:
                yield library, layout, 'active', 64, 8, 1048576
                yield library, layout, 'active', 8, 1, 65536
                yield library, layout, 'active', 256, 8, 65536
                yield library, layout, 'idle', 256, 8, 0
        return
    for library in LIBRARIES:
        for probe in config['probe_bytes']:
            yield library, 'shared', 'none', probe, 0, 0
            for layout in LAYOUTS:
                yield library, layout, 'idle', probe, config['idle_workers'], 0
                for bulk in config['bulk_bytes']:
                    for workers in config['workers']:
                        yield library, layout, 'active', probe, workers, bulk


def check_samples(path, count):
    with open(path) as source:
        reader = csv.reader(source)
        if next(reader) != ['sample', 'rtt_ns']:
            raise ValueError('bad sample header')
        total = 0
        for i, row in enumerate(reader):
            if len(row) != 2 or int(row[0]) != i or int(row[1]) <= 0:
                raise ValueError('invalid sample {}'.format(i))
            total += 1
        if total != count:
            raise ValueError('expected {} samples, got {}'.format(count, total))


def records(path, prefix):
    with open(path) as source:
        return [dict(item.split('=', 1) for item in line.split()[1:])
                for line in source if line.startswith(prefix + ' ')]


def validate_log(path, library, layout, mode, workers, bulk, expected_hosts):
    placements = records(path, 'PLACEMENT')
    if len(placements) != 2:
        raise ValueError('expected two placement records')
    cpus = {}
    for placement in placements:
        rank = int(placement['rank'])
        if placement['host'] != expected_hosts[rank].split('.')[0]:
            raise ValueError('placement host differs from PBS allocation')
        if int(placement['nic_numa']) >= 0 and placement['nic_numa'] != placement['numa']:
            raise ValueError('worker allocation is not NIC-local')
        cpus[rank] = [int(value) for value in placement['cpus'].split(',')]
        if len(cpus[rank]) != 9 or len(set(cpus[rank])) != 9:
            raise ValueError('expected nine distinct selected CPUs')
    probe_cpus = {(int(row['rank']), int(row['cpu'])) for row in records(path, 'PROBE')}
    if probe_cpus != {(rank, cpus[rank][0]) for rank in (0, 1)}:
        raise ValueError('unexpected probe affinity')
    actual_workers = {(int(row['rank']), int(row['lane']), int(row['cpu']))
                      for row in records(path, 'WORKER')}
    if actual_workers != {(rank, lane, cpus[rank][lane])
                          for rank in (0, 1) for lane in range(1, workers + 1)}:
        raise ValueError('unexpected worker affinity')
    key = 'vci' if library == 'mpi' else 'device'
    resources = records(path, 'RESOURCE')
    if len(resources) != 2 * (workers + 1):
        raise ValueError('incomplete resource evidence')
    for rank in (0, 1):
        by_lane = {int(row['lane']): int(row[key]) for row in resources if int(row['rank']) == rank}
        expected = workers + 1 if layout == 'dedicated' else 1
        if set(by_lane) != set(range(workers + 1)) or len(set(by_lane.values())) != expected:
            raise ValueError('incorrect resource sharing')
        if library == 'mpi' and any(value != (lane if layout == 'dedicated' else 0)
                                    for lane, value in by_lane.items()):
            raise ValueError('unexpected VCI')
    overlap = records(path, 'OVERLAP')
    if sorted(int(row['lane']) for row in overlap) != list(range(1, workers + 1)):
        raise ValueError('incomplete overlap evidence')
    completed = 0
    for row in overlap:
        before, middle, after, drained = [int(row[key]) for key in ('before', 'middle', 'after', 'drained')]
        if mode == 'active' and not 2 <= before < middle < after <= drained:
            raise ValueError('bulk stream did not make progress across the window')
        if mode != 'active' and any((before, middle, after, drained)):
            raise ValueError('unexpected bulk completion')
        completed += after - before
    windows = records(path, 'WINDOW')
    if len(windows) != 1:
        raise ValueError('expected one measured window')
    window = {key: int(value) for key, value in windows[0].items()}
    if (window['elapsed_ns'] <= 0 or window['bulk_delivered'] != completed
            or window['bulk_bytes'] != completed * bulk):
        raise ValueError('inconsistent time or payload counts')
    return placements, resources, overlap, window


def timestamp():
    return datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')


def run_trial(run, source_dir, hosts, phase, config, repetition, order, condition):
    library, layout, mode, probe, workers, bulk = condition
    count = config['pilot_samples' if phase == 'pilot' else 'samples']
    warmup = config['pilot_warmup' if phase == 'pilot' else 'warmup']
    trial = '{}-{}-{}-p{}-w{}-b{}-r{}'.format(library, layout, mode, probe, workers, bulk, repetition)
    sample_path = os.path.join(run, 'samples', trial + '.csv')
    log_path = os.path.join(run, 'trials', trial + '.log')
    env = dict(os.environ)
    env['MPIR_CVAR_CH4_NUM_VCIS'] = str(workers + 1 if layout == 'dedicated' and library == 'mpi' else 1)
    if phase == 'pilot' and library == 'mpi':
        env.update(UCX_LOG_LEVEL='info', UCX_LOG_FILE=os.path.join(run, 'trials', trial + '.ucx.%h.%p.log'))
    device = env['UCX_NET_DEVICES'].split(':')[0]
    command = ['timeout', '-k', '10', '150', 'mpiexec', '-n', '2', '-ppn', '1',
               '-f', os.path.join(run, 'nodes'), '-bind-to', 'none', 'python',
               os.path.join(source_dir, 'scripts', 'place.py'), device, ','.join(hosts),
               os.path.join(run, 'bin', library + '_latency'), str(probe), str(warmup), str(count),
               layout, mode, str(workers), str(bulk)]
    row = dict(experiment_id=trial, timestamp=timestamp(), job_id=env['PBS_JOBID'], library=library,
               layout=layout, mode=mode, probe_bytes=probe, workers=workers, bulk_bytes=bulk,
               sample_count=count, warmup=warmup, trial=repetition, order=order, nodes=hosts,
               resource_count=workers + 1 if layout == 'dedicated' else 1, command=command,
               sample_path=os.path.relpath(sample_path, run), log_path=os.path.relpath(log_path, run),
               runtime={key: value for key, value in env.items()
                        if key.startswith(('UCX_', 'LCI_', 'LCT_', 'MPIR_', 'OMP_', 'HYDRA_'))})
    started = time.time()
    with open(sample_path, 'w') as samples, open(log_path, 'w') as log:
        row['exit_status'] = subprocess.call(command, env=env, stdout=samples, stderr=log)
    row['wall_seconds'] = time.time() - started
    try:
        if row['exit_status']:
            raise ValueError('benchmark exit {}'.format(row['exit_status']))
        check_samples(sample_path, count)
        placements, resources, overlap, window = validate_log(log_path, library, layout, mode, workers, bulk, hosts)
        row.update(placement=placements, resources=resources, overlap=overlap, **window)
        row['background_gbps'] = 8.0 * row['bulk_bytes'] / row['elapsed_ns']
        # Keep the configured message size separate from measured delivered bytes.
        row['bulk_payload_bytes'] = row['bulk_bytes']
        row['bulk_bytes'] = bulk
        row['status'] = 'pass'
    except (ValueError, KeyError, StopIteration, IndexError) as error:
        row['status'] = 'fail'
        row['error'] = str(error)
    return row


def main(run, source_dir, phase):
    with open(os.path.join(source_dir, 'configs', 'matrix.json')) as stream:
        config = json.load(stream)
    with open(os.path.join(run, 'nodes')) as stream:
        hosts = [line.strip() for line in stream]
    for name in ('samples', 'trials'):
        os.mkdir(os.path.join(run, name))
    matrix = list(conditions(config, phase))
    rng = random.Random(config['seed'])
    repetitions = 1 if phase == 'pilot' else config['repetitions']
    order = 0
    failures = 0
    with open(os.path.join(run, 'manifest.jsonl'), 'w') as manifest:
        for repetition in range(1, repetitions + 1):
            if phase == 'campaign':
                rng.shuffle(matrix)
            for condition in matrix:
                order += 1
                row = run_trial(run, source_dir, hosts, phase, config, repetition, order, condition)
                manifest.write(json.dumps(row, sort_keys=True) + '\n')
                manifest.flush()
                print('{} {} {}'.format(order, row['experiment_id'], row['status']))
                sys.stdout.flush()
                if row['status'] != 'pass':
                    failures += 1
                    print(row['error'] + ' in ' + row['log_path'], file=sys.stderr)
    with open(os.path.join(run, 'completion.json'), 'w') as stream:
        json.dump(dict(phase=phase, trials=order, configurations=len(matrix),
                       repetitions=repetitions, failures=failures,
                       status='fail' if failures else 'pass'), stream, indent=2)
        stream.write('\n')
    if failures:
        raise SystemExit('{} trials failed'.format(failures))


if __name__ == '__main__':
    main(*sys.argv[1:])
