# Progress log

## Existing reproduction and experiment plan

Checked the Git history and reran the reproduction audit. All 468 measurements still pass the checks. Connected to NHPC and found the existing MPI, UCX, LCI, and LCW installations. Read the timing and placement code and wrote down the controls for the mixed-traffic experiment. The next step is to build the two latency implementations against those installs.

## MPI ping-pong

Built the MPI test on NHPC and ran it on compute01 and compute02. The first launch failed at UCX wireup with the narrow transport list. Switching to the reproduction's transport list restored connection setup, and sending the UCX info log to its own file kept the samples CSV clean. Job 31406 returned 1,000 valid 64-byte RTT samples. Both UCX logs showed inter-node rc_verbs, and the probe used CPU 0 on both NIC-local sockets.

## LCI ping-pong

Built the LCI test with the archived install and ran job 31407 on the same pair of nodes. The two ranks completed the size, sequence, and payload checks, and rank zero wrote 1,000 RTT samples. The LCI path uses a preallocated completion queue and reuses the probe buffers. The next step is to add worker traffic and check which device or VCI each worker actually uses.
