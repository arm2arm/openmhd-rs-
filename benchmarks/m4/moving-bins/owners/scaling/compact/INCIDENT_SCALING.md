# Two-node vertex support comparison at 16³

Four MPI ranks with four Rayon workers each produced the shortest
median advance. Keeping only incident vertex supports on mixed ticks
lowered that median by 2.42%, from 15.169 to 14.801 seconds. The
largest per-process memory high-water mark fell by 2.57%. The same
change saved 52.15% of polygon derivative evaluations on the busiest
rank. Received bytes stayed constant for each pair.

At 16 ranks the derivative reduction reached 68.80%, but the
advance still took 23.500 seconds. The amount received across ranks
rose from 2.09 GB at four ranks to 4.55 GB at sixteen. Two and
eight ranks saw small increases in median advance time. Use four
ranks of four as the baseline for this fixture. Keep solver defaults
unchanged and measure the remaining shared metric and state exchanges.

## Matched trials

Use the [incident polygon path](INCIDENT_SUPPORT.md) and its complete
support control on the same cores. Both paths use routed Heun volume
sweeps. The 4,096-cell periodic travelling Alfvén wave uses the
[switching wave fixture](../../../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs) with prescribed motion, γ = 5/3,
unit permeability and binary64 code units. Each of four windows
contains three mixed ticks and a common close. The clock advances
by 1/8192 on every tick. Cells change timestep selection between windows.

Every layout uses 16 cores over two nodes. Values are medians over
three pairs per layout. Within each pair, the two runs have identical
rank placement and CPU sets. The launch order alternates between trials on each layout. Advance
time uses the slowest rank. Wins count how often the incident path
had a shorter advance. The derivative count is the largest rank sum
over 16 ticks, compared with 196,608 in the complete catalogue.
Both variants received the same total byte count at each layout.

| Ranks × workers | Complete (s) | Incident (s) | Wins | Derivatives | Reduction | Received (B) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 × 8 | 15.600 | 15.619 | 1/3 | 126,720 | 35.55% | 1,034,030,740 |
| 4 × 4 | 15.169 | 14.801 | 3/3 | 94,080 | 52.15% | 2,090,209,716 |
| 8 × 2 | 16.982 | 17.037 | 2/3 | 72,576 | 63.09% | 3,296,802,292 |
| 16 × 1 | 23.915 | 23.500 | 3/3 | 61,344 | 68.80% | 4,553,096,884 |

Wall time includes process launch and file output. The memory column
uses the largest process high-water mark in each run, in MiB.

| Ranks × workers | Complete wall (s) | Incident wall (s) | Complete peak (MiB) | Incident peak (MiB) |
| --- | ---: | ---: | ---: | ---: |
| 2 × 8 | 22.344 | 22.295 | 552.45 | 543.67 |
| 4 × 4 | 22.002 | 21.647 | 529.54 | 515.95 |
| 8 × 2 | 23.952 | 23.955 | 512.16 | 498.93 |
| 16 × 1 | 31.198 | 30.740 | 428.66 | 415.68 |

All 24 MPI runs matched the new serial reference at every tick and
produced identical final checkpoint bytes. Maximum relative volume
defect, conservation error and projection residual were 2.583e−14,
1.295e−14 and 9.913e−12. At each close, the full
divergence digest matched serial. Maximum absolute raw divergence over
the four snapshots was 0.0845877 for the linear least-squares cell
operator, 0.0845999 for the face means and 0.213388 for the
limited face reconstruction. This checks parallel reproducibility.
The moving-wave convergence gates remain separate.

## Allocation and reproducibility

Slurm permits two jobs to share a CPU on this partition. The first
study (4540–4553) matched the scientific histories, but concurrent
jobs used overlapping cores. Exclude its timings. In the retained
study, two dependency chains permit at most two pairs at once. The
runner compares requested CPU slots to distinct allocated CPUs at
launch, approximately every 12 seconds and after each run. All
86 samples agreed. A sample is a point-in-time check.
Concurrent jobs on other cores can still share caches and memory
bandwidth. Three pairs on this platform do not establish a portable
speedup or strong scaling with total core count.

Use solver `b67b59d9ca78d0e652088079f446a4f02f618a81`
from Slurm build 4502 and the scripts at
`b3b9eb3a16ec306788540efe6a59acb839f79af1`. The
[submission script](submit_incident_scale.py) submitted serial job
4555 and paired jobs 4556–4567. The [review](review_incident_scale.py)
in job 4568 reread all files, checked the expected dependencies and
compared 181 rank reports before saving the
[anonymized archive](../../../../../../tests/reference/m3_incident_scaling/b67b59d9ca/runs.json.gz)
and [summary](../../../../../../tests/reference/m3_incident_scaling/b67b59d9ca/summary.json).
Slurm 4569 passed 73 replay tests including seven for this comparison.

Replay the archive from the repository root with

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_incident_scale.py -v
```

For a new Slurm run use the [same verified build setup](DYADIC.md#evidence-and-replay).
Stage the Python imports, `incident_scale.sh` and both scale scripts
in a fresh directory. Include their hashes in `scale.sha256`. The
[runner](incident_scale.py) checks the source, launcher, rank affinity,
per-tick clock, coverage and serial bytes. Submit with
`submit_incident_scale.py BUILD_JOB_ID` and run
`review_incident_scale.py STAGING_DIRECTORY NEW_OUTPUT_DIRECTORY`
once all jobs pass.
