# Dropping the starting state: protocol

Written on 25 December 2026, before any run of the new program at 64³.

A wave with deforming cells advances in groups of eight steps. All eight follow one prescribed path from the start of the group.
Until now the program kept the complete starting state until the group ended: cells, faces, fits, solver matrix and rates.
The steps only read where each cell started and how fast it moves.

A count of the allocated memory at 32³ on two processes shows the cost. Three complete time levels are
alive in the middle of a step, and one of them is the starting state. It holds about 1.2 of at most 5.0 GB.

The new program keeps the starting positions and velocities and drops the rest. A failed step ends the run, as before, and the run
resumes from its last checkpoint. No calculation changes.

## Runs and checks

One group of eight steps of the 64³ standing wave on irregular deforming cells, on 2 and 8 nodes with 2 processes of 23 threads per node.
The old program is that of the [even fits](../even-fits/PROTOCOL.md) (`8cf3c102`). Both programs run one after the other in the
same job.

1. The state after the group is the same to the last bit with both programs and on both node counts.
2. The unit tests pass.
3. On 8 nodes the largest process needs less memory than with the old program.

Reported whatever they are: wall times and the largest memory on both node counts. Fixed cells do not use this path and are not run again.
