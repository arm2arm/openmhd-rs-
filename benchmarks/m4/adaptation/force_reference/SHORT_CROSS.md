# Resolved Gaussian short interaction between gas and points

[Direct product quadrature](TREEPM_SHORT.md) · [Long operator](TREEPM_LONG.md)

## Plan before measurements

On the eight unit cubes the finest [direct sum](TREEPM_SHORT.md)
missed the gas acceleration by 33.5% and the cross energy by 25.2%.
Evaluate only the gas–particle short interaction using the boundary of
each constant-density Voronoi volume. This is a fixed-geometry
experiment in binary64 comoving units at scale factor one, with no
gas evolution or EOS. Use the same length 2 periodic cube, 32³ CIC
split, G = 1.3, ε = 0.01 and cutoff c = 0.75. Keep the point and gas
self terms separate. In particular this experiment cannot resolve
the earlier 44.8% gas self error.

For each particle image write r = |x − p| and let K(r) denote the
same shifted spline minus Gaussian potential per unit G and pair
mass, zero outside c. Integrate over a cell of volume V. With outward
normal n write h = (x − p)·n and M(r) = ∫₀ʳ s²K(s) ds. The volume
averages per unit G and source mass are

* acceleration of the gas, −∮ K(r) n dA / V
* potential, ∮ h M(r)/r³ dA / V.

Both follow from the divergence theorem. The second uses the field
(x − p) M(r)/r³. The quotient has finite limit K(0)/3. M stays at
M(c) beyond the cutoff, so even faces outside the ball contribute
to the energy. Include every periodic image whose support can meet
the cell. Accumulate one pair force with opposite signs.

Project the particle onto each face plane and integrate signed
triangles between this projection and the oriented edges. Split at
the spline joins, Gaussian length scales and cutoff. Use eight-point
Gauss–Legendre panels, including local subdivision near the closest
point on each edge. Compare the base rule with one further bisection
of the panels. The two levels measure sensitivity to quadrature.

## Required controls

1. Reuse the independent normalized shell integration for the eight
   periodic unit cubes meeting a unit point at the origin. Require
   maximum absolute gas component error and absolute cross energy
   error below 2e−9 at both levels. Record all values and work.
2. Require the total reaction on uniform gas and the point to vanish
   and the point potential to match the uniform cube integral to 2e−9.
   Include a single periodic cell with a source at the center, on a
   face, an edge and a vertex. Include coincident particles with
   different IDs. Check uniform density on a jittered partition.
3. On eight irregular unequal-mass cells compare a common translation
   across seams and two quadrature levels within 2e−9 in acceleration,
   mass derivatives and energy. Require net force and each separate
   mass-weighted potential sum to close within 2e−11. Difference the
   energy in point position and in each species' mass with centered
   steps of 1e−6 and require errors below 2e−7.
4. Reject stale or incompatible maps, invalid inputs, duplicate point
   IDs, overflow and exhausted budgets. Check the exact budget, one
   fewer, and an unchanged retry. With no points all cross terms
   must vanish. Retain the original direct controls and failures.

Record failed attempts before changing any implementation. Keep the
clock, refinement, long force and integration defaults unchanged.

## Interface and boundary rule

On the matching `ParticleMesh::treepm_volume_long` map use
`VolumeCic::short_cross(geometry, masses, particles, gravity, refinement, max_evaluations)`.
The `ShortCross` result contains the acceleration of each species
from the other, both mass derivatives, the cross energy counted
once and the number of Gauss nodes used. Each separate sum of mass
times potential equals the full cross energy. For a comparison with
`direct_short`, replace `from_particles.gas`, `from_gas.particles`
and `gas_particle`. Adding the two short results in full would count
the cross interaction twice. The direct potentials already contain
its old contribution.

A cell in the generator chart lies within the bisectors to the
generator's own periodic images. As c < L/2, test the nearest point
image and its 26 immediate neighbors against the cell bounds. For
each retained image take an oriented edge from a to b relative to p.
Use the triangle signed area factor n·(a × b). This works with the
projection outside the face as the exterior contributions cancel.

For the projected ray to a point on the edge let q be the in-plane
displacement, d = |h|, R = √(d² + |q|²), Δ = |q|²/(R+d).
Set s = d + tΔ for 0 ≤ t ≤ 1 and compute A and B by integrating
(1−t)sK(s) and tsK(s), respectively. After integrating the linear
triangle Jacobian, the two edge integrands before the area factor
are

* potential on the face for force, (A+B)/(R+d)
* normal flux for energy, [sign(h) M(d) + hΔA] / [R(R+d)].

The latter follows by integrating M(s)/s² by parts. At R = 0 the
limits are K(0)/2 and zero. The normalized form avoids subtracting
nearly equal radial primitives. M(d) uses the same radial rule
through min(d,c). Limit edge panel length to half the larger of
the local radius and the first radial knot. The quadrature budget
bounds the combined input count and separately the sum of radial
and edge node counts. The serial search still visits every cell
and particle pair. A failed call publishes no partial arrays.

## Measurements on nnewl2, 20 December 2026 UTC

The [protocol](https://github.com/arm2arm/openmhd-rs-/blob/6a5324ffeabd8f294a757eb94237727edcd96aba/benchmarks/m4/adaptation/force_reference/SHORT_CROSS.md)
preceded the implementation at `9f65711f`. Compile preflight 7584
and the five targeted release tests in 7595 passed. The test
harness took 0.30 s with eight workers across tests. The
[records](short_cross.json) include the source and Git tree, log
digests, numerical output and measurements including compilation.

Compare the same shell integral as the [original experiment](TREEPM_SHORT.md).
At a face, sum the cells in each half of the box. At an edge, sum
each quarter. At a corner, keep each octant separately. The table
gives maximum absolute force component differences and absolute
total cross energy differences. Each cell has mass one.

| Contact | Refinement | Nodes | Force difference | Energy difference |
| --- | ---: | ---: | ---: | ---: |
| Face | 0 | 174,640 | 8.221e−13 | 1.305e−15 |
| Face | 1 | 674,912 | 8.208e−13 | 9.159e−16 |
| Edge | 0 | 132,608 | 4.113e−13 | 1.360e−15 |
| Edge | 1 | 517,120 | 4.104e−13 | 8.327e−16 |
| Corner | 0 | 45,888 | 2.056e−13 | 1.443e−15 |
| Corner | 1 | 177,792 | 2.052e−13 | 8.327e−16 |

The prior depth-2 corner errors were 0.068066 and 0.036078. The
uniform-density single-cell and irregular eight-cell controls both
had maximum point acceleration or potential discrepancy 1.42e−15.
The latter used 1,316,848 nodes for five particles, including two
coincident images with different IDs. On the unequal-mass irregular
mesh a common translation changed any output field or energy by
at most 7.22e−16. Refining from 509,736 to 1,935,952 nodes changed
them by at most 2.50e−16. The largest of three position and two mass
derivative discrepancies was 6.74e−12. Net force and both energy
checks passed. The one-cell corner needed 45,888 nodes, rejected a
limit of 45,887 and repeated exactly at its original budget.

Job 7606 passed formatting, strict release Clippy, 68 cosmology
tests and 1,168 active workspace tests. Eleven workspace tests
were ignored by default. The separately selected direct-sum ladder
reproduced the original errors at all three depths. The staged
source was checked against the Git archive and used a private copy
of the dependency cache from the earlier short-force checks.

After measuring, job 7631 checked the archived contact records
against [closed shell moments](test_short_cross.py). Integrating
the two spline polynomials gives mean radius 31s/70 and second
moment 9s²/40 for spline radius s. The Gaussian moments stop at c.
This gives a force component magnitude of 0.20335718218150944
and total cross energy −0.14310026353072677. The corresponding
Simpson values differ by 2.0511e−13 and 7.77e−16. The reported
absolute differences lack signs, so the audit adds the reference
difference via the triangle inequality. Against the closed-form
binary64 values, the corner differences are at most 4.11e−13
and 2.23e−15. This comparison does not certify rounding bounds.
The audit also rejected a missing record and a changed error.

This establishes the registered static cross checks only. The gas
self term still needs a double volume integral. The original direct
sampling errors remain in the record. Translating a fixed cell has
a force derivative distinct from work during deformation, mass
exchange or refinement. No adaptive or production kick changed.

## Reproduction

Use the locked workspace with Rust 1.85.1. Reserve eight cores and
18 GiB for each Rust job, one job at a time. The last command needs
one core and 1 GiB. Keep the two JSON records beside the Python test.

```sh
export RUST_TEST_THREADS=8 CARGO_BUILD_JOBS=8 RAYON_NUM_THREADS=1
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cargo fmt --all -- --check
name=mesh::volume::tests::short
cargo test --release --locked -p cosmology --lib "${name}::cross" -- --nocapture
cargo clippy --release --locked -p cosmology --lib --tests --no-deps -- -D warnings
cargo test --release --locked -p cosmology --lib --no-fail-fast
cargo test --release --locked -p cosmology --lib "${name}::octant_sampling_ladder" -- --ignored --nocapture
cargo test --release --locked --workspace --no-fail-fast
cargo clippy --release --locked --workspace --all-targets --all-features --no-deps -- -D warnings
python3 -B benchmarks/m4/adaptation/force_reference/test_short_cross.py -v
```
