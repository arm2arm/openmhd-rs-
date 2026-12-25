# The gas box on several nodes: results

These are the results for the [protocol](PROTOCOL.md). The state is the box with
128³ gas cells and 128³ dark matter particles at a scale factor of 0.4225. Each
run makes five steps to 0.4239 and saves the state.

| program | nodes | processes | whole run (s) | gas (s per step) | gravity (s) |
| --- | --- | --- | --- | --- | --- |
| before, 78148801 | 1 | 1 | 293 | | |
| after, 96ef92f2 | 1 | 1 | 267 | 13.6 | 14.7 |
| after, 96ef92f2 | 1 | 2 | 264 | 12.5 | 15.5 |
| after, 96ef92f2 | 2 | 4 | 189 | 10.5 | 8.3 |
| after, 96ef92f2 | 4 | 8 | 162 | 9.8 | 5.4 |

The gravity time is for one solution. Each step needs one, and the start of a run
needs another. The whole run also reads and writes the state and finds the
potential energy, which takes 80 to 105 s of it.

All final state files are the same, with the old program too:
`b9711aea60caaecae7082c6821d71b5f5c096efa919206e06753cd893c774195`.
So both limits hold on one, two and four nodes.

A step takes 28 s on one node, 19 s on two and 15 s on four. Gravity is 1.8 and
2.7 times faster on two and four nodes. The gas gains only a factor of 1.3 to 1.4,
because every process solves the equations for the volumes of all cells.

## An earlier version

In version 4413cc93 the solver of gravity knew nothing about the step before. It
then walks the tree twice, first to measure the work of each part of the box and
again with balanced parts. One solution took 14.6 s with one process, but 24.6 s
with two on one node and 13.4 s with four on two nodes. Now each solution starts
from the work of the one before. The final file did not change.
