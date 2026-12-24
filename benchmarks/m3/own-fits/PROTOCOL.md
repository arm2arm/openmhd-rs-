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

## Amendment 1, 24 December 2026

Written after the deforming case on 2 nodes and before any other comparison.

**What failed.** The two state files had different SHA-256 values. The file
stores two build identities of 32 bytes (from bytes 64 and 104) and ends with a
checksum over them (32 bytes). It therefore differs between any two
programs, also with the same state. At 16³ the old program, the current `main`
and the new program differ in these 96 bytes only.

**What changes.** Check 1 compares the SHA-256 of the file without bytes 64 to
135 and without the last 32. The files of the first comparison were not kept, so that case is run
again.

**New program.** It now also spreads the vector updates of the graph solve for
the swept volumes over the thread team. The timings of the first version stay in
the results.

## Amendment 2, 24 December 2026

Written before any timing of the version it describes.

**New program.** Each process now also assembles and stores only the rows of the
curl matrix that belong to its own lattice planes. It receives the entries of
its own columns from the processes that hold their rows. The complete matrix
stays if the cells form no cube, if all volumes are equal, so that the direct
Fourier solve may apply, or with another solver. The 8-node comparison uses this
version. The unit test `peers_hold_their_parts_of_the_complete_matrix` joins
check 2.

## Amendment 3, 24 December 2026

**Two smaller savings after the runs of amendment 2 were submitted.** They are
not part of those runs. Repeated solves for the refinement of the reconstruction
skip the condition estimate that no caller reads, and the energy ledger merges
its sorted rows directly instead of building temporary maps. The unit tests of
the reconstruction sweeps and of the moving solver pass. If these savings are
timed, the final state must have the same hash as before.
