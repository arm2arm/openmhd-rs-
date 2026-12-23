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

### Checks: passed

| Check | Result |
|---|---|
| 1. Equal states at 16³, fixed and deforming, on 1, 2, 4 and 8 ranks | All eight pass, with the solve alone (`34b36f62`) and with shared clipping (`e09e6b93`) |
| 2. Equal SHA-256 on all ranks after each interval | Passed in every run |
| 3. Same errors at 64³ as the registered solver | Equal in all printed digits after one interval, fixed and deforming |

### Time for one 64³ interval

Standing wave on irregular cells, eight steps, two sockets of 24 cores per
node. A full period has 128 intervals.

| Solver | Nodes × ranks × threads | Iterations | Fixed cells | Deforming cells |
|---|---|---:|---:|---:|
| Registered, diagonal | ½ × 1 × 24 | 54,400 | 1,955 s | 2,770 s |
| Lattice, `ff75d95e` | ½ × 1 × 24 | 19,200 | 1,163 s | 2,197 s |
| Shared solve, `34b36f62` | 1 × 2 × 23 | 19,200 | 525 s | |
| Shared solve, `34b36f62` | 2 × 4 × 11 | 19,200 | 383 s | |
| Shared solve and clipping, `e09e6b93` | 2 × 2 × 23 | 19,200 | 349 s | 1,054 s |

The columns give nodes, ranks per node and threads per rank. Each number is
one run.

Where the time goes in the last row, for rank 0 over the initial solve and one
interval:

| Part | Fixed | Deforming |
|---|---:|---:|
| Solve | 346 s | 356 s |
| of it Fourier preconditioner, with transposes | 108 s | 110 s |
| of it transposes | 54 s | 56 s |
| of it halo exchange | 40 s | 33 s |
| Cells | 28 s | 343 s |
| of it shared clipping | 10 s | 132 s |
| Curl and fit operators | 26 s | 264 s |

On deforming cells two thirds of the time is now work that every rank repeats:
checking and joining the cells, and fitting the operators.

### Search boxes left empty by moving cells

The clipping searches neighbours in boxes. When cells drifted apart, one empty
box made the builder double the box size. An empty box is now covered by the
sites around it, with the same exact bound. The mesh path of a full period at
32³ took 757 s before and 404 s after on one laptop, with equal output.
