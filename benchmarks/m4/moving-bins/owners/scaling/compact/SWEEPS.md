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
