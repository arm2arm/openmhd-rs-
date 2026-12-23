# One wave run on several nodes

The 64³ wave runs spend almost all their time in the linear solve that corrects
the vector potential. That solve is limited by memory bandwidth, so more cores
in one node barely help. Here every MPI rank keeps the complete state and the
ranks split only the solve. Each rank takes a range of lattice planes, and the
Fourier preconditioner is transposed between ranks.

- Program: `apps/openmhd-mpi/examples/moving-wave-mpi.rs`, with the arguments
  of `moving-wave-ladder` and profile `lattice`.
- Solve: `crates/mhd-vector-pot/src/moving3/projection/team.rs`.

## Checks fixed before the first run

1. One, two, four and eight ranks give the same checkpoint, byte for byte, as
   the program without MPI. Cases: 16³ irregular cells, fixed and deforming,
   one macro interval.
2. After every macro interval all ranks compare the SHA-256 of their state. A
   difference stops the run.
3. At 64³ the errors agree with the registered one-node solver to the solve
   tolerance.

Timing is reported as measured. It has no limit to pass.

## Results

None yet.
