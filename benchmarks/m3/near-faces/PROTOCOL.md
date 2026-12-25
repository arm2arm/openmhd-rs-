# Faces near the own cells: protocol

Written on 25 December 2026, before any run of the new program at 64³.

Every process still keeps area, normal, centroid and covariance of all faces of the mesh, and tables built from them.
The new program keeps only the faces of its own cells and of the direct neighbours of these.
It solves for the fluxes at its own faces, builds the swept volumes of its own faces, and gives the other processes the results of its own cells.
Two processes that share a face both solve for its flux and get the same bits.

Every process still keeps the state, and position, volume and centroid of all cells. The solver that closes the swept volumes still
gets all edges of the mesh in every process. It works on them in full, so that its sums keep their order.

The new way applies to the wave ladder: metric fits of the curl, face values from cell averages, and a solver whose cells are divided like the mesh.
Other methods keep all faces. Local event clocks, the refinement check of event paths and the reference integrator need all faces and
refuse a mesh with near faces only.

## Runs and checks

One group of eight steps of the 64³ standing wave on irregular cells, deforming and fixed, on 2 and 8 nodes with 2 processes of
23 threads per node. The old program is that of the [light start](../light-start/PROTOCOL.md) (`2909bf35`). Both programs run one after the
other in the same job.

1. The state after the group is the same to the last bit with both programs and on both node counts. The printed errors and divergences are the same too.
2. The unit tests pass. One of them compares states, rates, divergences and checkpoints of 2 and 3 processes with those of one.
3. With deforming cells on 8 nodes the largest process needs less memory than with the old program.

Reported whatever they are: wall times and the largest memory in all runs. The new program sends the results of cells instead of those of
faces, and solves twice for the faces between processes, so the time can go either way.
