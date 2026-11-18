#!/usr/bin/env python
"""PBS-only two-node official LCW benchmark runner, Python 2.7 or 3."""
from __future__ import print_function
import json
import os
import subprocess
import sys
import time

root = os.environ['ROOT']
if not os.environ.get('PBS_JOBID'):
    raise RuntimeError('Submit jobs/benchmarks.pbs through PBS')
os.chdir(root)
nodefile = os.path.abspath(sys.argv[1])
job = os.environ['PBS_JOBID']
relative_outdir = os.path.join('results', 'run-' + job)
outdir = os.path.join('/tmp/IMT2024022', 'lci-results-' + job, 'run-' + job)
if not os.path.isdir(outdir): os.makedirs(outdir)
manifest = open(os.path.join(outdir, 'manifest.jsonl'), 'a')
def publish():
    manifest.flush()
    tar = subprocess.Popen(['tar','-cf','-','-C',os.path.dirname(outdir),os.path.basename(outdir)], stdout=subprocess.PIPE)
    rc = subprocess.call(['ssh','master.local', "tar -xf - -C '"+root+"/results'"], stdin=tar.stdout)
    tar.stdout.close()
    if tar.wait() != 0 or rc != 0: raise RuntimeError('Result publication failed')
counts = [1, 2, 4, 8, 10, 16, 20]
sizes = [16, 64, 256, 1024, 4096, 16384, 65536, 262144, 1048576]
configs = []
for n in counts:
    for backend in ['lci2', 'mpi']:
        configs.append(dict(figure=3, mode='process', backend=backend,
                            resources='per-process', count=n, threads=1, devices=1,
                            op='put', size=8, niters=100000))
for n in counts:
    for backend, resources in [('lci2','shared'), ('lci2','dedicated'), ('mpi','shared'), ('mpi','dedicated-vci')]:
        configs.append(dict(figure=4, mode='thread', backend=backend,
                            resources=resources, count=n, threads=n,
                            devices=1 if resources=='shared' else n,
                            op='put', size=8, niters=100000))
# Ten cores on one socket: the hardware-equivalent of the paper's 64-core socket.
for size in sizes:
    for backend, resources in [('lci2','shared'), ('lci2','dedicated'), ('mpi','shared'), ('mpi','dedicated-vci')]:
        configs.append(dict(figure=5, mode='thread', backend=backend,
                            resources=resources, count=10, threads=10,
                            devices=1 if resources=='shared' else 10,
                            op='send', size=size, niters=1000))
smoke = os.environ.get('NHPC_SUITE') == 'smoke'
if smoke:
    configs = [c for c in configs if (c['figure']==3 and c['count']==1) or
               (c['figure']==4 and c['count']==4) or
               (c['figure']==5 and c['size']==1048576)]

def run(c, phase, trial, niters, test):
    ppn = c['count'] if c['mode']=='process' else 1
    env = os.environ.copy()
    env['LCW_BACKEND_AUTO'] = c['backend']
    env['MPIR_CVAR_CH4_NUM_VCIS'] = str(c['devices'] if c['backend']=='mpi' else 1)
    env['NHPC_PPN'] = str(ppn)
    with open(nodefile) as hosts:
        env['NHPC_HOSTS'] = ','.join(line.strip() for line in hosts if line.strip())
    tag = 'f{figure}_{backend}_{resources}_{count}_{size}'.format(**c)
    stem = os.path.join(outdir, tag + '_' + phase + '_' + str(trial))
    relative_stem = os.path.join(relative_outdir, os.path.basename(stem))
    cmd = ['timeout', '--signal=TERM', '--kill-after=15', '240',
           root+'/install/mpi/bin/mpiexec', '-n', str(2*ppn), '-ppn', str(ppn),
           '-f', nodefile, '-bind-to', 'none', '/usr/bin/python',
           root+'/scripts/rank_wrapper.py', c['mode'], str(c['threads']),
           '--op', c['op'], '--nthreads', str(c['threads']), '--ndevices', str(c['devices']),
           '--nprgthreads', '0', '--min-size', str(c['size']), '--max-size', str(c['size']),
           '--niters', str(niters), '--test-mode', str(test), '--pin-thread', '0',
           '--send-window', '1', '--recv-window', '1', '--compute-us', '0']
    entry = dict(c)
    entry.update(phase=phase, trial=trial, measured_iterations=niters,
                 test_mode=test, command=cmd, job_id=job, stdout=relative_stem+'.out', stderr=relative_stem+'.err',
                 environment={k:env[k] for k in env if k.startswith(('LCI_', 'LCW_', 'MPIR_', 'UCX_', 'LCT_', 'NHPC_'))})
    print('START', tag, phase, trial); sys.stdout.flush()
    start = time.time()
    with open(stem+'.out', 'w') as out, open(stem+'.err', 'w') as err:
        entry['returncode'] = subprocess.call(cmd, env=env, stdout=out, stderr=err)
    entry['launcher_wall_seconds'] = time.time()-start
    manifest.write(json.dumps(entry, sort_keys=True)+'\n'); manifest.flush()
    if entry['returncode'] != 0:
        print('FAILED', stem, entry['returncode']); sys.stdout.flush()
        return False
    return True

failures = 0
for c in configs:
    if not run(c, 'validation', 0, 32, 1):
        failures += 1
        publish()
        continue
    if smoke:
        publish()
        continue
    if not run(c, 'warmup', 0, 1000 if c['figure']!=5 else 100, 0):
        failures += 1
        publish()
        continue
    for trial in range(1,7):
        if not run(c, 'measurement', trial, c['niters'], 0): failures += 1
    publish()
with open(os.path.join(outdir, 'completion.json'), 'w') as f:
    json.dump(dict(configurations=len(configs), failures=failures, job_id=job), f)
publish()
manifest.close()
if failures: sys.exit(1)
