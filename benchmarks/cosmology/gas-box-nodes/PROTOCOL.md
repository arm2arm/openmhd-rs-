# The gas box on several nodes

Registered on 25 December 2026, before any run of this program on the cluster.

## Question

`cosmic-box` used one node. `cosmic-box-mpi` shares the work of one run among
several nodes. Does it compute the same box, and how much faster is it?

Every process holds the whole state. The gas is shared as in
[the galaxies](../../galaxy/node-scaling/PROTOCOL.md). For gravity each process
hands its part of the matter to the distributed TreePM solver of milestone M3.

## State

A copy of the restart file of the running [box](../gas-box/PROTOCOL.md) with 128³
gas cells and 128³ dark matter particles, at a scale factor near 0.42. Each run
continues from it to the same later scale factor, about five steps on.

## Runs

| program | nodes |
| --- | --- |
| before this change, commit 78148801, with one process | 1 |
| after, with one process | 1 |
| after, with two processes on each node | 1, 2, 4 |

The nodes have two Xeon Gold 6252 processors with 24 cores each. All 48 cores
work.

## Limits

1. The final state file `a-*.bin` of all runs of the new program has the same
   SHA-256 digest. A single different bit fails the test.
2. The file of the old program is compared too. The file holds the energy that
   gravity has released, which is a sum over all particles. If the files differ
   in this number only, the test passes and the difference is reported.

There is no limit on the speed. The times are reported as they are.
