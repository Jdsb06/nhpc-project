# Progress log

## Existing reproduction and experiment plan

Checked the Git history and reran the reproduction audit. All 468 measurements still pass the checks. Connected to the compute cluster and found the existing MPI, UCX, LCI, and LCW installations. Read the timing and placement code and wrote down the controls for the mixed-traffic experiment. The next step is to build the two latency implementations against those installs.

## MPI ping-pong

Built the MPI test on the compute cluster and ran it on compute01 and compute02. The first launch failed at UCX wireup with the narrow transport list. Switching to the reproduction's transport list restored connection setup, and sending the UCX info log to its own file kept the samples CSV clean. Job 31406 returned 1,000 valid 64-byte RTT samples. Both UCX logs showed inter-node rc_verbs, and the probe used CPU 0 on both NIC-local sockets.

## LCI ping-pong

Built the LCI test with the archived install and ran job 31407 on the same pair of nodes. The two ranks completed the size, sequence, and payload checks, and rank zero wrote 1,000 RTT samples. The LCI path uses a preallocated completion queue and reuses the probe buffers. The next step is to add worker traffic and check which device or VCI each worker actually uses.

## Mixed-traffic pilot

Added pinned background workers, idle controls, and rank-zero completion counters for both halves of the probe window. The initial MPIX Stream test stalled before returning from MPI initialization. MPICH's UCX startup flush uses implicit progress, so I switched to communicator-mapped VCIs and checked each live receive request pool on both ranks. The next pilot caught a 64 KiB LCI sequence mismatch with a shared device. Adding a bounded window with distinct tags and a delivery acknowledgement let both backends handle that size safely. Job 31410 passed all 18 pilot cases, including eight active workers and eight idle workers for each resource layout.

## Full campaign and analysis tools

Submitted job 31411 after the expanded pilot passed. The campaign shuffles conditions inside each of six repetition blocks. Wrote the scripts that collect the raw data, recheck the logs and sample records, compute the trial statistics, and plot the results. The local audit rechecked all 36,000 pilot samples, including affinity and resource evidence.

## First campaign block

The first full repetition completed with all 114 cases passing. Both campaign executable hashes matched the passing pilot. Early 1 MiB shared LCI RTTs clustered near multiples of the time for one bulk transfer, so I added a reproducible calculation to check this across all six blocks. These initial measurements helped choose the diagnostics for the final analysis.

## Campaign results

Job 31411 finished all 684 launches successfully. Collected the raw data and audited all 6.84 million RTTs against the resource, overlap, and affinity logs. Generated the PNG and PDF plots from those samples. A short follow-up verified that LCI selected the same InfiniBand port as MPI. The dedicated layouts reduced the tails at nearly the same bulk rate, and the library ordering varied with load and resource layout.

## Final report

Wrote the report and the short project summary. Checked the report table against the campaign data and rendered every PDF page. Reran the analysis and obtained the same tables and plots. The original reproduction audit and archive checksum still pass.

## Manuscript revision

Revised the abstract and organized the report as a formal academic manuscript. Added numbered citations, figure and table captions, and a reproducibility appendix. Checked the results table against the campaign summary and inspected all eight rendered PDF pages.
