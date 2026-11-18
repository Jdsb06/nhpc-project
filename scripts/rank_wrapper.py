#!/usr/bin/env python
"""Select distinct physical cores and pin within the scheduler allocation."""
from __future__ import print_function
import os
import subprocess
import sys
import ctypes

root = os.environ['ROOT']
mode, count = sys.argv[1], int(sys.argv[2])
rank = int(os.environ.get('PMI_RANK', '0'))
ppn = int(os.environ.get('NHPC_PPN', '1'))
local_rank = rank % ppn
hosts = os.environ.get('NHPC_HOSTS', '').split(',')
if hosts != ['']:
    expected_host = hosts[rank // ppn].split('.')[0]
    if os.uname()[1].split('.')[0] != expected_host:
        raise RuntimeError('Rank mapping would not pair workers across nodes')
topology = subprocess.check_output(['lscpu', '-p=CPU,CORE,SOCKET']).decode()
physical_pairs, seen = [], set()
libc = ctypes.CDLL(None, use_errno=True)
mask = (ctypes.c_ulong * 16)()
if libc.sched_getaffinity(0, ctypes.sizeof(mask), ctypes.byref(mask)) != 0:
    raise RuntimeError('sched_getaffinity failed')
for line in topology.splitlines():
    if line.startswith('#'): continue
    cpu, core, socket = [int(v) for v in line.split(',')]
    if not (mask[cpu // 64] & (1 << (cpu % 64))): continue
    if (socket, core) in seen: continue
    seen.add((socket, core))
    physical_pairs.append((socket, core, cpu))
physical = [entry[2] for entry in sorted(physical_pairs)]
if mode == 'process':
    selected = physical[local_rank:local_rank+1]
else:
    selected = physical[:count]
if len(selected) != (1 if mode == 'process' else count):
    raise RuntimeError('Insufficient allocated physical cores')
new_mask = (ctypes.c_ulong * 16)()
# Keep global MPI/LCI initialization on the first selected core. Worker threads
# expand their own affinity to their assigned core before allocating resources.
for cpu in selected[:1]: new_mask[cpu // 64] |= 1 << (cpu % 64)
if libc.sched_setaffinity(0, ctypes.sizeof(new_mask), ctypes.byref(new_mask)) != 0:
    raise RuntimeError('sched_setaffinity failed')
os.environ['NHPC_CPU_LIST'] = ','.join(str(c) for c in selected)
print('PLACEMENT rank={} host={} cpus={}'.format(rank, os.uname()[1], os.environ['NHPC_CPU_LIST']), file=sys.stderr)
sys.stderr.flush()
exe = root + '/install/lcw/bin/lcw_pingpong_mt'
os.execv(exe, [exe] + sys.argv[3:])
