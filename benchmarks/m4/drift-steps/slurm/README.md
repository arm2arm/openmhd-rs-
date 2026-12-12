# Rank-owned 3D Drift face sweeps (#10, #12)

## Scope and preconditions

Use the synchronized, fixed-metric Drift controls only. Keep the
[serial control definitions](../README.md), 8³ cells, four equal
steps and both rest frames. Require the independent 28-case C03
recovery and the 8³ global and equal-clock checks. Use a single
binary for the native serial reference and the MPI mode. Job 1693
used two executables with matching dependencies, and the checkpoint
reader correctly rejected their different executable fingerprints.
The combined driver preserves this validation and dispatches serial
commands before initializing MPI.
Record the source, compiler, MPI environment and executable digests.
Each node uses 48 physical CPUs, with one CPU per MPI rank or
twelve per rank for the hybrid restart. BLAS and OpenMP use one.
The runner checks disjoint CPU masks before accepting a result.

## Algorithm and limitations

After the first serial step, all ranks read the same native C03
checkpoint. Each reconstructs the cached starting rates. For each
additional Heun step, assign both new face sweeps to the rank owning
the lower persistent cell ID on each face. Weight a cell by its count
of assigned faces, at least one, in a three-dimensional Peano–Hilbert
ordering. Each face producer returns one lossless binary64 record.
Check index, source rank, width and inventory, then scatter in canonical
order with opposite signs at the two incidences. Preserve donor solves
and reconstruction fallbacks. Each rank advances all cells, including
the vector potential and both screened solves. Compare the candidate
states on all ranks before commit and the full checkpoint before output.

This implementation replicates mesh, cells, projection and reconstruction.
It exchanges full face arrays. Each rank's team parallelizes its owned
face solves. MPI runs on the calling thread. The test measures agreement
and work coverage. It cannot establish distributed memory scaling, mixed
time bins, topology changes or a general moving geometry.

## Registered comparisons

Run both vortex and blast, each fixed and rigid-rest. Record native
serial checkpoints after steps one, two and four. Resume step one
on 96 ranks through step four. Separately run step two on 96 ranks
and resume it on eight ranks with twelve threads each through step four.
Require identical checkpoint bytes at each comparison, a positive
density and pressure in both stages, true residual ≤ 10⁻⁹, GCL residual
and sweep correction ≤ 10⁻¹², exactly two sweeps of 1,536 faces per
advanced step and nonempty work on every rank. Fail on the first
mismatch. Check message rejection and rollback in the Rust regression
with a deliberately reordered second sweep.

Use the [Newton staging environment](../../../cosmology/planar-gas/slurm/README.md)
with the offline registry, `ohpc.sh` and `affinity.py`. Put this source at
`face-source/` with the full Git revision in `face-revision`. Run
`sbatch --partition=pilot face-build.sh`, then submit `face-check.sh`
after a successful build and the preconditions above. The Python
driver launches only one two-node step at a time inside the allocation.

## Two-node result, 12 December

[Slurm 1695, revision eb279628a2](../../../../tests/reference/m4_drift/eb279628a2/face-1695.json.gz)
reproduced the serial checkpoint bytes in all four cases, both directly
on 96 ranks and after a restart on 8 ranks × 12 threads. The launcher
warned about the change in CPUs per task. The measured masks covered
96 distinct cores in every layout. With 96 ranks, each rank produced
28–38 records in two sweeps per step. With 8 ranks the range was
382–388. The maximum measured projection residual was 2.06 × 10⁻¹⁴.
The serial first step and the short synchronized continuations limit
what this result establishes. These runs measure reproducibility.
