# Lifetime of the opening state in a mixed moving window

A [mixed-window trial](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/window.rs)
now releases the opening fluid rows, cell and face rates, and closure
once their samples have been transferred to the hierarchy and moving
metric. Its input keeps the parameters, initial totals and scales,
mesh epoch and velocities needed along the trajectory. The new
synchronized state comes from the closing epoch, fields and rates.
The stationary hierarchy borrows inputs, including the optional
entropy state. The equal-bin branch still calls the synchronized step.

The [rollback experiment](OWNER_ROLLBACK.md) holds a separate,
sealed copy of the last accepted state on the original owners.
Both MPI builds below use that option. Changing the live trial
therefore measures a different source of replication.

## Independent builds

| Solver | Source revision | Release tests on nnewl2 |
| --- | --- | ---: |
| Control | `16ea46018948f102df66d5bda4253db3af472d41` | 212 |
| Trial | `d2b75a42fda2212d26b8c1c60a55fcd11b1e7376` | 213 |

The counts cover the vector-potential crate. The additional test
reconstructs the accepted state and checks the next step against an
independent trajectory. REANA passed formatting, strict Clippy,
1,010 workspace tests and three MPI tests on the trial. The ten
separate release cases are excluded from this workspace run.

All [17 REANA cases](../../../../../../tests/reference/m3_window_inputs/d2b75a42fd/README.md)
match in physical history, rank-local work, migration and received
bytes. The first replay incorrectly treated three motion durations
as exact data. The corrected test validates these timers separately
and checks every associated counter. The eight distinct original
images are archived. A read-only [comparison](compare_checkpoints.py)
checks both native seals and each binary digest and compares every
byte outside the two build identifiers and the two seals. This does
not change native restart checks or permit a cross-build restart.

## Two-node comparison

The [runner](mean_scaling.py) at
`d27f9daf034d571ddcd058ff6bee46955037d9fd`
uses the same [periodic switching wave](OWNER_LLOYD.md#matched-trajectories)
at 16³ in both builds. Job 4960 ran both serial references. Jobs
4972 and 4973 each ran three pairs, alternating the order and
keeping the CPU allocations fixed for each layout. Each MPI rank
reproduced its own serial history and all four divergence reports.
Each final image matched its own serial file byte for byte.
Across the two builds 688,594 bytes agreed after the independent
integrity checks. Application receive totals, work counters and the
largest rollback block did not change.

The table reports medians of three runs. Wall time includes Slurm
launch. The other times and peaks take the maximum over ranks in
each run before computing the median. Received bytes sum all ranks.

| Ranks × workers | Mode | Wall time (s) | Slowest rank (s) | Largest peak (KiB) | Received bytes |
| --- | --- | ---: | ---: | ---: | ---: |
| 4 × 2 | control | 28.358 | 21.474 | 525,912 | 2,121,866,288 |
| 4 × 2 | trial | 28.609 | 21.721 | 520,444 | 2,121,866,288 |
| 8 × 1 | control | 34.465 | 27.438 | 423,844 | 3,341,951,040 |
| 8 × 1 | trial | 34.938 | 27.879 | 419,992 | 3,341,951,040 |

Changes within pairs are 100 × (trial / control − 1), in pair order.

| Ranks × workers | Wall time | Slowest rank | Largest peak |
| --- | ---: | ---: | ---: |
| 4 × 2 | +1.059%, +1.413%, +0.709% | +1.173%, +1.803%, +0.822% | -0.754%, -1.122%, -0.756% |
| 8 × 1 | +1.417%, +1.360%, +1.574% | +1.715%, +1.452%, +1.828% | -0.946%, -0.925%, -0.646% |

The median peak fell by 1.04% on four ranks and 0.91% on eight.
Wall time rose by 0.88% and 1.37% respectively. Each of the six
pairs showed a lower memory peak and a longer run. These figures
quantify the storage trade-off for this small benchmark. The builds
differ, so this comparison alone cannot isolate the cause of the
timing change.

A full mesh and the synchronized MHD state are still present on each
rank. The window still needs fixed incidence. This 16³ experiment
does not determine strong or weak scaling at larger cell counts.

## Reproduction

Build both revisions separately using the [same toolchain](OWNER_LLOYD.md#reproduction).
Keep `before` and `before_revision` for the control in the same
staging directory as `driver` and `revision` for the trial. The
paired script expects the pinned helper scripts and the toolchain
record. Pass `16 --window-inputs` to the Python runner for the
serial pair and append the serial output directory for each MPI
allocation. Keep the executable and native restart within a build.

The [archived measurements](../../../../../../tests/reference/m3_window_inputs/d2b75a42fd/slurm.json.gz)
hold the source, binary and script hashes, rank placements, images'
digests, physical histories, traffic, work, timings and memory.
Replay the MPI and archive checks with Python 3.12 from the repository root.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_window_inputs.py -v
```
