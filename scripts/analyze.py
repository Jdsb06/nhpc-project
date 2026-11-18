#!/usr/bin/env python3
"""Parse executed LCW trials; plot only configurations with six valid trials."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import re
import statistics

os.environ.setdefault('MPLCONFIGDIR', '/tmp/lci-matplotlib')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

parser = argparse.ArgumentParser()
parser.add_argument('root', nargs='?', default='.')
args = parser.parse_args()
root = Path(args.root).resolve()
raw, failures, groups, validated = [], [], {}, set()
keyfields = ('job_id', 'figure', 'backend', 'resources', 'mode', 'count', 'threads', 'devices', 'op', 'size', 'niters')
entries = []
for path in sorted((root/'results').glob('run-*/manifest.jsonl')):
    for number, line in enumerate(path.read_text().splitlines(), 1):
        try:
            e = json.loads(line)
        except json.JSONDecodeError as exc:
            failures.append({'manifest': str(path), 'line': number, 'reason': str(exc)})
            continue
        entries.append(e)
        if e['phase'] != 'measurement' and e['returncode'] != 0:
            failures.append(dict(stdout=e['stdout'], phase=e['phase'],
                                 returncode=e['returncode'], reason='failed '+e['phase']))
        key = tuple(e[k] for k in keyfields)
        if e['phase'] == 'validation' and e['returncode'] == 0:
            out = root/e['stdout']
            if out.exists() and 'Message size (B): {}'.format(e['size']) in out.read_text():
                validated.add(key)
for e in entries:
    if e['phase'] != 'measurement': continue
    key = tuple(e[k] for k in keyfields)
    reason = None
    if e['returncode'] != 0: reason = 'nonzero returncode'
    elif key not in validated: reason = 'no successful correctness validation'
    elif e['measured_iterations'] != e['niters']: reason = 'incorrect iteration count'
    path = root/e['stdout']
    if not path.exists(): reason = 'missing stdout'
    if reason:
        failures.append(dict(stdout=e['stdout'], reason=reason)); continue
    output = path.read_text()
    vals = {}
    for label, field in [('Message size (B)', 'message_bytes'), ('Total time (s)', 'seconds'),
                         ('Message Rate (K/s)', 'message_rate_kps'), ('Bandwidth (MB/s)', 'bandwidth_MBps')]:
        matches = re.findall(re.escape(label) + r':\s*([0-9.eE+-]+)', output)
        if len(matches) != 1:
            reason = 'expected one result for ' + label; break
        vals[field] = float(matches[0])
    if reason or vals['message_bytes'] != e['size'] or not all(math.isfinite(v) and v > 0 for v in vals.values()):
        failures.append(dict(stdout=e['stdout'], reason=reason or 'invalid result')); continue
    row = {k:e[k] for k in keyfields}
    row.update(trial=e['trial'], seconds=vals['seconds'], messages_per_second=vals['message_rate_kps']*1000,
               bandwidth_MB_per_second=vals['bandwidth_MBps'], stdout=e['stdout'])
    raw.append(row)
    groups.setdefault(key, []).append(row)
processed = []
for key, rows in sorted(groups.items()):
    if len(rows) != 6 or len({r['trial'] for r in rows}) != 6:
        failures.append(dict(configuration=dict(zip(keyfields,key)), reason='requires six distinct successful trials', n=len(rows)))
        continue
    row = dict(zip(keyfields, key)); row['n'] = len(rows)
    for metric in ['messages_per_second', 'bandwidth_MB_per_second']:
        values = [r[metric] for r in rows]
        row[metric+'_mean'] = statistics.mean(values)
        row[metric+'_std'] = statistics.stdev(values)
    processed.append(row)
for directory in ['raw','processed','plots']: (root/'results'/directory).mkdir(parents=True, exist_ok=True)
def writecsv(path, rows, fields):
    with path.open('w', newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
writecsv(root/'results/raw/trials.csv',raw,list(keyfields)+['trial','seconds','messages_per_second','bandwidth_MB_per_second','stdout'])
writecsv(root/'results/processed/statistics.csv',processed,list(keyfields)+['n','messages_per_second_mean','messages_per_second_std','bandwidth_MB_per_second_mean','bandwidth_MB_per_second_std'])
(root/'results/processed/exclusions.json').write_text(json.dumps(failures,indent=2)+'\n')
plt.rcParams.update({'font.size':10, 'axes.spines.top':False, 'axes.spines.right':False, 'figure.dpi':150})
labels={('lci2','per-process'):'LCI', ('mpi','per-process'):'MPICH UCX',
        ('lci2','shared'):'LCI shared', ('lci2','dedicated'):'LCI dedicated',
        ('mpi','shared'):'MPICH shared', ('mpi','dedicated-vci'):'MPICH dedicated VCIs'}
colors={('lci2','per-process'):'#0072B2', ('mpi','per-process'):'#D55E00',
        ('lci2','shared'):'#56B4E9',('lci2','dedicated'):'#0072B2',
        ('mpi','shared'):'#E69F00',('mpi','dedicated-vci'):'#D55E00'}
for figure in [3,4,5]:
    data=[r for r in processed if r['figure']==figure]
    if not data: continue
    fig,ax=plt.subplots(figsize=(7.5,4.8),constrained_layout=True)
    series=sorted({(r['backend'],r['resources']) for r in data})
    metric='bandwidth_MB_per_second' if figure==5 else 'messages_per_second'
    xfield='size' if figure==5 else 'count'
    for k in series:
        points=sorted([r for r in data if (r['backend'],r['resources'])==k],key=lambda r:r[xfield])
        # Jobs are kept separate in statistics; refuse to connect duplicates.
        if len({r[xfield] for r in points}) != len(points):
            raise ValueError('Multiple jobs found: analyze one campaign directory at a time')
        ax.errorbar([r[xfield] for r in points], [r[metric+'_mean'] for r in points],
                    yerr=[r[metric+'_std'] for r in points], label=labels[k],
                    color=colors[k], marker='D' if k[0]=='lci2' else 'o',
                    linestyle='--' if k[1]=='shared' else '-',
                    markersize=4, capsize=3, linewidth=1.5)
    ax.set_xscale('log',base=2)
    ax.set_yscale('log')
    ax.grid(alpha=.2,which='both')
    ax.set_ylabel('Unidirectional bandwidth (MB/s)' if figure==5 else 'Unidirectional message rate (messages/s)')
    if figure==5:
        sizes=sorted({r['size'] for r in data})
        ax.set_xticks(sizes,[('{} B'.format(s) if s<1024 else '{} KiB'.format(s//1024) if s<1048576 else '1 MiB') for s in sizes],fontsize=8)
        ax.set_xlabel('Message size')
        ax.set_title('Figure 5 adaptation: 10 threads per node, one socket')
    else:
        ticks=sorted({r['count'] for r in data}); ax.set_xticks(ticks,[str(t) for t in ticks])
        ax.set_xlabel('Processes per node' if figure==3 else 'Threads per node')
        ax.set_title('Figure {} adaptation: 8-byte {} ping-pong'.format(figure,'process' if figure==3 else 'thread'))
    ax.legend(frameon=False,fontsize=9)
    fig.supxlabel('NHPC | 2 nodes, 20 physical cores/node | 40 Gb/s QDR\n6 independent launches/point | mean +/- sample SD',fontsize=8.5)
    for suffix in ['png','pdf']: fig.savefig(root/'results/plots'/('figure{}.{}'.format(figure,suffix)))
    plt.close(fig)
print(json.dumps(dict(successful_measurements=len(raw),complete_points=len(processed),exclusions=len(failures)),indent=2))
