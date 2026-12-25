# Distributed long-range gravity

20 December 2026 UTC · [TreePM](README.md) · [Interlaced moving gas](../../m4/adaptation/force_reference/INTERLACE.md)

## Protocol before measurements

Exercise the actual periodic long force in the hybrid TreePM calculation.
Keep the existing reciprocal short tree, Gaussian split, TSC window, force
normalization, zero mode and Nyquist rule. Distribute the PM source and
target rows in contiguous ranges of the input catalogue. Preserve serial
scatter and gather order and both x, y, z transform orders. Keep the
reference solver and rank-zero output format available.

1. Require bitwise equality of every long acceleration against the serial
   implementation on odd and even grids. Include ordinary CIC, compensated
   Gaussian CIC and TSC, periodic seams, a moving gas fixture with volume
   CIC, and a compensated pair of interlaced particle lattices.
2. On two nodes include uneven work, idle ranks, multiple workers, bad
   input on only one rank, and damaged peer data. No invalid case may
   return a field on any rank. Require exact recovery on an immediate retry.
3. Count nodes held in each slab orientation, local source and requested
   field nodes, FFT lines, communication and elapsed time. Each orientation
   must sum to exactly N³ cells. There must be 12 N² one-dimensional
   transforms including the three inverse fields. Report memory for the
   full process separately from logical grid counts.
4. After the small tests, compare the existing 16³ and 64³ TreePM
   particle fixtures at a fixed rank count against the original MPI path.
   Keep the same process layout within each pair. Require identical binary
   output including the reduced short field, potential and total force.
   Report slowdowns. Keep particle storage in the tree, geometry storage,
   trajectory and convergence checks distinct.

The static cosmological fixture uses comoving length 50 Mpc/h, G = 1,
binary64, periodic boundaries, quadrupole opening 0.3 and spline softening
0.02 in box length units. The force mesh has twice the particle side.
The gas control uses a periodic unit cube, G = 1 and binary64 volume
weights. A force comparison alone cannot establish full cosmological
evolution or qualify the remaining M3 geometry and M4 energy gates.

## Two-node measurements on 20 December 2026

[Run records](../../../tests/reference/c1_treepm/f9bbcfd6ff/slabs.json.gz) · [Reader](slurm/test_slab_archive.py) · [Force reduction](slurm/slab_report.py)

Revision `f9bbcfd6ff` splits deposits by z, transposes to y for the
spectral solve, then sends each inverse component to x owners for
interpolation. The interlaced method places conjugate y planes on the
same rank. Each owner receives contributions in the serial order.
Across the four ranks each phase of the 128³ calculation held 524,288
grid nodes per rank. These counts exclude communication buffers, source
weights, the replicated tree catalogue and the output writer.

All twelve force controls matched their serial values bit for bit
on each of five layouts. The single-node runs used 1 × 1 and 3 × 1
MPI ranks × workers. Two nodes used 4 × 1, 3 × 2 and 9 × 1. This covers
odd and even grids, two moving gas meshes, rank cuts with no input
and interlaced particle weights. Every multi-rank run rejected two
invalid inputs and eight damaged exchanges, then reproduced the field
on all eight retries.

The TreePM runs used two nodes with four ranks and one worker per rank.
Within each eight-iteration allocation, iterations 1, 2, 4 and 7 used
slabs, counting from zero. The other four used the original rank-zero
PM solve. The binary force files were identical within each allocation.
The PM column gives the median time measured on rank zero, including
the slab gather for output. Each step time is the median of the four
iteration maxima over ranks through the final barrier. Bytes received
sum the PM transport counters over ranks for **one** slab iteration,
excluding the writer gather and tree reductions.

For each side we separately compared all seven binary64 values per
particle against the single-rank tree reference. The second table
reports relative L2 norms for the short acceleration, short potential
and total acceleration, then relative error in energy. The independent
serial tree and four-rank reductions can round differently.

<!-- replay: python3 tables.py slabs -->

| Particles | PM grid | Root PM (ms) | Slab PM (ms) | Root step (s) | Slab step (s) | Received (bytes) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 16³ | 32³ | 4.625 | 31.338 | 0.18868 | 0.21417 | 2,888,736 |
| 64³ | 128³ | 584.390 | 2067.145 | 18.24196 | 20.98484 | 172,171,392 |

<!-- replay: python3 tables.py differences -->

| Particles | Short force | Potential | Total force | Energy |
| --- | ---: | ---: | ---: | ---: |
| 16³ | 1.4210e-15 | 1.0382e-15 | 5.4833e-16 | 1.8363e-13 |
| 64³ | 2.8356e-15 | 1.4128e-15 | 1.6380e-16 | 7.3758e-12 |

Maximum rank RSS at 64³ in separate runs was 386,916 KiB with the root PM and 372,704 KiB with slabs.
The largest process used 3.67% less memory in these two isolated runs.
This single comparison cannot establish a memory scaling law. Median
whole-step time increased 13.5% at 16³ and 15.0% at 64³ in the paired
runs. The first two 64³ steps took over 36 seconds each, and other work
on the nodes was uncontrolled. The four grid transposes and sample
exchanges warrant profiling. The original force path remains available.

The nnewl2 jobs were 7083–7087 (force controls), 7088–7090 (16³),
7091–7092 and 7095 (64³), and 7093–7094 (isolated RSS). Job 7148
replayed the stored data and seven negative tests. The archive retains
the application records, CPU placements as node-local indices, binary
digests and reductions. The offline checks verify the reductions'
identities, reported bounds and measurements. Recomputing relative
field norms requires regenerating the native dumps.

## Reproduction

Run the offline review from the repository root with Python 3.9 or later.

```sh
d=benchmarks/cosmology/treepm/slurm
python3 -B "$d/test_slab_archive.py" -v
python3 -B "$d/test_slab_archive.py" --tables
```

With MPI configured, build the release examples on the same platform.
Use a fresh output directory for each force run. Give each rank as
many physical cores as it has worker threads.

```sh
cargo build --release --locked --manifest-path apps/openmhd-mpi/Cargo.toml \
    --example pm-slabs --example treepm-mpi
bin="$PWD/apps/openmhd-mpi/target/release/examples"
mpiexec -n 3 "$bin/pm-slabs" 2
out=$(mktemp -d)
(cd "$out" && mpiexec -n 4 "$bin/treepm-mpi" 16 slab-paired --repeat 8)
```

For the recorded Slurm protocol, run [slab_job.py](slurm/slab_job.py)
in a shared working directory as the batch command, once per allocation.
It uses `srun --mpi=pmix_v4`. Supply the executable and its arguments,
for example `python3 -B "$driver" "$bin/treepm-mpi" 16 reference` with
one rank and `python3 -B "$driver" "$bin/treepm-mpi" 16 slab-paired --repeat 8`
with two ranks per node. Set `driver` to the absolute script path.
Run `python3 -B "$review" 16 "$first" "$second"` there with `review`
set to the absolute path of `slab_report.py` and the two job numbers
in reference and paired order. Repeat for 64 only after 16 passes.
The `distributed` and `slabs` modes without repeats measure separate
process peaks at fixed layout.
