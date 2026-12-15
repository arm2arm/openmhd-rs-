# Distributed finite-time swept volumes

Registration on 15 December 2026 UTC for #10 and #14. Exercise the
[periodic swept-volume specification](../../../../../../docs/galaxy/MESH_3D_SPEC.md)
on the same periodic unit cube, integer windings and Peano–Hilbert cut
as the [instantaneous comparison](MOTION.md). Use binary64 and dimensionless
code units. Cover its 12 layouts plus the irregular 16³ mesh at 16 × 1,
16 × 2 and 32 × 1 ranks and workers. A single process uses one node. Each
other layout uses two nodes and one physical core per Rayon worker.

## Dynamics and controls

For side length n in cells, use dt = 1/n and add (1, −1/2, 0) to every
mesh velocity. For irregular sites use the unboosted generator field
from the motion comparison before adding this translation. For Cartesian
sites, each component adds 1/16 below index floor(n/2) and −1/16 otherwise.
Use indices (y,z,x) on the 4³ shear and (x,y,z) on the other products.
The initial complete control supplies the shared endpoint fixture using
the existing lifted periodic drift. Each layout rebuilds the two patches
at fixed ownership. The local solve sees the owned rates and incident
polygons, including winding-specific image faces.

Measure the Euler and Heun ledgers separately. Compare against
`SharedSweeps3` on complete meshes from the same geometry builder. Require
identical ordering, area weights and raw flux bits. Check the compatibility
bound of 128 machine epsilons times the summed volume and flux scale before
pinning the smallest ID. Check positive-weight connectivity and include the
pinned cell in the maximum relative volume residual, limited to 1e−12.
Report the raw residual, maximum face correction and grounded condition
estimate. Keep parallel images distinct and require zero self-exchange.

For the corrected exchange test, supply (−raw, ((i mod 31)−15)/(1024 N),
2 raw) at zero-based canonical face ordinal i, with N = n³. The two
uniform densities are 1 and −2. The variable density is the generator
counter modulo 127 divided by 128, and its provisional value is one
minus that density. This tests single-writer transport and arithmetic
means with different endpoint inputs. Check uniform extensive updates
against the observed volumes to 1.01e−12 relative to the larger endpoint
magnitude, including final floating addition. No gas EOS, Riemann solve,
gravity or induction update is involved.

For at most 128 sites, require bitwise agreement of face corrections.
At every size bound absolute discrepancies in corrections, exchanges
and increments by 1e−12 mean cell volumes and relative condition differences
by 1e−10. Report every nonidentical correction on its writer. Require
the same summed counts, extrema and exact state fingerprints on repeated
layouts of each mesh. Fingerprints XOR SHA-256 of each indexed owner
increment and each indexed producer's raw volume, weight, correction and
corrected fluxes. Compare each component independently with the serial
control before this cross-layout check. Require both disappearing and
appearing faces on irregular meshes at 8³ and 16³.

Reject a changed velocity at only one producer, an invalid timestep,
a missing face at its writer and a nonfinite owned density. Repeat the
valid path after these collective errors, including with idle ranks.

This is a finite endpoint comparison. It cannot certify contacts that
appear and disappear inside one interval. Full integration still needs the
physical exchange controller, distributed site discovery, state, rollback
and restart, then matched scaling checks. Solver defaults remain unchanged.

## Algorithm

[LocalSweeps3](../../../../../../crates/moving-mesh/src/three_d/sweeps/local.rs)
checks the cut, ID order, trajectory and generation. It integrates only
the union of incident faces. An absent endpoint contributes zero.
The connected periodic graph uses the lowest ID as its anchor. Small
graphs retain only owned rows of the reference factorization and stream
pivots. Above 128 cells, a preconditioned conjugate-gradient solve shares
the serial iteration and convergence checks. A second solve with unit
right hand side estimates the infinity-norm condition number. The
partitioned matrix exchanges scalar neighbor values on a reused sparse
route. Dot products reduce fixed signed integer bins holding the rounded
products. One final nearest-even rounding removes partition-dependent
summation order. The serial solver retains its compensated sums.

The canonical left owner computes each correction and each physical
exchange once. Cut faces use a sealed peer frame bound to the mesh pair,
step, stage, ordered image keys and local quadrature. The second owner
applies the opposite sign. Cells accumulate in face-key order. There is
no global assembly of the matrix, the geometry or the conserved fields in
this operator. The input site search and ownership vector are still global.
This first implementation favors reproducibility. The small pivot broadcasts,
connectivity checks and collective residual tests need profiling.

## Results on nnewl2

All 15 layouts passed both stages. Each listed mesh gave the same fingerprints
and extrema on every layout tested. All corrections agreed bit for bit with
the complete reference on these inputs. The largest measured differences in
exchanges, increments and condition estimates were zero. Integer-bin sums
and serial compensated sums need not coincide for arbitrary inputs.

The table reports canonical keys across the two endpoints, and maximum
relative cell volume defects after correction. The last column gives the
largest Heun face correction divided by the smaller adjacent endpoint volume.

| Mesh | Union | Born | Lost | Euler defect | Heun defect | Heun correction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| product 1³ | 3 | 0 | 0 | 0 | 0 | 0 |
| irregular 2³ | 71 | 12 | 9 | 1.403e-16 | 1.814e-16 | 2.933e-4 |
| product 4³ | 316 | 124 | 0 | 1.298e-15 | 1.242e-15 | 1.181e-4 |
| irregular 8³ | 4,826 | 754 | 806 | 1.890e-15 | 1.224e-15 | 2.940e-3 |
| product 16³ | 12,288 | 0 | 0 | 2.082e-15 | 2.637e-16 | 4.938e-5 |
| irregular 16³ | 38,626 | 5,882 | 6,450 | 6.502e-15 | 2.352e-15 | 4.950e-3 |

On irregular 16³ the raw Euler and Heun defects were 7.040e−2 and 2.052e−2.
The respective graph condition estimates were 12,388 and 12,447. Maximum
uniform-state errors were 6.544e−15 and 2.358e−15 or less. This is a closure
test on one finite drift. The correction size motivates a separate
time-refinement study before physical adoption.

### Independent geometry comparison

Keep the original failed checks. Job 4370 expected identical raw bits from
the Cartesian product and all-pairs clippers and found a one-bit difference
on 6³. Job 4371 tested whether only the area differed. The normal speed
also differed on 3³ and 6³. In these separable flows the analytic speed is
the normal component of the two generators' mean velocity. A rounded
polygon centroid off the bisector leaves a small extra term. Job 4372
independently recovered that term from the negative incidence and checked
the product speed against the analytic value. On 6³, 717 raw Euler and
Heun entries differed between builders. Relative area differences were at
most 3.930e−16 and absolute normal speed differences at most 2.082e−17.
The maximum difference in corrected swept volume was 2.957e−16 of a mean
cell volume. The 3³ bound was 4.488e−16. Both checks are retained in
[the Rust suite](../../../../../../crates/moving-mesh/tests/local_sweeps3.rs).
The 6³ independent clip runs under the large-geometry feature. The
same-builder comparison still requires identical raw flux and weight bits.

## Reproduction

Build [owner-geometry](../../../../../../apps/openmhd-mpi/examples/owner-geometry.rs)
at `8fe4c3ee1ced69dc244b9f89c272728432f2422f` with the [existing build instructions](SUPPORTED.md#reproduction).
Append `sweeps` to the positional arguments. Use the [Slurm driver](sweep.sh)
and [collector](sweep.py) at `6b30ad4d59054945dfcb1b0779e9ad3f3204ee7c` with the
[prior archive](../../../../../../tests/reference/m3_local_motion/a32ee4bb32/matrix.json)
as `previous.json`. Build 4372 passed 87 targeted tests and strict MPI
example Clippy. Five existing range-loop warnings remained in library Clippy.
Jobs 4382–4396 ran the comparisons. Job 4398 independently reread the rank
outputs and checked their [combined matrix](../../../../../../tests/reference/m3_local_sweeps/8fe4c3ee1c/matrix.json).
Replay the matrix and rejection controls with

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_sweep.py -v
```
