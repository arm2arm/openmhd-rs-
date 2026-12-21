# Matched TreePM gravity across a conservative gas edit

## Registration before running

Use the [adaptive conservation checks](../../GRAVITY.md) on a
zero-duration split and rejoin. The [Gaussian PM](../../force_reference/TREEPM_LONG.md),
[gas–gas](../../force_reference/SHORT_GAS.md), [gas–point](../../force_reference/SHORT_CROSS.md)
and [point pair](../../../../../docs/C1_TREEPM.md) terms must all
use the same instantaneous masses, positions and split. Subtract
only the PM particle diagonal and its mass derivative. Sum the
three short terms once each. Keep the old product-rule errors.

Use the binary64 periodic cube of length 2 at scale factor one,
G = 1.3, 32³ CIC, spline softening 0.01, exact point pairs and base
short quadrature. Initialize eight unit gas cubes at rest, density
and pressure one, γ = 5/3, zero vector potential and cleaning scalar,
and mean B = (1/8, −1/16, 1/4). Use three distinct particles.

| Mass | Position | Specific canonical momentum |
| ---: | --- | --- |
| 0.1 | (1.94, 0.50, 1.80) | (0.25, 0, −0.125) |
| 0.2 | (0.01, 0.47, 1.83) | (0, 0.125, 0.25) |
| 0.3 | (0.61, 1.34, 1.68) | (−0.5, 0.25, 0) |

Use the synchronized `AdaptiveSteps3::adapt_mass_coupled` transaction.
Limit the edit to one insertion with threshold 0.95. At a cubic
vertex the new cell is the octahedron Σ|xᵢ| ≤ 3/4. It has volume
9/16, with 9/128 transferred from each of eight donors. Remove just
that cell with threshold 0.7. Require the exact original inventory
after rejoining and compare the five conserved gas components per
original owner. If the moving MHD stencil cannot represent the eight
cells, stop and retain the failure before considering a separate
geometry-only exercise.

* Preflight the two edits and a failed gravity preparation. Require
  byte-identical gas checkpoint on rejection, including the allocator.
  Reject stale maps, invalid inputs, repeated particle IDs, overflow
  and exhausted limits. Check exact budget and one less. Difference
  the combined energy in a gas and a particle mass to 2e−7 with
  centered steps of 1e−5.
* At every stage require net force and half the mass-weighted
  potential identity within 2e−11. Require unchanged gas deposit
  per PM node, each binding component, particle acceleration and
  potential, and integrated gas reaction within 1e−10. Compare
  particle fields to the point-only Gaussian solve plus the uniform
  gas potential. Use the independent shell integral for the gas
  short binding and cross term. Compare gas fields by owner after
  rejoining. Individual gas accelerations can change on the split.
* Require zero elapsed time, exactly unchanged particles and zero
  kick work. Require positive pressure, mean field within 1e−9 and
  gas mass, momentum and energy conserved within 1e−10. Report
  signed total energy changes separately. No impulse, drift or
  thermal compensation is applied during the edit.
* Bound CIC candidates by 1,000,000 and short work by 500,000,000
  units per state. Run preflight and focused tests before the
  release pilot on nnewl2. Limit the pilot to 15 minutes. Keep
  one active job at a time with ≤5 cores and single-threaded inner
  libraries. Stop on failure. No evolving kick, deformation or
  collapse conclusion follows from this control.

## Interface and scope

Call `VolumeCic::treepm_reference(geometry, masses, particles, gravity,
refinement, max_evaluations)` on a fresh Gaussian `treepm_volume_long`
map. `VolumeTreePm` returns the two acceleration arrays and both
mass derivatives at fixed geometry. Use `energy()` for the combined scalar

```text
deposited − particle_diagonal + short_gas + short_cross + short_points.
```

The long energy calculation already subtracts each point's own
potential from its derivative. Use that result directly. The gas
self term and the full cross term enter both the energy and its
derivatives under their respective mass factors. The exact point
walk uses opening angle zero even when the mesh has a configured
tree approximation. The PM force comes from a spectral gradient
and gather. The mass derivative test does not check the position
derivative of this PM energy.

The short budget covers the combined input count, all 27 image
candidates per cell–particle pair, all possible distinct particle
pairs, and the two volume rules' charged work. The separate CIC
limit applies at map construction. Force grids are fixed in the
pilot. Only a fully evaluated companion can be published by the
remap callback. No new correction factors are fitted at the edit.

## Measurements on nnewl2, 20 December 2026 UTC

The [protocol](https://github.com/arm2arm/openmhd-rs-/blob/cc7f1459569fcd67b6f80b46ad965d4aab4b6811/benchmarks/m4/adaptation/volume/work/TREEPM_REMAP.md)
precedes the [recorded runs](treepm_remap.json). The draft check
7745 exercised a deliberately unaffordable companion before retrying
the same split. The checkpoint, including the allocator, survived
unchanged. Both edits had eight transfers with zero relative volume
residual and used the same child, namespace 42 and counter 0. The gas
owners used namespace 1 and particles 98.

At `45d6e18a` job 7748 repeated that check, passed strict cosmology
Clippy and passed all four focused controls. The gas and particle
mass derivative errors were 6.02e−12 and 3.91e−10. The one-cell
mixed snapshot repeated exactly with 2,499,211 work units and
rejected a limit of 2,499,210. The pilot in job 7749 ran in
14.18 seconds after compilation. The timed Cargo invocation used
33,024 KiB peak RSS.

| Quantity | Initial and rejoined | After split |
| --- | ---: | ---: |
| Gas cells | 8 | 9 |
| CIC candidates | 46,656 | 64,232 |
| Short work units | 6,764,490 | 40,801,415 |
| PM deposited | −0.5073362314580346 | −0.5073362314580375 |
| PM point diagonal | −0.41882618142238387 | −0.41882618142238387 |
| Gas short energy | −0.5724010541229086 | −0.5724010541229235 |
| Cross short energy | −0.08586015811843636 | −0.08586015811843638 |
| Point short energy | −0.1705683561757684 | −0.1705683561757684 |
| Combined binding | −0.9173396184527641 | −0.9173396184527819 |

The maximum absolute force residual was 3.07e−15. The largest
difference from half the mass-weighted potential sum was 1.46e−14.
The independent point-only comparison used the direct bucket force
and one active short pair across the seam. The uniform gas adds a
constant short potential from the independent shell integral. The
largest component or total binding error against these controls
was 2.33e−14. The particle potential and acceleration differences
were below 1.90e−14.

The split changed gas mass per PM node by at most 8.06e−18 and
particle acceleration by at most 1.90e−14. The integrated gas reaction
changed by at most 8.87e−15. Total gas energy, particle
kinetic energy and their momenta were unchanged. The change in their
energy plus binding was −1.7764e−14 on insertion and +1.7764e−14 on
removal. After rejoining every original owner recovered its integrated
gas state, mass derivative and acceleration exactly. Minimum pressure was
one and the mean field was unchanged. For the reconstructed field,
the independent cell least-squares divergence was zero. Both face
means and limited face values gave maximum absolute divergence
2.47e−17 at the nine-cell stage and zero on the eight cells.

Job 7750 passed formatting, strict release Clippy across all workspace
targets and features, 75 active cosmology tests and 1,175 active
workspace tests. Of the 16 ignored by default, the two new expensive
controls ran separately in 7748 and 7749. The original sampling ladder
also ran separately in 7750 and reproduced its previous errors.

In the records `MIXED_GAS` gives the cell count, five gas integrals,
minimum pressure, maximum mean-field error and three divergence maxima
in the order above. `MIXED_BINDING` gives count, both work counts, the
six energy entries in table order, net force and signed potential-sum
residual. `MIXED_CONTROL` gives count and maximum absolute errors in
binding entries and point fields. Each `MIXED_EDIT` gives the old and
new counts, then maximum absolute changes in gas integrals, node mass,
binding entries, gas reaction, particle potential and acceleration,
followed by the signed energy change. `MIXED_REJOIN` compares the gas
integrals per owner, potentials and accelerations to the original.

## Scope and replay

This tests the gravity of a fixed density during repartition.
Changing a cell's contents by mixing different donor densities can
change the force law's input. The test measures no kick, advection,
grid transport, hydro exchange or gravitational work along a trajectory.
It does not establish field continuity for a nonuniform remap or
long-term energy accuracy. The point particles retain their live
masses, positions and momenta at the common edit time.

Use Rust 1.85.1 and the locked workspace. Reserve five cores and
18 GiB for one job at a time. The staged Cargo commands used
`--offline` with preloaded dependencies. Both ignored controls are
run explicitly. Stop before the pilot if any focused check fails.

```sh
export RUST_TEST_THREADS=5 CARGO_BUILD_JOBS=5 RAYON_NUM_THREADS=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
cargo fmt --all -- --check
cargo check --release --locked -p cosmology --lib
cargo clippy --release --locked -p cosmology --lib --tests --no-deps -- -D warnings
name=mesh::volume::tests::short
cargo test --release --locked -p cosmology --lib -- \
    "${name}::coupled" mesh::volume::reference \
    --skip split_and_rejoin --nocapture --include-ignored
cargo test --release --locked -p cosmology --lib \
    "${name}::coupled::split_and_rejoin" -- --ignored --nocapture
cargo test --release --locked -p cosmology --lib
cargo test --release --locked -p cosmology --lib \
    "${name}::octant_sampling_ladder" -- --ignored --nocapture
cargo test --release --locked --workspace
cargo clippy --release --locked --workspace --all-targets --all-features --no-deps -- -D warnings
```
