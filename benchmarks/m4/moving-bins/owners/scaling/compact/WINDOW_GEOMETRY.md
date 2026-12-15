# Moving an opening mesh through changes of ownership

## What survives a drift

The [path](../../../../../../crates/moving-mesh/src/three_d/advance.rs)
keeps the original periodic box, ordered generators and winding
numbers. Compute each position from these inputs and the initial
velocity at the elapsed time. Reusing the same drift routine avoids
accumulating the rounding error of incremental motion. The initial
[stencil identities](STENCIL_KEYS.md) and cutoff still apply.

The [moving metric](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/metric.rs)
compares adjacent epochs for cell order and trajectory face keys.
Equality at each step preserves the initial identities. For indexed
geometry the comparison includes the sorted supporting planes at
each vertex, with multiplicity, permanent cell ID and signed image
in the lifted frame. A rank holding a partial set checks the faces
incident on its current owners, even at a dense closing step.
Ranks agree on the result before the sweep. The mixed path still
requires fixed incidence. A changed supporting plane fails the check.

With owner-local rollback the opening tessellation can now be
released on the first drift. A separate resident rollback parent
can keep it alive. The current mesh, ordered initial generators,
stencil identities and synchronized state remain global.

## Transferring a missing support

When a cut changes between drifts, the
[previous left owner](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/metric/support.rs)
sends the prior vertex records to new subscribers. A continuing
owner already has them. The message binds the geometry, velocity,
tick and both owner maps to the ordered face list and its route.
Receivers check the seal, route and completeness before installing
the records. A second migration before a drift may forward a record
or return it to a rank that still holds a local copy. The latter is
compared before removing the duplicate.

The release tests exercise changed periodic images, missing,
misrouted and stale packets, multiple wraps and the lifetime of the
opening mesh. REANA passed formatting, strict Clippy, 1,012 workspace
tests and three MPI tests. Ten separate release cases were excluded.
All 17 REANA cases matched their reference physics. Only the two
forced migrations changed the received byte counts.

## Two-node measurements

Both builds use [owner-local rollback](OWNER_ROLLBACK.md) for MPI,
the [same 16³ periodic switching wave](OWNER_LLOYD.md#matched-trajectories)
and the same output schedule. The preceding [change](STENCIL_KEYS.md)
is the control. The test counts below cover the vector-potential
crate in release mode on nnewl2.

| Solver | Source revision | Tests passed |
| --- | --- | ---: |
| Control | `180852569b5b90ea1985ffe2b8202e05152147c9` | 213 |
| Trial | `57df87e8c0edc8dd6feeaef574a90a1d0e78e425` | 215 |

The [driver](mean_scaling.py) at
`57df87e8c0edc8dd6feeaef574a90a1d0e78e425`
ran both serial references in job 4996. Jobs 5000 and 5001
each ran three pairs in alternating order with the same CPU
placement within pairs. All twelve MPI runs reproduced their
own serial histories, including four divergence diagnostics,
and their complete native checkpoint. Across builds, the
[read-only comparison](compare_checkpoints.py) verified executable
identities and file seals before comparing the other 688,594 bytes.
All agreed. Work, received bytes and rollback counts matched for
this wave.

Each entry below is a median of three runs. Wall time includes
Slurm launch. Rank time and peak process memory use the maximum
over ranks in each run. Application receive totals sum the ranks.

| Ranks × workers | Mode | Wall time (s) | Slowest rank (s) | Largest peak (KiB) | Received bytes |
| --- | --- | ---: | ---: | ---: | ---: |
| 4 × 2 | control | 29.304 | 22.463 | 434,368 | 2,121,866,288 |
| 4 × 2 | trial | 30.107 | 23.344 | 436,028 | 2,121,866,288 |
| 8 × 1 | control | 34.838 | 27.827 | 340,832 | 3,341,951,040 |
| 8 × 1 | trial | 34.571 | 27.583 | 335,064 | 3,341,951,040 |

Within each pair the change is 100 × (trial / control − 1).

| Ranks × workers | Wall time | Slowest rank | Largest peak |
| --- | ---: | ---: | ---: |
| 4 × 2 | +4.137%, -5.338%, +10.423% | +5.628%, -6.457%, +13.643% | -0.262%, +0.382%, +0.622% |
| 8 × 1 | -0.631%, -0.487%, -0.835% | -0.731%, -0.527%, -0.983% | -1.758%, -1.321%, -1.332% |

On four ranks the median peak increased 0.38% and median wall time
rose 2.74%. Changes in wall time range from −5.34% to +10.42%.
On eight ranks all three pairs used less memory and ran faster.
Median peak memory fell 1.69% and wall time fell 0.76%. This small
wave does not establish a general speedup or distributed scaling.

## Forced cut changes on an irregular 4³ mesh

The [probe](probe.sh) ran two native serial trajectories in job
4997. Jobs 4998 and 4999 ran the same builds on two nodes. They
force rejection after a migration and then retry, committing
changes on ticks 2, 6, 10 and 14. The trial and control matched
at every tick. Each MPI output was identical to its own serial
file. Across builds 11,214 bytes agreed after checking the two
native identities and seals. Job 5005 checked placement, output
hashes and the recorded increments on every rank.

| Ranks × workers | Control bytes | Trial bytes | Extra per cut | Extra for five cuts | Increase |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3 × 2 | 13,687,654 | 14,125,774 | 87,624 | 438,120 | 3.20% |
| 8 × 1 | 37,481,672 | 39,117,632 | 327,192 | 1,635,960 | 4.36% |

The [rank records](../../../../../../tests/reference/m3_window_geometry/57df87e8c0/migration.json.gz)
separate the rejected attempt in `OPEN`, committed migrations in
`MOVE` and the inclusive total in `COST`. Checkpoint output bytes
did not change. The totals include eight bytes per remote peer
for message lengths. They exclude MPI protocol overhead and the
four new digest agreements per changed cut. Each agreement delivers
32 × P × (P − 1) logical bytes for P ranks, adding 3,840 and 35,840
bytes respectively over five cuts. These are application counts.
The physical traffic crossing the node boundary was not measured.

The archived tests reject a changed route charge, misplaced bytes,
a missing rejected attempt, overlapping workers, a substituted
serial checkpoint and an incorrect build. They compare the
per-rank increments on Slurm with independent REANA runs.

## Reproduction

Build the two source revisions independently using the
[same toolchain](OWNER_LLOYD.md#reproduction). Stage the control
as `before` and `before_revision`, the trial as `driver` and
`revision`, and the helpers from the driver revision alongside
the toolchain record. Use `16 --window-inputs` for the serial
pair and append the serial output directory for each MPI
allocation. Keep each restart with its original executable.

The [Slurm archive](../../../../../../tests/reference/m3_window_geometry/57df87e8c0/slurm.json.gz)
contains build and script digests, placements, work, histories,
timings, peak memory and native file hashes. The
[REANA evidence](../../../../../../tests/reference/m3_window_geometry/57df87e8c0/README.md)
also covers resident rollback, rejection and a pending restart
from two ranks to four. Replay the checks with Python 3.12 from
the repository root.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_window_geometry.py -v
```

For the additional irregular case, use the same staged binaries
with [probe.sh](probe.sh) from
`6b1d4eb5d3c4f17293996e3c04da97c8d2ec5bde`.
The script expects the site MPI setup and verified input, binary
and helper manifests in the staging area. Run the single-task
reference first, then supply its job ID to the two-node 3 × 2 and
8 × 1 allocations. The recorded histories can be replayed offline
without access to the site.
