# A disc of gas and dust on many processes

Registered on 26 December 2026, before any of these runs.

## Question

Until now every process held the whole disc, and the processes shared the loops
over it. Now they divide the gas and the dust for the step of the gas, as the gas
box does. Does the result still not depend on the number of processes, and how
much faster is a disc on 1 to 96 processes?

## State

A copy of the restart file of the wide dust run `w`
([dust layers](../dust-layers/PROTOCOL.md)) at the time 24 / Ω: 518,424 cells of
gas and dust.

## Runs

`disc-mpi` goes on from the copy until 24.2 / Ω, about 170 steps.
Every process has one core for each of its threads.

| program | nodes | processes on each node | threads |
| --- | --- | --- | --- |
| before, 91b1f896 | 1 | 2 | 32 |
| after | 1 | 1 | 64 |
| after | 1 | 2 | 32 |
| after | 1 | 8 | 8 |
| after | 1 | 64 | 1 |
| after | 2 | 48 | 1 |
| after | 4 | 8 | 8 |

The nodes have two Xeon Platinum 8352Y processors with 32 cores each.

The time of a step is the mean over the last 0.1 / Ω. The new program sorts the
cells along a curve every 64 steps, so the first steps after the start still have
the old order.

## Limits

1. The last restart file is the same, byte for byte, in all runs of the new
   program.
2. The new program differs from the old one, because the order of the cells sets
   the order of the sums. The totals of mass and dust in `history.tsv` agree with
   those of the old program within 1e-9 of their value.

There is no limit on the speed. The times are reported as they are.

## Second part, 26 December 2026

The first runs showed two costs that grow with the number of processes: every process collected the
whole mesh after each step, and it computed the whole Fourier grid of the gravity. The next version
does neither. It repeats the layouts above and adds, before any of its runs:

| nodes | processes on each node | threads |
| --- | --- | --- |
| 1 | 16 | 1 |
| 4 | 64 | 1 |

The limits stay. The sum of the heat lost is now rounded in another way, so the last file has
another digest than in the first part.

## Third part, 26 December 2026

Written after the second part and before these runs. To follow the time from a single process, the version
of the second part also runs with 1 and 4 processes of one thread on one node. The limits stay, and the digest
must be that of the second part.
