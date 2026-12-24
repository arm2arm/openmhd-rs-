# Rank-owned TreePM

[Protocol](PROTOCOL.md) · [TreePM method](../../../../docs/C1_TREEPM.md) ·
[Earlier replicated version](../README.md)

`DistributedTreePm` divides the particles among MPI ranks along a
Peano–Hilbert curve. Each rank stores its own particles, builds its own
octree and imports only the neighbouring cells inside the short-range
cutoff. The FFT slabs supply the long-range force. Rank boundaries follow
the measured interaction cost of the last step.

The older `treepm-mpi` and `cosmology-box-mpi` programs are unchanged.

## Status

| Check | State |
| --- | --- |
| A. Same pairs and force as the serial tree | passed on in-process ranks |
| B. Same bits on 1–8 ranks and 1–4 workers | passed on in-process ranks |
| C. Same block and shared trajectory as the serial solver | passed on in-process ranks |
| D. Real MPI at 64³ and 128³ | passed on two clusters: every layout gives the same file |
| E. 256³ and 512³ steps | same file on every layout tried; an average rank still waits 100 s of a 697 s step at 512³ on four nodes |

"Same file" holds within one cluster. Between the two machine types the
positions agree exactly. About 1.1% of the momenta differ, by at most
2.4e-16 of the RMS momentum.

## Speed on the clusters

Single observations. Machine A has 24-core processors, machine B has 48
cores per node. Layouts are ranks × threads. Tables of this kind come from
`speedup.py`.

### Clustered 128³ box, z = 7.0 to 6.46

This repeats one segment of the running 128³ dark matter run: 14 steps with
four occupied time bins, from its saved state.

| Solver | Cores | Wall time | Speed | Speed per core |
| --- | --- | ---: | ---: | ---: |
| earlier solver | 24, machine A | 2,880.9 s | 1× | 1× |
| rank-owned, 8 widths | 96, two nodes of B | 165.0 s | 17.5× | 4.4× |
| rank-owned, 6 widths | 96, two nodes of B | 107.3 s | 26.8× | 6.7× |

The two rows of cores are different machines, so the last column is only
indicative. At 8 widths the settings are those of the earlier solver. The
bins and pair counts match, positions differ by at most 7.2e-16 of the box
and momenta by 4.1e-15 RMS and 1.0e-12 at most. At 6 widths positions differ
by 7.8e-10 of the box RMS and 6.9e-8 at most, momenta by 9.5e-7 RMS and
7.9e-5 at most, and one particle ends in another time bin.

### One 128³ step at z = 63, 6 widths

| Machine | Layout | Step | Speed |
| --- | --- | ---: | ---: |
| A | 1×1 | 92.3 s | 1.0× |
| A | 2×1 | 51.4 s | 1.8× |
| A | 4×1 | 27.9 s | 3.3× |
| A | 8×1 | 14.7 s | 6.3× |
| B, one node | 48×1 | 3.44 s | |
| B, two nodes | 96×1 | 1.68 s | 2.0× one node |

The machine B one-node row predates the parallel mesh packing, which
changed 96×1 only from 1.70 to 1.68 s.

Packing, checking and adding the mesh messages in parallel helps runs with
many threads per rank. The step fell from 7.41 to 4.27 s for 1×48 and from
5.30 to 2.12 s for 4×24. One rank per core remains fastest.

### One 256³ step, 512³ mesh, 6 widths, three time bins

| Layout on B | Step | Speed | Peak per rank |
| --- | ---: | ---: | ---: |
| 48×1, one node | 145.6 s | 1.0× | 879 MiB |
| 8×6, one node | 132.7 s | 1.1× | 3,473 MiB |
| 16×6, two nodes | 80.0 s | 1.8× | 2,294 MiB |
| 96×1, two nodes | 81.9 s | 1.8× | 636 MiB |

At 96 ranks the busiest rank has 1.33 times the mean interaction cost, and
an average rank waits for 31 s of the 82 s. The next section reduces this.

### Load balance at 256³

The first layout charged each cell its counted pairs. The counts agreed
between ranks to 1%, but measured walk times differed by about 25%, because
processors and memory do not run at one speed. Ranks now scale the count by
their own measured pace, limited to 0.5–2 and used only when a mean walk takes
longer than 50 ms. `TreePmBalance::Counted` turns the measurement off, so that
boundaries repeat from run to run. Positions and momenta do not depend on this
choice. Three
steps on 96 ranks and 2 nodes, same final file for both:

| Step | Counted pairs | Measured pace | Gain |
| ---: | ---: | ---: | ---: |
| 1 | 82.0 s | 79.6 s | 1.03× |
| 2 | 83.2 s | 75.6 s | 1.10× |
| 3 | 84.4 s | 75.5 s | 1.12× |

The first step has no earlier measurement, so its difference is noise.
In steps 2 and 3 the mean wait fell from about 22 s to 14 s per step.

### Boundaries for each kind of substep

A step with several time bins has many substeps, and all ranks meet after each
one. Equal work per step does not help if the fast particles sit on a few
ranks. The particles are divided anew at every drift, so the boundaries now
follow the work of the last walk of the same kind
([registered comparison](PROTOCOL.md#amendment-23-december-2026-boundaries-for-each-kind-of-substep)).
The old and new program ran one after the other on the same nodes, 48 ranks
each. `Wait` is the time an average rank waits in one step.

<!-- replay: python3 substeps.py substeps -->

| Particles | Nodes | Step before | after | Speed | Wait before | after | Peak before | after | Final file |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 128³ | 1 | 15.8 s | 14.7 s | 1.08× | 2.0 s | 0.7 s | 196 MiB | 193 MiB | same |
| 256³ | 1 | 226.5 s | 195.6 s | 1.16× | 44.7 s | 15.4 s | 924 MiB | 869 MiB | same |
| 256³ | 2 | 134.8 s | 108.0 s | 1.25× | 36.9 s | 10.4 s | 675 MiB | 670 MiB | same |
| 256³ | 4 | 76.9 s | 63.0 s | 1.22× | 25.2 s | 11.7 s | 512 MiB | 466 MiB | same |
| 512³ | 4 | 915.1 s | 696.8 s | 1.31× | 324.3 s | 99.6 s | 2442 MiB | 2269 MiB | same |

Forces do not depend on the boundaries, so the final files are identical. The
price is traffic: at the last change of boundaries in a 256³ step, about 65% of
the particles go to another rank on one node, 79% on two and about 90% on
four. The step times
include this. Each layout ran once. The rows are in `substeps/`.

### Smaller cells

Smaller cells were tried earlier and did not help. They import fewer particles
but build more trees. One step on 96 ranks:

| Particles per cell, at most | Cells | Largest import | Step |
| ---: | ---: | ---: | ---: |
| 2048 | 31,620 | 753,945 | 73.3 s |
| 512 | 120,394 | 464,006 | 75.5 s |
| 128 | 482,014 | 312,837 | 86.6 s |

The limit stays at 2048. The cell size changes the trees, so the three final
files are not identical. Their difference was not measured.

## Cost on one process

One laptop process with 8 workers, 64³ particles from `lattice.py`, 128³
mesh, θ = 0.3, one coarse step with two occupied time bins. These are single
observations, and the times include the first force.

| Solver | Whole run |
| --- | ---: |
| `cosmology-box`, 144 tree lanes, CSV output | 8.7 s |
| `treepm-box`, 8 widths | 4.0 s |

Final positions differ by at most 1.8e-17 of the box and momenta by 2.5e-16
of the largest momentum. That comparison used the error function directly.
The tabulated pair law introduced afterwards is checked to 1e-14 of the
unscreened force.

## Short-range cutoff

The default cuts the short force at 8 Gaussian widths, which is 12 mesh
cells. `with_short_cutoff` makes it smaller. Errors of the total force are
relative to 8 widths with every node opened, on the same 64³ pattern:

| Widths | θ | Exact pairs | RMS / mean force | 99% | 99.9% |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 0.3 | 1.41e8 | 1.44e-4 | 3.4e-4 | 1.2e-3 |
| 7 | 0.3 | 1.02e8 | 1.40e-4 | 3.2e-4 | 1.1e-3 |
| 6 | 0.3 | 7.01e7 | 1.32e-4 | 2.9e-4 | 1.1e-3 |
| 5.5 | 0.3 | 5.70e7 | 1.29e-4 | 3.6e-4 | 1.0e-3 |
| 5 | 0.3 | 4.55e7 | 2.18e-4 | 1.0e-3 | 2.2e-3 |
| 4.5 | 0.3 | 3.55e7 | 7.07e-4 | 3.4e-3 | 7.4e-3 |
| 6 | 0.5 | 6.88e7 | 2.13e-3 | 5.7e-3 | 1.6e-2 |

At 6 widths the opening angle still sets the error, with half the pairs.
This pattern is only mildly clustered. The segment above is the first check
on an evolved box. The default stays at 8.

## Limits

- The list of cells is copied to every rank: about 130 bytes for each cell,
  with 2048 particles or fewer per cell in large runs.
- All particles drift, and all trees are rebuilt, at every finest substep.
- A pair of two cells is evaluated twice, once for each cell.
- The 256³ run used the lattice pattern, not cosmological initial conditions.
- FFT slabs allow at most one rank per mesh plane.
- Dark matter only. Gas, the energy balance and the comparison of power
  spectra and halos with a reference code are separate gates.
