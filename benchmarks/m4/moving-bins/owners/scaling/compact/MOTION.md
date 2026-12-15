# Owner-local instantaneous mesh motion

Registered 15 December 2026 UTC. Repeat the 12 [supported geometry
comparisons](SUPPORTED.md) in the same dimensionless periodic unit cube.
Keep the original site, cut, winding and affinity rules. Use the same
source for the reference and the rank-local calculation. Pass only the
owned generator velocities to the local path. Reuse an endpoint exchange
plan across the three fields below.

For zero-based generator index i and component multiplier m in (17,23,29),
use (((i+1)m mod 61) − 30)/256. Then add (1/2, −1/4, 1/8) to that field.
Finally use only this constant translation. All calculations use binary64.
The local and replicated S3–S4 branches must give identical normal speeds,
speed gradients, integrated volume and central moment fluxes, cell volume
derivatives and centroid velocities, including across winding and rank cuts.

Require the absolute total volume derivative, the face normal boost
residual, the volume derivative change and centroid velocity boost
residual to be at most 2e−12 in code units. Apply the same bound to the
constant translation with zero volume derivative. This diagnostic is
specific to instantaneous kinematics. It cannot certify finite-time
sweeps, induction, shocks or a complete timestep.

Test three collective errors before the comparison. Reject a shortened
cut, a velocity missing on one producer and a nonfinite row on one
producer. Require the original plan to remain usable after the two
velocity errors, including with empty ranks. Audit one 32-byte subscription
digest per remote rank and three binary64 components per unique remote
endpoint per field. Recheck all cell, face and certificate counts against
the previous archive. Keep the integrated solver unchanged.

## Local velocity exchange

[The plan](../../../../../../crates/moving-mesh/src/three_d/motion/local.rs)
borrows a single patch. It identifies the remote endpoints of each
local face, removes duplicates and checks the ordered ordinal lists
with each peer. Each application checks the owned IDs and finite
velocities collectively, then exchanges triples on the MPI thread.
Only the face and cell arithmetic runs inside the rank's Rayon team.

On a cut face the left rank can lack the right cell and its negative
incidence. Preserve the right-side chart translation when publishing
the shared face. Use its negative for the same lifted separation as
the complete reference, including periodic self-images. Both builders
keep the face-key order used by the compensated cell sums.

## Two-node results

All 12 layouts matched every reference field on both cells and faces
across the three prescribed fields. All three invalid inputs were rejected on
each layout. After the velocity errors the same plan still worked. The largest
absolute total volume derivative was 4.554e−18. The maximum cell and
face residuals across the boost and rigid controls were below 4.441e−16 and
2.221e−16. The four-rank 8³ irregular case reproduced the same counts
and residuals with one and two Rayon workers per rank.

Subscriptions count unique remote generator deliveries, summed across
consumers. Setup and payload are measured incoming bytes across ranks.
Setup counts the peer digests. Payload covers all three fields.
The final column is the calculated payload of sending all three fields
to every other rank, 72 N (P − 1) bytes for N sites and P ranks.
The counters exclude agreement hashes, collective status reductions,
protocol overhead and the separate geometry build.

| Mesh | Ranks × workers | Subscriptions | Setup | Payload | Calculated dense payload |
| --- | ---: | ---: | ---: | ---: | ---: |
| irregular 8³ | 1 × 1 | 0 | 0 | 0 | 0 |
| product 1³ | 4 × 1 | 0 | 384 | 0 | 216 |
| product 4³ | 4 × 1 | 128 | 384 | 9,216 | 13,824 |
| irregular 2³ | 4 × 1 | 24 | 384 | 1,728 | 1,728 |
| irregular 8³ | 2 × 1 | 256 | 64 | 18,432 | 36,864 |
| irregular 8³ | 4 × 1 | 603 | 384 | 43,416 | 110,592 |
| irregular 8³ | 4 × 2 | 603 | 384 | 43,416 | 110,592 |
| irregular 8³ | 8 × 1 | 1,055 | 1,792 | 75,960 | 258,048 |
| irregular 16³ | 4 × 1 | 2,229 | 384 | 160,488 | 884,736 |
| irregular 16³ | 8 × 1 | 3,651 | 1,792 | 262,872 | 2,064,384 |
| product 16³ | 8 × 1 | 3,072 | 1,792 | 221,184 | 2,064,384 |
| product 16³ | 4 × 2 | 2,048 | 384 | 147,456 | 884,736 |

On eight ranks with 16³ irregular sites, setup plus three applications
used 264,664 bytes, 87.18% below the dense payload estimate. On the
eight-cell control every remote row is needed, so setup adds overhead.
This measures one instantaneous operator. The solver still needs to
connect these rates to the two endpoints of a finite-time sweep, match
face changes, advance the gas and magnetic fields and reproduce restart
with the owner-local representation.

## Reproduction

Build [the MPI example](../../../../../../apps/openmhd-mpi/examples/owner-geometry.rs)
at `a32ee4bb32b9f4679714cadaee3c70855ca0107e` using the [supported
geometry build](SUPPORTED.md#reproduction). Append `rates` after the worker
count. For example, launch `owner-geometry irregular 16 1 rates` on
eight MPI ranks with one core per rank. The [Slurm driver](motion.sh)
and [reader](motion.py) at `6590b8a3d458fb8fcacc34d795a7cfdef9d5c6dd`
use the previous supported geometry archive as `previous.json`.

Build 4329 passed 12 targeted geometry tests, 50 centroid tests,
four parallel geometry tests, 13 sweep tests and strict MPI example
Clippy. Library Clippy reported five range-loop warnings. Jobs
4330–4341 compared the layouts on nnewl2. Only the single-rank
control ran on one node. Job 4342 verified the original reports.
Job 4343 passed 44 replay and negative tests. The
[rank reports](../../../../../../tests/reference/m3_local_motion/a32ee4bb32/matrix.json)
record the checked counts and maxima. Replay their checks with

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_motion.py -v
```
