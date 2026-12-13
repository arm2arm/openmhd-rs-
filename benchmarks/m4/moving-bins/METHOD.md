# Moving cells and individual hydro steps

This is a periodic, three-dimensional total-energy implementation. It uses
the existing shared-face curl of the cell-centred vector potential, the mean
field, the cleaning scalar and the screened induction correction. All
scientific values are binary64 in the simulation's code units. The moving
midpoint and face quadrature below are project choices. The M1 and C03
acceptances keep their original geometries, executables and parameter sets.

## One accepted window

1. [Select the trajectory](../../../crates/mhd-vector-pot/src/moving3/fluid_motion.rs)
   at a synchronized gas state. `MeshMotion3::Prescribed` keeps the supplied
   velocity. `Fluid` starts with each cell's primitive velocity, predicts
   all positions, rebuilds the Voronoi mesh and applies the requested
   [Lloyd corrections](../../../crates/moving-mesh/src/three_d/lloyd.rs).
   The optional cap bounds the norm of the difference from the original
   velocity by a fraction of the local adiabatic sound speed.
   `Planes` is a symmetry control on a Cartesian product. It uses a
   volume-weighted normal velocity per coordinate plane and a component
   cap of the chosen fraction times the minimum sound speed divided by √3.
2. Restage the CFL rates for the actual trajectory. Choose dyadic cell
   bins from the cell limits with the existing 7/8 scheduling reserve,
   the user ceilings and the 2:1 neighbour constraint. There are four
   levels. For a common bin, refresh the prediction for the actual step
   length and use the synchronized Heun update. For mixed bins,
   [certify the full path](../../../crates/mhd-vector-pot/src/moving3.rs)
   before starting. Noncrossing plane paths have a separable proof.
   General deformation uses the kinetic index to certify unchanged
   vertex supports over the whole interval. A successful endpoint
   tessellation alone cannot establish that property.
3. At each half-step of the fastest bin, materialize positions and
   periodic winding from the original lifted generators and one frozen
   velocity per owner. Validate the new geometry, face keys, orientation,
   owner order and stencil continuity. Reconstruct the common-time
   state from committed cells, pending integrals and partial face
   intervals. Recover the magnetic field on the actual mesh and use the
   actual volumes for density, pressure, the bulk velocity and closure.
4. Sample each face at the midpoint of the faster neighbouring interval
   and post its single integrated exchange with opposite signs. The
   plane-constrained control samples every face on the finest clock to
   keep opposite pressure forces synchronized across a transverse bin
   boundary. Each cell consumes its register only when due. Gas, vector
   potential and cleaning state are committed together for that cell.
   A projection at a common midpoint updates rates only for cells at
   their own midpoint. The checks include deferred integrals. A closed
   window requires every cursor to reach the final tick, with no pending
   exchange left.
5. [Publish the private result](../../../crates/mhd-vector-pot/src/moving3/local_steps/moving.rs)
   only on synchronization. An integration error drops the whole window.
   The caller can change the cap at the restored parent. No local
   interval is silently shortened across a topology change. The
   separate `advance_reviewed_event` entry point plans event witnesses
   from the same gas state and motion rule. It requires the existing
   three refinement branches, their pair and sweep gates, the cell
   ceilings and an independent review callback before committing.
   This entry point stays synchronous. The separate
   [local event solver](../topology-clocks/README.md) retains balances
   by persistent cell ID during the transition. No register is carried
   onto a newly born face.

## Geometric conservation

For a face oriented from left to right, the existing solver supplies
an ALE rate R at its sample. The moving integrator accumulates the
oriented area vector S by trapezoidal integration over common ticks and
the volume W by summing the [corrected shared sweeps](../../../crates/moving-mesh/src/three_d/sweeps.rs).
Let a and w be the sampled area vector and outward volume rate. For a
face interval of duration h its left-to-right gas transfer is

```text
I = h R + sum_k (S_k - h a_k) Fbar_k - (W - h w) Ubar
```

Ubar is the arithmetic mean of the two neighboring gas states per
volume at the sample. Fbar is the mean of their physical ideal-MHD
flux tensors in the laboratory frame. The solver uses permeability
one, total pressure P + |B|²/2 and the energy flux
(E + P + |B|²/2) v − (v · B) B. The correction replaces the sampled
geometric measures. It does not replace the Riemann flux.
The [same calculation](../../../crates/mhd-vector-pot/src/moving3/local_steps/metric.rs)
applies to a partial interval in the common-time predictor, without
clearing the accumulated measures. In a uniform state the physical
area contributions cancel on each closed polyhedron and the net
volume transfer changes its integrated state in proportion to its volume.
A correction to W alone would leave a spurious force on rotating faces.

## Restart, MPI and source terms

The moving file holds the original native parent, metadata, clock and
motion choices, owner ceilings and an exact witness of the deferred
ledger, samples and geometric integrals. Recovery deterministically
replays at most 15 common ticks. It must reproduce the complete file
before another step can begin. Restart is tied to the executable
fingerprint. The layout and communicator may change. The stationary
and legacy checkpoint formats are unchanged.

`advance_with_distributed_faces` agrees on the digest of the complete
state before each tick. Each common-time sweep partitions the wrapped
centroids on the selected curve. A persistent low owner ID is charged
once for each incident face it produces. One rank computes the face
and all ranks consume ordered rows. Initial rates, motion prediction,
reconstruction, projection, geometry and cell states remain replicated.
The [two-node test](parallel.py) checks actual rank work, CPU binding
and bytes at the pending checkpoint and endpoint.

`advance_kdk` brackets a complete window with two body-force half kicks.
The callback receives the actual masses and mesh at each end. The
impulse changes momentum and kinetic energy at fixed mass, volume,
potential and cleaning state. Its integrated work is checked independently
using the mean velocity. A failed closing kick discards the entire
window. Gravity has one shared clock in this interface. The gas
subcycles between force evaluations. Checkpoint between complete
force windows. In a hydro-only run a checkpoint can also be taken
with outstanding face flux.

## Reproduction

The [registration](README.md) defines the cases and limits. On a
configured worker, build with the locked Rust workspace. Run each case
in its own workflow with the indicated thread count.

```sh
cargo build --locked --release -p mhd-vector-pot --features moving-mesh/large-geometry-budget --example moving-bins
cargo test --locked --release -p mhd-vector-pot --features moving-mesh/large-geometry-budget --lib moving3::local_steps::
cargo test --locked --release -p cosmology --features large-geometry-budget --example gas-blob -- --include-ignored
cargo build --locked --release -p cosmology --features large-geometry-budget --example gas-blob
target/release/examples/moving-bins wave mixed 8 0.0078125 8 rest 2
target/release/examples/moving-bins cfl auto 8 0.0625 1 rest 2
target/release/examples/moving-bins irregular mixed 4 0.000003814697265625 4 rest 8
target/release/examples/gas-blob moving-mixed
cargo test --locked --release -p mhd-vector-pot --features moving-mesh/large-geometry-budget --example m2c-planar-motion
cargo build --locked --release -p mhd-vector-pot --features moving-mesh/large-geometry-budget --example m2c-planar-motion
target/release/examples/m2c-planar-motion sod 64 lloyd-mixed 4
cargo test --locked --release -p mhd-vector-pot --test m2c_coupled event::mixed_clocks_bracket_a_reviewed_synchronous_interval -- --exact
```

For the MPI example, use the separate manifest under
[apps/openmhd-mpi](../../../apps/openmhd-mpi/Cargo.toml). The Newton
launcher expects the worker's existing compiler environment, a pinned
source archive, the [CPU binding logger](../../cosmology/planar-gas/slurm/affinity.py)
and `parallel.py` staged as `move-parallel.py`. All REANA reductions check
the original workflow receipts before export. The archive replay then
checks raw numerical hashes and recomputes the numerical verdict without
an account or a compiled executable. Use the
[offline replay instructions](RESULTS.md#build-history-and-replay)
to verify the exported data.
