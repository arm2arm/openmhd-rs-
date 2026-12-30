# One wave run on several nodes

[Rank profile and matched controls for #553](profile/README.md) separate startup,
the eight accepted steps and output. The new comparison awaits compute approval.

The 64³ wave runs spend most of their time in the linear solve that corrects the
vector potential. That solve is limited by memory bandwidth, so more cores in
one node barely help. Here every MPI rank keeps the complete state and the
ranks split the slowest parts:

- The solve. Each rank takes a range of lattice planes, and the Fourier
  preconditioner is transposed between ranks.
- The Voronoi cells. Each rank clips one contiguous range of cells and closes
  the faces whose left cell is in its range. Ranks send the exact polygons of
  faces between two ranges, so both sides are compared as before, and then the
  finished faces.
- The operators. Each rank computes the quadratic fits, the rows of the moving
  curl and the rows of the curl matrix for its range and sends them.

If a rank meets an error, every rank repeats that part alone and reports the
error of a run without MPI.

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
| 1. Equal states at 16³, fixed and deforming, on 1, 2, 4 and 8 ranks | All eight pass, with the solve alone (`34b36f62`), with shared clipping (`e09e6b93`), with shared faces and operators (`c84d9240`) and with merged sweeps (`dc73fd1a`) |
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
| and shared faces and operators, `c84d9240` | 2 × 2 × 23 | 19,200 | | 832 s |
| and merged sweeps, `dc73fd1a` | 2 × 2 × 23 | 19,200 | | 798 s |

The columns give nodes, ranks per node and threads per rank. Each number is
one run.

Where the time goes for rank 0 over the initial solve and one interval, in
seconds. The first two columns are `e09e6b93`. Its deforming column was measured
again with more timers in `7fc44d88`, which took 1,052 s:

| Part | Fixed | Deforming, before | Deforming, `dc73fd1a` |
|---|---:|---:|---:|
| Solve | 346 | 352 | 357 |
| of it Fourier preconditioner, with transposes | 108 | 110 | 111 |
| of it halo exchange | 40 | 33 | 37 |
| Cells | 28 | 345 | 206 |
| of it clipping | 10 | 132 | 159 |
| of it joining cells and faces | | 178 | 13 |
| of it messages | | 2 | 16 |
| Operators | 26 | 261 | 181 |
| of it fits and rows of the curl | | 167 | 100 |
| of it curl matrix | | 61 | 50 |
| Sweeps | | 98 | 61 |
| Face ledger | | 37 | 24 |

The clipping time now includes closing the own faces. The rows and fits need
44 s of messages, because every rank stores all of them. What each rank still
repeats is the graph solve of the sweeps, the last steps of the curl matrix
and the fits of the gas averages.

### Search boxes left empty by moving cells

The clipping searches neighbours in boxes. When cells drifted apart, one empty
box made the builder double the box size. An empty box is now covered by the
sites around it, with the same exact bound. The mesh path of a full period at
32³ took 757 s before and 404 s after on one laptop, with equal output.

### Nearest neighbours first

A cell is cut out of the box by one plane per neighbour. The planes now come in the
order of their distance, and the cutting ends at the first plane that is too far
away to touch the cell. The bound of the distance includes the rounding, so
no plane that could cut is left out. Faces that a plane does not touch are no longer
rebuilt.

The cells are the same. The states of a run are not equal in every bit, because the points of a face can come out in
another order: at 32³ 95 bytes of a checkpoint differ, and all printed digits agree.

| 32³ standing wave, deforming cells, one laptop | Time per interval |
|---|---:|
| Before | 63.5 s |
| Nearest neighbours first | 48.4 s |
| and untouched faces kept | 45.1 s |
| and earlier projections (below) | 37.5 s |

### Start from earlier projections (`reuse`)

The profile `reuse` is `lattice` with another start of the projection. Eight stages follow
each other closely in time, so their projections are similar. Each solve now starts from the best
combination of the last four (Fischer 1998, CMAME 163, 193) instead of zero. The
second of the two solves of a projection stops at the same absolute residual as the
first, because it only corrects it.

| Iterations over the same time | `lattice` | `reuse` |
|---|---:|---:|
| 16³, deforming | 5,134 | 2,987 |
| 32³, fixed | 10,157 | 5,244 |
| 32³, deforming | 10,147 | 5,848 |

The errors of the wave agree in all printed digits. The answer still depends on the solve tolerance of 10⁻¹¹ in
the last places, so `reuse` is a profile of its own and the running 64³ waves do not use it. Checkpoints
keep the four projections, and a restart continues with the same bits.

`moving3::tests` compares one and several processes and a restart, bit by bit.

## The present program on one to eight nodes

Written on 26 December 2026 before the runs. The running 64³ waves use revision `0d36366c`. The mesh and the solve have become faster since. Revision `f59d86e0`
runs the first interval of the irregular standing wave on 64³ deforming cells, with the profiles `lattice` and `reuse`, on 1, 2, 4 and 8 nodes with two
24-core processors each, 8 ranks per node and 6 cores per rank. For comparison `0d36366c` runs on 2 and 8 nodes. Runs of one program and profile must
end in the same checkpoint, byte for byte. The time has no limit.

The [combined table](#measured-time-for-eight-steps) below includes both profiles and the earlier solver.
The sixth core of a rank serves its messages.

The section first named `d01eb5e5`, whose eight runs stopped at the start: since `f8da1f51` the program ran on a worker of one team of threads and could
not open its own. `f59d86e0` corrects this, and the automatic checks now run the wave and refinement programs on two processes.

### What did not scale

Seconds of rank 0 of `f59d86e0` with `lattice`, over the initial solve and the interval:

| Part | 2 nodes | 4 nodes |
|---|---:|---:|
| Solve | 320 | 234 |
| of it Fourier preconditioner, with transposes | 70 | 68 |
| of it scalar products | 21 | 28 |
| of it halo exchange | 32 | 26 |
| of it the matrix and the rest | 197 | 112 |
| Cells | 71 | 49 |
| Operators | 61 | 39 |
| Sweeps | 41 | 40 |

The matrix scales. The rest was changed:

- **Fourier preconditioner.** The fields are real, but all their modes were computed and sent. Now half of them are.
- **Scalar products.** Each rank sent its sums to every other rank in a message of its own, three times per iteration. Now one gather serves all ranks, and
  two of the three products share it.
- **Halo.** Several threads pack and unpack the messages.
- **Sweeps.** Every rank solves the graph that closes the volumes of the cells. Its conjugate gradients had the diagonal as preconditioner and took 185
  iterations at 32³, more on larger meshes. A Fourier preconditioner takes 15. The solve ends at the same residual. If the cells form no lattice,
  the old solve does it.

The last digits of a state can change, so the checkpoints differ from those of `f59d86e0`. On one laptop the first interval of the 32³ wave takes 10,148 iterations
in place of 10,149, and its `STATE` line is equal in all printed digits.

Written before the runs: revision `b623293e` repeats the runs of `f59d86e0` on 1, 2, 4 and 8 nodes and adds 16 nodes with 4 ranks each, since the 64
planes limit a run to 64 ranks. Runs of one profile must end in the same checkpoint, and the `STATE` lines must agree with those of `f59d86e0` in the first six digits.

### Measured time for eight steps

The latest times are in [Fewer processes with more threads](#fewer-processes-with-more-threads): 325.1 s on one node and 90.4 s on eight.

**With 8 ranks per node the first interval takes 114.1 s on eight nodes with projection reuse**, down from 210.4 s with the first
revision and the same profile. One node takes 376.1 s, down from 525.8 s. The speedup from one node to eight is 3.29×. It was 3.59× one
revision earlier, because the last change helps a single node more. `44a870d1v3` is `44a870d1` built for processors with AVX2. The complete state, cell measures and swept-volume graph still reside on each rank.
The 16-node extension has no result. The partitions for this 48-core hardware allow at most ten nodes per job.

Seconds for the first of 128 intervals of the standing wave on displaced, deforming 64³ cells. Each run uses
eight MPI ranks per node with five worker threads and one core for messages per rank. Each layout ran once.
The time is the largest interval time printed by any rank, excluding the initial solve and the write.
The iteration count includes the projections in the interval.

<!-- replay: python3 timings.py -->

| Revision | Profile | Iterations | 1 node | 2 nodes | 4 nodes | 8 nodes |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 0d36366c | lattice | 19234 | – | 559.8 | – | 332.3 |
| f59d86e0 | lattice | 19234 | 745.6 | 476.0 | 351.0 | 276.6 |
| f59d86e0 | reuse | 9909 | 525.8 | 344.9 | 253.1 | 210.4 |
| b623293e | lattice | 19232 | 670.5 | 412.1 | 282.0 | 217.0 |
| b623293e | reuse | 9910 | 476.1 | 294.7 | 202.7 | 157.5 |
| 46d5e717 | lattice | 19371 | – | – | – | 175.0 |
| 46d5e717 | reuse | 9969 | 450.7 | 269.4 | 172.1 | 125.4 |
| 44a870d1 | reuse | 10156 | 376.1 | 220.8 | 148.5 | 114.1 |
| 44a870d1v3 | reuse | 10156 | 362.8 | – | – | 112.8 |

29 runs. Checkpoints match within each revision and profile. Both STATE rows agree in all printed digits.

The two state lines report the opening and end diagnostics, including magnetic error and all nine raw, exact
and paired divergence norms. Agreement exceeds the required six digits. Different profiles and builds have
different checkpoint hashes. The faster swept-volume solve distributes the component's rounding remainder
over all cells before solving, while the old grounded solve leaves it at the anchor. It falls back to the
diagonal method when the averaged stencil is unsuitable or the solve does not converge within 100 iterations.
The convergence and volume limits are unchanged.

Run `python3 timings.py` here to check and rebuild the table from [intervals.tsv](intervals.tsv).
To extract it again, run `python3 timings.py --collect LOGDIR` on the original reports named
`out-REVISION-PROFILE-NODES-JOB.out`. Each contains the sorted unique `MACRO` and `STATE` lines,
the SHA-256 of the checkpoint and a completion marker. The failed launcher build is kept in the account above.

For example, after building the MPI example in release mode at the selected revision, use one of the
two profile names and an allocation with NODES nodes:

```sh
export OMP_NUM_THREADS=1
mpirun -np "$((8*NODES))" --map-by ppr:8:node:pe=6 --bind-to core ./moving-wave-mpi \
  standing 64 jitter sampled reuse 128 3 1 5 state.bin
sha256sum state.bin
```

These times measure one short interval. The [full-period qualification](../deforming-ladder/README.md)
uses its original executable throughout.

## Less repeated work per process

Written on 28 December 2026 before the runs. On eight nodes a process spends about 40 of 187 s, initial solve included, on work that every other process
repeats, and 21 s on the transposes of the Fourier preconditioner. Revision `46d5e717` changes three parts:

- **Faces.** Each process received and decoded all faces of the box, and then dropped those away from its cells. Now it receives only the faces of
  its cells and their neighbours. The table that finds neighbouring sites uses all threads.
- **Sweeps.** Each process gathered all edges of the mesh and sorted them into a graph. Now each builds the rows of its own cells and shares them.
- **Fourier preconditioner.** It only steers the iteration, so its transforms and messages now have single precision.

`46d5e717` repeats the runs of `b623293e` with `reuse` on 1, 2, 4 and 8 nodes, and with `lattice` on 8 nodes. Runs of one profile must
end in the same checkpoint, byte for byte. The `STATE` lines must agree with those of `b623293e` in the first six digits. The time has no limit.

**Both checks passed.** The four checkpoints of `reuse` are equal, and all `STATE` lines agree in every printed digit. The times are in the
[table above](#measured-time-for-eight-steps). Seconds of rank 0 with `reuse`, initial solve included. Indented parts belong to the part above them:

| Part | 1 node, before | 1 node, now | 8 nodes, before | 8 nodes, now |
| --- | ---: | ---: | ---: | ---: |
| Solve | 266.9 | 253.6 | 84.3 | 70.2 |
| – Fourier preconditioner | 37.4 | 27.2 | 29.1 | 19.3 |
| – halo exchange | 28.7 | 22.8 | 17.9 | 11.7 |
| – scalar products | 15.2 | 16.8 | 10.6 | 12.3 |
| Cells | 116.8 | 104.3 | 37.4 | 20.5 |
| Operators | 106.8 | 107.6 | 28.0 | 28.0 |
| Sweeps | 12.9 | 7.8 | 10.9 | 5.5 |
| Rates and updates | 39.1 | 39.3 | 15.4 | 15.5 |
| Largest memory, GB | 8.3 | 7.9 | 3.3 | 3.0 |

"Before" is `b623293e`, "now" is `46d5e717`. The preconditioner in single precision costs 59 more iterations in 9,910 and still saves a third of its time.

### Eight times the cells on eight times the nodes

Also written before the run. The geometry accepted at most 64³ cells, even with the feature `large-geometry-budget`. The feature now allows 128³. The first interval
of the standing wave on 128³ displaced, deforming cells runs with `reuse` on 8 nodes, 8 ranks per node and 6 cores per rank. A rank then has as many own cells
as with 64³ cells on one node. Recorded are the time, the iterations and the memory of rank 0. The run must keep all limits of the program. It has no limit on
time and does not test the accuracy of the wave.

**The run finished in 1,069.4 s for its eight steps and kept all limits of the program.** It is 2.4 times slower than 64³ on one node. The projections need
16,699 iterations in place of 9,969, because the weak screen that holds the short waves falls as 1/N². Seconds and memory of rank 0, initial solve included:

| Part | 64³, 1 node | 128³, 8 nodes |
| --- | ---: | ---: |
| Solve | 253.6 | 754.2 |
| – Fourier preconditioner | 27.2 | 123.6 |
| – halo exchange | 22.8 | 160.8 |
| – scalar products | 16.8 | 97.6 |
| – matrix and the rest | 186.8 | 372.2 |
| Cells | 104.3 | 158.5 |
| Operators | 107.6 | 182.6 |
| Sweeps | 7.8 | 45.8 |
| Rates and updates | 39.3 | 107.4 |
| Largest memory, GB | 7.9 | 17.8 |

Revision `23245408`, 64 ranks. The checkpoint has 738 MB and the SHA-256 `4a5e6b543d42eec0624ae936df0cbcc09a3085f2c2bee98ee9156a2916a7c7de`. A row of the
matrix has about 220 entries and reaches three planes to each side. A rank now owns two planes in place of eight, so it imports three times as many cells as it
owns and repeats more of the work on neighbouring cells. The matrix is still the largest single cost. With 28 bytes per entry, one iteration reads about 1.6 GB on
every node.

### Fewer iterations are hard to get

One projection at 64³ takes about 600 iterations in each of its two solves. A 16³ system with the screen of a 64³ box takes as many (603), so
other preconditioners were tried on it, in a prototype outside this repository:

| Preconditioner | Iterations | Extra work per iteration |
| --- | ---: | --- |
| Diagonal | 1,893 | |
| Fourier average, the present one | 603 | |
| and a Fourier solve at the true cell positions, linear to quintic interpolation | 558–578 | one more Fourier solve |

The same test on 12³ cells, where the present one takes 583:

| Added to the Fourier average | Iterations | Extra work per iteration |
| --- | ---: | --- |
| Inverse blocks of 2³, 3³ or 4³ cells | 567, 512, 468 | small |
| Sparse approximate inverse on 3³ or 5³ cells | 454, 322 | up to about one matrix product |
| Exact solve in the space of discrete gradients | 541 | a second sparse solve |

The curl of irregular cells almost annihilates one field per cell. These fields are short waves that follow the local shape of the mesh, and only the
weak screen (1/64² of the diagonal) holds them. None of the additions saves more than it costs. Starting the second solve from the search directions of
the first saves 22 of 587 iterations in one case and 3 of 416 in another.

## Directions in single precision

Written on 28 December 2026 before the runs. The matrix has about 220 entries per cell with 28 bytes each. It fits into no cache, so the memory limits the
product. The conjugate directions now use a copy with 14 bytes per entry, and the messages of this product are half as long. The answer is still held to
double precision: whenever the residual has fallen by 10⁴ and at the end, the complete product measures it, and the solve continues from there. It
returns only when the measured residual is at most 10⁻¹¹. The values do not depend on the number of processes or threads.

Two tests came first. One node of 48 cores with 40 threads forms the product for 64³ cells of a regular pattern with 203 entries per row:

| Entries | Time per product |
| --- | ---: |
| Double precision, 28 bytes | 10.4 ms |
| Single precision, 14 bytes | 6.4 ms |
| Single precision, 16 bytes in one register | 7.3 ms |
| Single precision, groups of eight entries | 9.8 ms |

A prototype outside this repository solved a 16³ system with the screens of larger boxes, as [above](#fewer-iterations-are-hard-to-get):

| Screen of a box with | Iterations, double | Iterations, single | Complete products |
| --- | ---: | ---: | ---: |
| 64³ cells | 606 | 617 | 4 |
| 128³ cells | 1,120 | 1,134 | 4 |
| 256³ cells | 2,078 | 2,139 | 5 |

The new revision also merges the matrix rows as sorted lists, which changes no bits. It repeats the runs of `46d5e717` with `reuse` on 1, 2, 4 and 8 nodes, and the
run with 128³ cells of `23245408` on 8 nodes. Runs with the same cells must end in the same checkpoint, byte for byte. The `STATE` lines must agree with those of the
earlier revisions in the first six digits. A second build of the same source for processors with AVX2 (`-C target-cpu=x86-64-v3`) runs on 1 and 8 nodes.
Rust does not fuse products and sums on its own, so its checkpoint must be the same too. The time has no limit.

**Results.** The four runs of `44a870d1` with 64³ cells end in the same checkpoint, byte for byte. All `STATE` lines agree with those of the earlier revisions in
every printed digit, also with 128³ cells.

**The rule for the AVX2 build failed as written.** Its checkpoint is not the same file. A checkpoint also stores the fingerprints of its source and of its
program with the compiler flags, so the rule could not be met by any second build. The two files differ in four fields of 32 bytes: these two fingerprints and two
checksums that cover them. All other bytes of the 92,275,270 are equal, on one node and on eight.

| Eight steps, seconds | 1 node | 2 nodes | 4 nodes | 8 nodes | 128³ cells, 8 nodes |
| --- | ---: | ---: | ---: | ---: | ---: |
| `46d5e717`, and `23245408` for 128³ | 450.7 | 269.4 | 172.1 | 125.4 | 1,069.4 |
| `44a870d1`, single precision | 376.1 | 220.8 | 148.5 | 114.1 | 904.5 |
| `44a870d1v3`, built for AVX2 | 362.8 | – | – | 112.8 | – |

With 128³ cells the projections take 17,087 iterations in place of 16,699. Seconds of rank 0, initial solve included:

| Part | 64³, 1 node, before | now | 128³, 8 nodes, before | now |
| --- | ---: | ---: | ---: | ---: |
| Solve | 253.6 | 187.4 | 754.2 | 570.3 |
| – matrix and the rest | 186.8 | 136.5 | 372.2 | 280.3 |
| – halo exchange | 22.8 | 14.3 | 160.8 | 97.2 |
| – Fourier preconditioner | 27.2 | 28.2 | 123.6 | 127.2 |
| – scalar products | 16.8 | 8.4 | 97.6 | 65.6 |
| Cells | 104.3 | 103.9 | 158.5 | 159.1 |
| Operators | 107.6 | 85.0 | 182.6 | 158.3 |

The operators gain from the sorted rows. The checkpoint with 128³ cells has the SHA-256 `05fe8715fa05020811acf43c68e0f86d959624ead60a17de5454c9c44d9b6b93`.

## Fewer processes with more threads

Written on 28 December 2026 before the runs. All runs above use 8 ranks per node with 5 threads and a core for messages each. A rank repeats the fits of the
planes next to its own, and every rank goes through the whole cell list. With 128³ cells on 8 nodes a rank owns only two planes, and the repeated parts take
about a quarter of the time. With fewer ranks per node each owns more planes and has more threads for the common work, but one core sends more messages.

Revision `33365ec2` also rejects distant fit candidates before the exact distance test. Its AVX2 build runs the first interval with `reuse` on 8 nodes, with
64³ and 128³ cells and three layouts per node: 8 ranks of 6 cores, 4 of 12 and 2 of 24. One core of each rank serves messages. Runs with the same cells must end in the
same checkpoint, byte for byte. The `STATE` lines must agree with those of the earlier revisions in the first six digits. The time has no limit, and the fastest
layout with 128³ cells becomes the recommended one.

**Four ranks per node are the fastest with 128³ cells.** They take 12% less time than eight. With 64³ cells, four and two ranks take 18% less. The three runs with the same
cells end in the same checkpoint, byte for byte, and all `STATE` lines agree with those of the earlier revisions in every printed digit ([values](layouts.tsv)).

| Eight steps on 8 nodes | 8 ranks per node | 4 ranks per node | 2 ranks per node |
| --- | ---: | ---: | ---: |
| 64³ cells, seconds | 109.6 | 90.4 | 90.1 |
| 128³ cells, seconds | 873.9 | 769.6 | 774.9 |
| 128³ cells, memory of rank 0, GB | 17.7 | 23.3 | 37.8 |
| 128³ cells, about this memory on a node, GB | 141 | 93 | 76 |

Seconds of rank 0 with 128³ cells, initial solve included:

| Part | 8 ranks per node | 4 ranks per node | 2 ranks per node |
| --- | ---: | ---: | ---: |
| Solve | 558.6 | 510.9 | 511.5 |
| – Fourier preconditioner | 127.6 | 103.7 | 112.7 |
| – halo exchange | 93.8 | 83.7 | 90.4 |
| – scalar products | 65.9 | 46.3 | 27.1 |
| Cells | 160.1 | 142.3 | 154.8 |
| Operators | 136.1 | 116.1 | 115.2 |
| Rates and updates | 104.0 | 79.7 | 71.2 |
| Sweeps | 45.4 | 36.4 | 35.4 |

A run on N³ cells can use at most N ranks. With four ranks per node of 48 cores, this limit is 32 nodes or 1,536 cores for 128³ cells. That size is not measured.

The comparison with one node needs the same layout. Also written before the runs: the same build runs 64³ cells with four ranks per node on 1, 2 and 4 nodes. The
checkpoints must be those of the run on 8 nodes, byte for byte.

**With this layout eight nodes are 3.60 times faster than one.** All four checkpoints are the same file, and the solver needs 10,156 iterations in each run.

| Eight steps, 64³ cells, 4 ranks per node | 1 node | 2 nodes | 4 nodes | 8 nodes |
| --- | ---: | ---: | ---: | ---: |
| Seconds | 325.1 | 190.7 | 123.0 | 90.4 |
| Speedup over one node | 1.00 | 1.71 | 2.64 | 3.60 |
| Fraction of perfect scaling | 100% | 85% | 66% | 45% |

On 26 December, before the repeated work was divided, the same steps took 525.8 s on one node and 210.4 s on eight (`f59d86e0`, 8 ranks per node). They are now
1.62 and 2.33 times faster. This compares the whole change: the code, the AVX2 build and the layout.

Seconds of rank 0, initial solve included:

| Part | 1 node | 8 nodes | Speedup |
| --- | ---: | ---: | ---: |
| Solve | 159.9 | 51.6 | 3.1 |
| Cells | 99.3 | 17.7 | 5.6 |
| Operators | 65.6 | 16.3 | 4.0 |
| Rates and updates | 30.9 | 10.6 | 2.9 |
| Sweeps | 8.7 | 4.4 | 2.0 |

The solve takes the largest share on eight nodes and gains only a factor of 3.1, so it limits the scaling on this mesh.

### The larger mesh on fewer nodes

Written on 29 December 2026 before the runs. The build `33365ec2v3` runs the first interval with `reuse` on 128³ cells with four ranks per node on 2 and 4 nodes. The
checkpoints must be those of the 128³ runs on 8 nodes, byte for byte. The time has no limit. One node is left out: eight times the 13.3 GB that rank 0 needs with 64³
cells, for each of four ranks, is about 425 GB, and a node has 385 GB. By the same estimate two nodes need about 268 GB each.

**The larger mesh scales better.** From two nodes to eight it becomes 2.47 times faster, against 2.11 times with 64³ cells. Both checkpoints are those of the runs on 8
nodes, byte for byte, with 17,087 iterations in each run ([values](layouts.tsv)).

| Eight steps, 4 ranks per node | 2 nodes | 4 nodes | 8 nodes | 2 to 8 nodes |
| --- | ---: | ---: | ---: | ---: |
| 128³ cells, seconds | 1,901.5 | 1,180.3 | 769.6 | 2.47 |
| 64³ cells, seconds | 190.7 | 123.0 | 90.4 | 2.11 |
| 128³ cells, largest printed memory of rank 0, GB | 59.1 | 35.7 | 23.3 | |

Seconds of rank 0 with 128³ cells, initial solve included:

| Part | 2 nodes | 4 nodes | 8 nodes | Speedup |
| --- | ---: | ---: | ---: | ---: |
| Solve | 1,247.1 | 798.9 | 510.9 | 2.4 |
| Cells | 441.9 | 242.2 | 142.3 | 3.1 |
| Operators | 301.6 | 175.8 | 116.1 | 2.6 |
| Rates and updates | 160.6 | 108.2 | 79.7 | 2.0 |
| Sweeps | 53.1 | 41.7 | 36.4 | 1.5 |

Perfect scaling would be 4 times. The solve takes the most time at every size. The sweeps and the rates gain least.
