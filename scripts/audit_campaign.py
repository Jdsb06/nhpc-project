#!/usr/bin/env python3
"""Audit the completed NHPC campaign against the requested experiment matrix."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re

parser = argparse.ArgumentParser()
parser.add_argument('job', nargs='?', default='30875.master.local')
parser.add_argument('--root', default='.')
args = parser.parse_args()
root = Path(args.root).resolve()
run = root/'results'/('run-'+args.job)
completion = json.loads((run/'completion.json').read_text())
assert completion == dict(configurations=78, failures=0, job_id=args.job), completion
entries = [json.loads(line) for line in (run/'manifest.jsonl').read_text().splitlines()]
phases = Counter(e['phase'] for e in entries)
assert phases == dict(validation=78, warmup=78, measurement=468), phases
assert all(e['returncode']==0 for e in entries)
counts = [1,2,4,8,10,16,20]
sizes = [16,64,256,1024,4096,16384,65536,262144,1048576]
expected = {(3,b,'per-process',n,8) for b in ['lci2','mpi'] for n in counts}
series = [('lci2','shared'),('lci2','dedicated'),('mpi','shared'),('mpi','dedicated-vci')]
expected |= {(4,b,r,n,8) for b,r in series for n in counts}
expected |= {(5,b,r,10,s) for b,r in series for s in sizes}
key = lambda e: (int(e['figure']),e['backend'],e['resources'],int(e['count']),int(e['size']))
groups = defaultdict(list)
warning_launches = 0
for e in entries:
    assert e['job_id']==args.job
    groups[key(e)].append(e)
    out = (root/e['stdout']).read_text()
    err = (root/e['stderr']).read_text()
    assert 'Message size (B): {}'.format(e['size']) in out
    assert 'ArgsParser: test-mode = {}'.format(e['test_mode']) in out
    assert 'ArgsParser: niters = {}'.format(e['measured_iterations']) in out
    assert e['niters']==(1000 if e['figure']==5 else 100000)
    assert e['op']==('send' if e['figure']==5 else 'put')
    assert e['test_mode']==(1 if e['phase']=='validation' else 0)
    expected_iters = 32 if e['phase']=='validation' else e['niters'] if e['phase']=='measurement' else 100 if e['figure']==5 else 1000
    assert e['measured_iterations']==expected_iters
    placements = re.findall(r'PLACEMENT rank=(\d+) host=([^ ]+) cpus=([0-9,]+)',err)
    ppn = e['count'] if e['mode']=='process' else 1
    assert len(placements)==2*ppn, (e['stderr'],placements)
    assert {int(rank) for rank,_,_ in placements}==set(range(2*ppn))
    for rank,host,cpus in placements:
        rank = int(rank)
        assert host.split('.')[0]==('compute01' if rank<ppn else 'compute05')
        cpus = list(map(int,cpus.split(',')))
        assert cpus==([rank%ppn] if e['mode']=='process' else list(range(e['threads'])))
    vcis = e['devices'] if e['backend']=='mpi' else 1
    assert int(e['environment']['MPIR_CVAR_CH4_NUM_VCIS'])==vcis
    assert e['environment']['UCX_TLS']=='rc,sm,self'
    assert e['environment']['UCX_NET_DEVICES']=='mlx5_0:1'
    warning_launches += ('UCX  WARN' in out or 'UCX  WARN' in err)
assert set(groups)==expected, (set(groups)-expected,expected-set(groups))
for k, rows in groups.items():
    assert len(rows)==8, k
    assert sorted(e['trial'] for e in rows if e['phase']=='measurement')==list(range(1,7)), k
with (root/'results/raw/trials.csv').open() as f: raw=list(csv.DictReader(f))
with (root/'results/processed/statistics.csv').open() as f: stats=list(csv.DictReader(f))
assert len(raw)==468 and {e['job_id'] for e in raw}=={args.job}
assert len(stats)==78 and {key(e) for e in stats}==expected and all(int(e['n'])==6 for e in stats)
for e in raw:
    numerator = int(e['niters'])*(int(e['count']) if e['mode']=='process' else int(e['threads']))
    rate = float(e['messages_per_second'])
    assert abs(rate*float(e['seconds'])/numerator-1)<1e-4
    assert abs(float(e['bandwidth_MB_per_second'])/(rate*int(e['size'])/1e6)-1)<1e-4
probes={}
for n in [1,4,20]:
    text=(root/'logs'/('mpi-probe-vci{}-{}.txt'.format(n,args.job))).read_text()
    assert text.count('CORRECTNESS_PASS')==2
    assert text.count('thread_provided=3 required=3')==2
    assert text.count('actual_CH4_NUM_VCIS={} requested={}'.format(n,n))==2
    assert 'inter-node' in text and 'rc_verbs/mlx5_0:1' in text
    probes[str(n)]='passed'
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
report=dict(job_id=args.job,completion=completion,launches=len(entries),phases=phases,
            configurations_by_figure=Counter(str(k[0]) for k in groups),
            successful_measurements=len(raw),complete_points=len(stats),repetitions_per_point=6,
            placement='compute01/compute05; distinct physical CPUs 0..19; socket 0 for bandwidth',
            mpi_thread_multiple_and_vci_probes=probes,launches_with_preserved_ucx_warnings=warning_launches,
            manifest_sha256=sha(run/'manifest.jsonl'),statistics_sha256=sha(root/'results/processed/statistics.csv'),
            status='PASS')
path=root/'results/processed/campaign-audit.json'
path.write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
