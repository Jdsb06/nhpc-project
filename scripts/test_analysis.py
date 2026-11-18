#!/usr/bin/env python3
"""Check that failed/unvalidated/incomplete measurements cannot reach plots."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile

analyzer = Path(__file__).with_name('analyze.py')
with tempfile.TemporaryDirectory(prefix='lci-analysis-test-') as d:
    root = Path(d)
    run = root/'results/run-test'; run.mkdir(parents=True)
    base = dict(job_id='test',figure=3,backend='lci2',resources='per-process',
                mode='process',count=1,threads=1,devices=1,op='put',size=8,niters=100000,
                test_mode=0,returncode=0,measured_iterations=100000)
    entries=[]
    for count, ntrials, validated in [(1,6,True),(2,5,True),(4,6,False)]:
        b=dict(base,count=count)
        if validated:
            e=dict(b,phase='validation',trial=0,stdout='results/run-test/v{}.out'.format(count))
            (root/e['stdout']).write_text('Message size (B): 8\n')
            entries.append(e)
        for trial in range(1,ntrials+1):
            e=dict(b,phase='measurement',trial=trial,stdout='results/run-test/c{}_{}.out'.format(count,trial))
            (root/e['stdout']).write_text('Message size (B): 8\nTotal time (s): 1\nMessage Rate (K/s): {}\nBandwidth (MB/s): {}\n'.format(trial,trial*.008))
            entries.append(e)
    # A failed measurement must be excluded even when its output looks valid.
    entries.append(dict(entries[1],trial=99,returncode=1))
    (run/'manifest.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in entries))
    subprocess.run([sys.executable,str(analyzer),str(root)],check=True,capture_output=True,text=True)
    with (root/'results/processed/statistics.csv').open() as f: stats=list(csv.DictReader(f))
    assert len(stats)==1 and stats[0]['count']=='1' and stats[0]['n']=='6'
    assert float(stats[0]['messages_per_second_mean'])==3500.0
    assert abs(float(stats[0]['messages_per_second_std'])-1870.8286933869708)<1e-8
    assert (root/'results/plots/figure3.png').exists()
    assert not (root/'results/plots/figure4.png').exists()
    assert len(json.loads((root/'results/processed/exclusions.json').read_text()))==8
print('Analysis integrity checks passed; fixture files were temporary, not measurements.')
