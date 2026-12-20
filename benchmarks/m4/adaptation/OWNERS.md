# Migrating mixed gas updates between gravity kicks

Registered on 20 December 2026 UTC for #13, #14 and #15. Repeat the
[four-interval live particle comparison](GRAVITY.md) on the same
irregular 64-cell periodic MHD fixture, with the same binary64 gas,
64 collisionless particles, PM carrier weights, energy and work gates.
After each split or merge, start with equal weights on the current
Peano–Hilbert curve. During each interval migrate to dyadic work
weights at tick 2 of 4. A cell carries its accepted state, pending
flux, potential rates and face history. Only the assigned rank can
commit that cell. At synchronization all ranks again hold the gas,
particle and source state. The tessellation, edits and PM force are
replicated in this experiment.

Use one release build of `adaptive-mpi`, one worker per rank and one
thread in BLAS. Run the independent controls concurrently. Use distinct
checkpoint paths. The executable takes a thread count or `serial`,
a checkpoint path or `new`, a stop name, and a fresh destination.

| Start | Stop | Ranks |
| --- | --- | --- |
| new | split, joint | serial |
| new | owner-split | 2 |
| new | owner-joint | 4 |
| two-rank prefix | owner-joint | 4 |

Require byte-identical checkpoints versus serial after both one and four
intervals, including the changed-rank restart. Reject an unavailable
opening force and independently withhold a closing force on rank 1
after migration. Require the complete joint checkpoint unchanged on
every rank and both evaluations reached for the latter failure.

At each tick require a unique record from every rank and the sum of
local commits equal to the global number due. At each midpoint require
matching sends and receives. Require actual transfers with pending
updates over the campaign. Report counts for each layout separately.
Retain the pressure, density, projection, GCL, kick-work and PM
continuity checks of the original comparison. This short test cannot
establish sustained collapse, rank-local remeshing or accuracy at a
given wall time.

## Measured migration and rollback

On 20 December 2026, the `9b14efe1` solver build reproduced both serial
checkpoints byte for byte, including resumption from two to four ranks.
The four-rank run used both Slurm nodes. The earlier one-node placements
and the first attempt with an invalid restart path are excluded. The
first reader treated the native 20-bit tick values as ordinal numbers.
Job 6225 replayed the same records with exact quarter-grid decoding.

| Job | Segment | Commits per rank | Cells sent | Sent with pending flux | Face evaluations |
| --- | --- | --- | ---: | ---: | ---: |
| 6211 | Two-rank prefix | 56, 42 | 8 | 0 | 2,180 |
| 6218 | Four-rank direct | 112, 112, 66, 98 | 82 | 34 | 8,656 |
| 6221 | Four-rank continuation | 84, 84, 49, 73 | 61 | 25 | 6,476 |

The direct run kept pressure above 0.99786. The largest normalized
budget and GCL residuals were below 7.18e−16 and 1.95e−15. Each
rank confirmed rollback after the injected closing-force failure.
The [next comparison](DENSITY.md) uses fixed mass thresholds and
three force levels. Its replay instructions cover both datasets.
