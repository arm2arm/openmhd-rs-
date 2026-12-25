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
