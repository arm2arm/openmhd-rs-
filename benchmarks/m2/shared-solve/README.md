# One wave run on several nodes

The 64³ wave runs spend most of their time in the linear solve that corrects the
vector potential. That solve is limited by memory bandwidth, so more cores in
one node barely help. Here every MPI rank keeps the complete state and the
ranks split the two slowest parts:

- The solve. Each rank takes a range of lattice planes, and the Fourier
  preconditioner is transposed between ranks.
- The clipping of the Voronoi cells. Each rank clips a share of the cells and
  sends certificates. Every rank checks all of them.

- Program: `apps/openmhd-mpi/examples/moving-wave-mpi.rs`, with the arguments
  of `moving-wave-ladder` and profile `lattice`.
- Solve: `crates/mhd-vector-pot/src/moving3/projection/team.rs`.

## Checks fixed before the first run

1. One, two, four and eight ranks give the same checkpoint, byte for byte, as
   the program without MPI (see the correction below). Cases: 16³ irregular cells, fixed and deforming,
   one macro interval.
2. After every macro interval all ranks compare the SHA-256 of their state. A
   difference stops the run.
3. At 64³ the errors agree with the registered one-node solver to the solve
   tolerance.

Timing is reported as measured. It has no limit to pass.

## Correction to check 1

A checkpoint stores the SHA-256 of the executable that wrote it and ends with
a checksum over the whole file. Two programs can therefore never write equal
files. After the first comparison showed this, check 1 was changed to:

- MPI runs of one executable are compared as whole files;
- the MPI program and the plain one are compared without these two fields.

`same.sh` does both.

## Results

### Equal states (source `34b36f62`, only the solve is shared)

All eight comparisons agree: fixed and deforming cells at 16³ on one, two,
four and eight ranks, on two nodes. Whole files are equal between rank counts,
and the states equal that of the plain program.
