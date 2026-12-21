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
| D. Real MPI at 64³ and 128³ | not run yet |
| E. 256³ step | not run yet |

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
This pattern is only mildly clustered. The choice must be checked again on
an evolved box. The default stays at 8.

## Limits

- The list of cells is copied to every rank: about 130 bytes for each cell,
  with 2048 particles or fewer per cell in large runs.
- All particles drift, and all trees are rebuilt, at every finest substep.
- A pair of two cells is evaluated twice, once for each cell.
- FFT slabs allow at most one rank per mesh plane.
- Dark matter only. Gas, the energy balance and the comparison of power
  spectra and halos with a reference code are separate gates.
