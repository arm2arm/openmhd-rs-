# Faces of own cells: protocol

Written on 24 December 2026, before any run of the new program at 64³.

Until now every process kept the complete mesh: for each face its area, normal
and centroid, and also its polygon, the planes that meet in each corner and the
motion of the polygon. Only the rows of the own cells read the second group.
The new program sends that group only to the processes whose cells touch the
face. Area, normal, centroid and covariance of every face, and all cells, stay
complete on every process. The exact initial state and the exact state of the
error measurement are integrals over the polygons. Each process now computes
them for its own cells and sends the values to the others.

If a process finds a corner whose motion needs all polygons, all processes build
the complete mesh together. A program has to ask for divided faces. The wave
program does. The refinement program still keeps all polygons, since it cuts the
cells of other processes.

## Runs

One interval of the 64³ standing wave on irregular cells, with fixed and with
deforming (`sampled`) cells, as in the [runs of own fits](../own-fits/PROTOCOL.md).
The old program is `main` at `6bb96c48` with a memory reading at the end of each
solver phase. Both programs run one after the other in the same job on the same
nodes, on 2 and on 8 nodes, with 2 ranks of 23 threads per node.

## Checks

1. The state after the interval is the same to the last bit with both programs
   and on both node counts. The comparison leaves out the build identities and
   the checksum of the file, as in amendment 1 of the own fits.
2. The unit tests pass that compare a divided mesh with the mesh of one process,
   and `peers_repeat_every_step_of_one_process`.
3. With deforming cells on 8 nodes, the largest process needs less memory than
   with the old program.

## Reported numbers

Wall time of the interval, the split of rank 0, the largest resident memory of
any rank and the memory at the end of each phase. One run per layout shows no
scatter. There is no speed limit to pass, and a slower result is reported.

This does not divide the state, the cells or the surface table of the faces. The
M3 item on the distributed geometry catalogue stays open.
