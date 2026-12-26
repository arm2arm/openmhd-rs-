# The gas box divided among many processes

Registered on 25 December 2026, before any run of this program on the cluster.

## Question

In the [first version for several nodes](../gas-box-nodes/README.md) every process
held the whole box. Four nodes were only 1.9 times faster than one, and the gas
only 1.4 times. In the new version a process holds its own cells and particles and
copies of the neighbours of its cells. Does it compute the same box, and how far
does it scale, up to 1,000 processes and more?

## What is divided

- **Cells.** Each process owns a run of cells and builds only these. It asks the
  others for the sites in boxes around them. If a cell could reach beyond its box,
  it is built again with a larger one.
- **The step of the gas.** Gradients, fluxes and new contents are found for own
  cells. Neighbours exchange their copies after each part.
- **The solver for the volumes.** Each iteration exchanges the copies and adds
  the sums of pieces of 1,024 cells in their fixed order.
- **Gravity.** Each process hands its own matter to the distributed TreePM solver
  and receives the forces on it. No process receives all of them.
- **Files.** Each process reads and writes its own part.
- **Sums over all processes** are now MPI reductions. Before, each process sent
  its numbers to every other one. Pairs without a message no longer communicate.

## State

The restart file of the earlier test: 128³ gas cells and 128³ dark matter particles
at a scale factor of 0.4225. Each run makes five steps to 0.4239.

## Runs

One process for each core, on 1, 2, 4 and 8 nodes with 48 cores each, and on as many
nodes as it takes for at least 1,000 processes. If too few cores are free for that,
two processes share a core. That run then tests the result and the messages, not the
speed. One more run on 4 nodes has 8 processes with 6 threads on each node.

## Limits

1. The final state file of every run has the digest of the earlier programs,
   `b9711aea60caaecae7082c6821d71b5f5c096efa919206e06753cd893c774195`.
2. With at least 1,000 processes the run completes, with the same digest.

There is no limit on the speed. The times are reported as they are, also where
more processes do not help.

## Amendment of 26 December 2026: a sorted state

First runs with 48 and 96 processes showed that the cells of the restart file lie in
the order that they had at the start, z = 63. A process then owns a loose cloud of
cells and needs many copies. The program now sorts all matter along a Hilbert curve
every 64 steps. Sorting changes the order of sums, and so the last digits. The five
steps of this test pass no multiple of 64, so limits 1 and 2 stay as they are.

To measure the program as it runs between sorts, all runs are also made from a sorted
copy of the state (`sorted.bin`, by `sort_state.py`). The first run from it, with 48
processes of revision `4c739a72`, gave the digest

`2302c2569319a54894582d19dcf934574bf3ab74e1652ab13f9055a5669aafe2`.

3. Every later run from the sorted state, with any number of processes and threads
   and with every later revision that is meant to keep the arithmetic, has this
   digest. A revision that changes the arithmetic on purpose is named in the results
   and has its own digest, equal for all numbers of processes.

The scaling from 1 to 96 processes is measured from this state, with 1, 12, 24, 48
and 96 processes. Below 48 processes the node is not full, so its cores run faster.
Speeds are therefore also given relative to a full node.

## Second amendment of 26 December 2026: other nodes

Too few of the 48-core nodes were in service for runs on two of them. After the first
runs there, the series moved to nodes with 64 newer cores (Intel Xeon Platinum 8352Y,
100 Gbit/s network) and is measured again from the start: 1, 12, 24, 48 and 64
processes on one node, 48 and 64 on each of two, and 64 on each of four. No speed of
one kind of node is compared with one of the other.

Four nodes have 256 cores. The run with at least 1,000 processes therefore has four on
each core, and tests the result only. The run with threads has 8 processes with 8
threads on each of the four nodes. The digests must not depend on the kind of node.
