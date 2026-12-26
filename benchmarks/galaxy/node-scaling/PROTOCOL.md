# Galaxies on several nodes

Registered on 25 December 2026, before any run on more than one node.

## Question

`galaxy` used one node. `galaxy-mpi` shares the work of one run among several
nodes. Does it compute the same galaxy, and how much faster is it?

## State

A copy of the restart file of the running finer merger (level 2) at 0.6 billion
years: 101,951 gas cells and 2,147,813 particles. The gas takes 4 to 5 steps in
each step of the stars and dark matter.

## Runs

`galaxy-steps STATE 2 8` advances the state by eight steps and prints the digest
of all bytes of the final state.

| program | nodes |
| --- | --- |
| before this change, commit 78148801, with one process | 1 |
| after, with two processes on each node | 1, 2, 4, 8 |

The nodes have two Xeon Gold 6252 processors with 24 cores each. All 48 cores
work. The largest number of nodes in one job of this kind of node is 5 on the
short queue, so 8 nodes run on the queue for long jobs.

## Limits

1. The digest is the same in all runs. A single different bit fails the test.
2. The processes compare all masses and positions at each step. A difference
   stops the run.

There is no limit on the speed. The times are reported as they are.

## Second part, 26 December 2026

Written after runs of earlier versions on one to four nodes, and before any run of the
version that divides the particles on the cluster.

So far every process held the whole galaxy and built the whole tree, so more processes on a
node made it slower. Now the processes divide the gas for its steps, the stars and dark
matter, and the tree. How does the time fall from 1 to 256 processes?

The state and the eight steps are the same as above. The cells are put in order along a curve before
the clock starts, as a run does every 64 steps. The nodes have two Xeon Platinum 8352Y processors
with 32 cores each.

| nodes | processes on each node | threads |
| --- | --- | --- |
| 1 | 1, 2, 8, 32, 64 | 64 divided by the processes |
| 1 | 1, 4, 16 | 1 |
| 2 | 48 | 1 |
| 2 | 64 | 1 |
| 4 | 8 | 8 |
| 4 | 64 | 1 |

Limit 1 stays: one digest for all of them. It differs from that of the first part, because the order
of the cells and of the sums is another one. The energy after the eight steps must agree
with that of the program before this change (revision d281587c) within 1e-9 of its size.
