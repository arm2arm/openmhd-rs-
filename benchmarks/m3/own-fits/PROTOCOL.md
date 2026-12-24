# Fits of own cells: protocol

Written on 24 December 2026, before any timing of the new program.

Until now every process stored the quadratic, linear and gas fits and the
moving-curl rows of all cells. The new program builds a fit when it first uses
it. A process therefore stores those of its own cells and their neighbours.
Gradients, face solutions, cell rates and curls are computed once and sent to
all processes.

## Runs

One interval of the 64³ standing wave on irregular cells, with fixed and with
deforming (`sampled`) cells, as in the [scaling runs](../node-scaling/README.md)
of 23 December. The old program is the one of those runs. Both programs run one
after the other in the same job on the same nodes, with 2 ranks of 23 threads
per node, on 2 and on 8 nodes.

## Checks

1. The state after the interval has the same SHA-256 with both programs and on
   both node counts.
2. The unit test `peers_repeat_every_step_of_one_process` passes.

## Reported numbers

Wall time of the interval, the split of rank 0, and the largest resident
memory of any rank. One run per layout shows no scatter, so a difference of a
few percent means nothing. There is no speed or memory limit to pass. A slower
or larger result is reported as such.

The state, the mesh and the matrix of the linear solve stay complete on every
process. This does not close the M3 item on the distributed geometry catalogue.
