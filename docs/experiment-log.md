# Experiment log

| PBS job | Purpose | Outcome |
| --- | --- | --- |
| 30875.master.local | Original SC 2025 reproduction | 78 configurations and 468 measured trials passed. Preserved separately. |
| 31404.master.local | First MPI ping-pong | Transport selection excluded UCX's wireup path and initialization failed. |
| 31405.master.local | MPI ping-pong with UCX rc alias | Communication completed, but UCX info lines were mixed into stdout and invalidated the CSV check. |
| 31406.master.local | MPI ping-pong with separate UCX logs | 1,000 validated 64 B samples. Both peer lanes used inter-node rc_verbs. |
| 31407.master.local | LCI ping-pong | 1,000 validated 64 B samples with the libibverbs build. |
| 31408.master.local | First mixed-traffic pilot | Shared MPI cases passed, but reserved-VCI MPI startup reached the launch timeout. |
| 31409.master.local | Pilot using verified communicator-mapped VCIs | 13 of 14 cases passed. A 64 KiB shared LCI transfer failed the sequence check. |
| 31410.master.local | Expanded pilot with tagged 64 KiB windows | 18 of 18 cases passed. All active workers completed transfers in both halves of the measured interval, and all processes cleaned up. |
| 31411.master.local | Shuffled baseline, idle, and mixed-traffic campaign | 684 launches passed from 114 conditions, six launches per condition, and 6,840,000 audited RTTs. |
| 31412.master.local | LCI physical port verification | Both ranks selected mlx5_0:1 with the campaign binary hash. 1,000 64 B RTTs passed. |

Original measurement and pilot data remain in their own PBS job directories. Pilot RTTs are excluded from the final campaign.

[Audited campaign](../extension/results/processed/campaign/audit.json) · [Transport evidence](../extension/logs/transport-validation.txt)
