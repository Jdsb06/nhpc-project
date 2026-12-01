#!/usr/bin/env python
"""Select one logical CPU per physical core on the InfiniBand-local socket."""
from __future__ import print_function

import ctypes
import os
import subprocess
import sys

device, expected_hosts, executable = sys.argv[1:4]
rank = int(os.environ['PMI_RANK'])
host = os.uname()[1].split('.')[0]
if host != expected_hosts.split(',')[rank].split('.')[0]:
    raise SystemExit('Hydra rank/node placement mismatch')
with open('/sys/class/infiniband/{}/device/numa_node'.format(device)) as stream:
    nic_numa = int(stream.read().strip())
libc = ctypes.CDLL(None, use_errno=True)
mask = (ctypes.c_ubyte * 128)()
if libc.sched_getaffinity(0, ctypes.sizeof(mask), ctypes.byref(mask)):
    raise OSError(ctypes.get_errno(), 'sched_getaffinity')
sockets = {}
for line in subprocess.check_output(['lscpu', '-p=CPU,CORE,SOCKET,NODE']).decode().splitlines():
    if line.startswith('#'):
        continue
    cpu, core, socket, numa = (int(field) for field in line.split(','))
    if mask[cpu // 8] & (1 << (cpu % 8)) and (nic_numa < 0 or numa == nic_numa):
        sockets.setdefault((socket, numa), {}).setdefault(core, cpu)
required = int(os.environ.get('PIPELINE_PLACEMENT_CORES', '9'))
eligible = [key for key in sorted(sockets) if len(sockets[key]) >= required]
if not eligible:
    raise SystemExit('need {} allowed physical cores on one NIC-local socket'.format(required))
socket, numa = eligible[0]
cores = sockets[(socket, numa)]
cpus = [cores[core] for core in sorted(cores)[:required]]
os.environ['NHPC_CPU_LIST'] = ','.join(map(str, cpus))
print('PLACEMENT rank={} host={} nic={} nic_numa={} socket={} numa={} cpus={}'.format(
    rank, host, device, nic_numa, socket, numa, os.environ['NHPC_CPU_LIST']), file=sys.stderr)
sys.stderr.flush()
os.execv(executable, [executable] + sys.argv[4:])
