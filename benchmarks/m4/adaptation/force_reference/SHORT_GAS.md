# Fixed-volume Gaussian short binding between gas cells

## Protocol before measurements

The [direct product rule](TREEPM_SHORT.md) still missed the uniform
gas binding by 44.8% at depth 2. The [point–cell rule](SHORT_CROSS.md)
covers only the cross term. Evaluate the double integral over constant
density polyhedra separately. Retain all previous results and controls.
Use binary64 comoving units at scale factor one, a periodic cube of
length 2, the 32³ split, G = 1.3, ε = 0.01 and cutoff c = 0.75. There
is no EOS, motion, remap or clock in this fixed-geometry experiment.

Let K(r) be the existing shifted short potential per unit G and pair
mass, r = |x−y|, x in cell A and y in B. Let M(r) = ∫₀ʳ s²K(s) ds and
choose J with J′ = M/r², J(∞) = 0. Since ΔJ = K, integrate once on
each volume. The pair integral is −∮∮ (n_A·n_B) J dA dB. The force on
A has the opposite sign and replaces J by ∇ₓJ. Keep the harmonic tail
of J on every face of a retained image. Reduce face pairs to edge
pairs using a common tangent and integrate by Gauss quadrature. Measure
the base rule and a refinement bisecting every edge panel.

Use one pair per distinct pair of cells, with one force and its
opposite, full pair energy and both mass derivatives. For a cell with
itself include the entire periodic potential and half the mass times
this potential in the energy. Its rigid translation has zero force.
Budget the search and quadrature before expensive integration. Keep
the calculation serial and the memory linear in the input geometry.

## Independent checks

For unit cubes the relative volume overlap inside the support is
1−|x| on an axis with equal centers, |x| on an axis with opposite
centers after summing periodic images. For q different factors |x|,
|y| or |z| the angular integrals are 4π, 2π, 8/3, 1 for q = 0…3.
Write B_q for this factor times G ∫₀ᶜ r^(q+2) K(r) dr. The radial
integral equals −∫₀ᶜ r^(q+1) D(r) dr / (q+3) for the enclosed spline
minus Gaussian mass D. Reuse the independent normalized shell rule.
The four periodic pair potentials by number of differing axes are

* B₀−3B₁+3B₂−B₃ for the same cell
* B₁−2B₂+B₃ for a face neighbor
* B₂−B₃ for an edge neighbor
* B₃ for the opposite corner.

Each differing axis halves the potential for a **single** positive
image. For a single neighbor at +x, differentiation of the overlap
gives force −(B₀−2B₁+B₂)/2 toward +x. The periodic pair forces on the
eight cubes all vanish by reflection, even at unequal masses.

1. Require absolute errors below 2e−6 at base and 2e−8 refined for
   each of the four image potentials and the nonzero neighbor force.
   Check the rigid displacement derivative by centered differences
   at step 1e−5 to 2e−6.
2. On the full eight-cube periodic problem require all forces, mass
   derivatives and energy against the overlap rule to the same
   tolerances. Include unequal masses. For uniform density one require
   energy 4B₀, and also check a single periodic cell at that density.
3. Check constant density on a non-cubic partition, unequal-mass
   forces, common translation across seams, refinement and the mass
   derivative. Require component differences below 2e−6, net force
   and energy closure below 2e−11.
4. Check stale or incompatible maps, bad masses and G, arithmetic
   overflow, exact work limits, one less and unchanged retry. Record
   work and any failed attempts. Run large integration checks separately
   in release mode. Preserve the earlier sampling ladder.

## Interface and boundary reduction

On the matching Gaussian `treepm_volume_long` map use
`VolumeCic::short_gas(geometry, masses, gravity, refinement, max_evaluations)`.
The `ShortGas` result gives accelerations, mass derivatives, total
gas binding energy and charged work. Replace only `from_gas.gas` and
`gas_self` in the direct short reference. When combining species add
the cross mass derivative from `short_cross` to this gas potential.
The direct result already includes its own estimates of both terms.

For each unordered cell pair consider the nearest generator image
and the 26 adjacent images. Local coordinates in each Voronoi cell
are bounded by ±L/2. Their difference lies in [−L,L], so every other
image lies at least L/2 away in one direction. Discard boxes separated
by at least c. This test includes images of the same cell. The pair
integrals below need the common prefactor G/(V_A V_B) before applying
the two masses.

For a face pair choose any common unit tangent t, with local x and y
measured from the midpoint of the two generators. Let d = x−y and
r = |d|. Write P′(r) = r J(r) with P(0) = 0. Translation in t of both
points leaves J unchanged, so

```text
J = t·(∇ₓ+∇ᵧ) [ (x+y)·t J / 2 ] .
```

Integrate each derivative by parts in its own face plane. On an edge
of A write (x+y)·t/2 as x·t−d·t/2. Its residual times J is t·∇ᵧP/2,
giving another in-plane boundary integral. The edge of B supplies the
other half. With m_A and m_B the outward unit conormals and a = m_A·t,
b = m_B·t, the resulting edge-pair integrand for ∫∫J is

```text
a (x·t) (−d·m_B) R_B + b (y·t) (d·m_A) R_A + ab P(r)
R_i = [P(r) − P(|h_i|)] / (r² − h_i²)
h_i = d·n_i .
```

Here R is the radial integral over the triangle from the normal
projection to the edge. For a rigid translation of A the derivatives
of x and y carry factors +1/2 and −1/2 with this moving origin.
Differentiate the same integrand on the same panels. The two
coefficients of d and h_i n_i in ∇R_i are (J(r)−2R_i)/(r²−h_i²)
and (2R_i−J(|h_i|))/(r²−h_i²). At normal incidence R → J/2 and both
coefficients tend to M/(4r³). Use these limits with the first
correction to R for squared transverse distances below 1e−8 r².
For r = 0 the gradient vanishes. The force on A multiplies the
derivative by n_A·n_B and the energy uses −n_A·n_B.

Use 16 Chebyshev extrema to interpolate sK(s) per radial interval,
including the spline joins and Gaussian knots. Integrate the resulting
polynomial for T = ∫ᵣᶜ sK(s) ds, M and N = ∫₀ʳ s³K(s) ds. K vanishes
above c. Then J = −T−M/r and P = −r²T/2−rM+N/2, continuous at zero.
Outside the cutoff M and N stay constant. The harmonic tail of J
cancels only after all faces are summed.

Bisect the longer edge until both panel lengths are bounded by 1.25
times the sum of the distance between their bounding boxes and twice
the first radial knot. Use eight Gauss–Legendre nodes per direction
per panel. Each refinement bisects each panel again in both directions.
A planning pass charges 256 radial sample slots, each cell edge with
its incidences, 27 image tests per unordered pair including the
diagonal, every candidate edge pair and all tensor quadrature nodes.
The count is deterministic. The integration pass repeats this search
without storing pairs. Reject arithmetic
overflow, unrepresentable subdivision and exhausted budgets without
publishing partial arrays.

## Initial failure and panel correction

The [protocol](https://github.com/arm2arm/openmhd-rs-/blob/5636ac16cb79a3b5833a4653c21e26f59dd43380/benchmarks/m4/adaptation/force_reference/SHORT_GAS.md)
preceded implementation. Job 7662 at `38c1ed82` passed six checks.
The three-cell uniform partition failed. Its maximum acceleration
was 1.7542248569e−5 against 2e−6 and the absolute binding difference
was 1.2010483e−6. The test stopped there, before the unequal-mass
checks. Both periodic cube levels and the nonzero image passed.

The original panel rule controlled r but overlooked the additional
lengths |h_A| and |h_B| in R. A slanted edge can cross the opposite
plane far from the opposing edge. In this case a long integration
interval can skip the rapid spline-scale variation of the primitive
on that plane. Also bisect the varying edge whenever the change in
its signed plane distance exceeds 1.25 times the sum of the minimum
absolute distance and twice the first knot. Keep the same shape,
budgets, levels, order and acceptance limits.

## Measurements on nnewl2, 20 December 2026 UTC

The [records](short_gas.json) include the initial failure, Git
revisions, log digests, work and floating-point outputs. One staging
transfer stopped before submission. A new copy passed compile
preflight 7655. The corrected calculation at `10e01e18` used the same
split and controls. The following absolute differences use the
normalized shell rule for each periodic cube pair.

| Masses | Refinement | Work | Energy | Energy error | Max potential error | Max acceleration |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Uniform | 0 | 6,354,316 | −0.572401054122909 | 4.66e−15 | 1.22e−15 | 6.03e−17 |
| Uniform | 1 | 25,219,468 | −0.572401054122911 | 7.11e−15 | 1.78e−15 | 3.55e−17 |
| Unequal | 0 | 6,354,316 | −0.106988823533020 | 1.14e−14 | 3.27e−14 | 3.87e−17 |
| Unequal | 1 | 25,219,468 | −0.106988823533033 | 1.61e−15 | 2.00e−15 | 1.32e−17 |

The uniform continuum target is about −0.572401054122907. The old
depth-2 sampling error was 0.2565162639612013. Small differences
between levels near floating-point precision do not establish an
asymptotic convergence rate. On a single volume-eight cell with mass
eight the energy was −0.5724010541229061. The call took 2,227,699
work units, rejected one fewer, rejected overflowing binding and
repeated exactly at its original budget.

The refined unit-mass force from the single +x image was
0.06182787594246673. Its centered energy derivative with respect to
the neighbor separation differed by 2.22e−13. This independent
nonzero check fixes the sign that the periodic reflection hides.

The non-cubic partition uses the first three sites of the jittered
eight-site fixture, amplitude 0.043. At unit density the additional
plane splits reduced the maximum acceleration to 1.18e−13 and the
absolute energy error to 4.95e−13. Work rose from 44,986,202 to
83,417,306. With masses 0.31, 0.61, 0.39 the maximum acceleration
was 5.881e−4.
A common shift by (2.25, −0.5, −1.25) changed any acceleration
component, potential or energy by at most 6.60e−17. The refined
calculation took 332,576,090 units and changed those quantities
by at most 5.76e−14. Differencing in the second mass with ±1e−5
gave a potential discrepancy of 3.22e−14. The mass-weighted
force and half-potential energy checks closed within 2e−11.
Job 7664 ran all seven checks, including three selected separately
from the ordinary suite, in 182.81 s after compilation.

The [independent audit](test_short_gas.py) integrates the two spline
polynomials directly. Its order-k radial moment at spline radius s is
384 (1−2^(−k−4)) s^k / [(k+3)(k+4)(k+5)(k+6)]. For the Gaussian
use the recurrence for ∫₀⁴ t^n exp(−t²) dt. This also supplies the
nonzero force on each differing axis for single edge and corner
images, −(B₁−B₂)/4 and −B₂/8, respectively.
The four closed moments B₀…B₃ are −0.1431002635307268,
−0.010123937438391812, −0.0008033632309662425 and
−0.00006798740470649986. Over all four images the maximum absolute
potential and force-component differences were 4.47e−14 and 1.12e−12
at base, then 2.78e−16 and 1.21e−14 refined. Slurm job 7715 passed
the gas and cross archive checks, two tests each, including rejection
of missing and changed records.

Job 7692 passed formatting, strict release Clippy for cosmology and
the full workspace, 72 active cosmology tests and 1,172 active
workspace tests. The workspace skipped 14 tests by default, including
the three large gas tests selected in 7664. The separately selected
direct ladder in 7692 reproduced the earlier errors at all three
depths. Both jobs used a private copy of the previous cross-force
build cache and checked their source trees against the staged archive.

## Scope

These measurements resolve the fixed-volume discrepancy on the
registered geometries. The analytic shell comparisons are binary64
cross-checks without certified rounding bounds. The plane and edge
panels depend on geometry, so a change of subdivision under motion
can also change the quadrature error. The rigid derivative excludes
deformation, density changes and transport. No particle term, long
force, remapping rule, timestep or default changed.

The serial reference enumerates all unordered cell pairs. Even three
irregular cells required hundreds of millions of integration nodes
at the finer level. That cost rules out treating this implementation
as a production short-force solver. It can supply static comparisons
for faster methods at the measured scales.

## Reproduction

Use Rust 1.85.1 with the locked workspace. Reserve five cores and
18 GiB for one Rust job at a time. Source archives cover the workspace
manifests, locked inputs and test fixtures used in the verification.
The two Python checks need one core and 1 GiB. Keep their pinned
JSON inputs beside the scripts.

```sh
export RUST_TEST_THREADS=5 CARGO_BUILD_JOBS=5 RAYON_NUM_THREADS=1
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cargo fmt --all -- --check
cargo check --release --locked -p cosmology --lib
cargo test --release --locked -p cosmology --lib -- \
    mesh::volume::tests::short::gas mesh::volume::short_gas \
    --nocapture --include-ignored
cargo clippy --release --locked -p cosmology --lib --tests --no-deps -- -D warnings
cargo test --release --locked -p cosmology --lib --no-fail-fast
cargo test --release --locked -p cosmology --lib \
    mesh::volume::tests::short::octant_sampling_ladder -- --ignored --nocapture
cargo test --release --locked --workspace --no-fail-fast
cargo clippy --release --locked --workspace --all-targets --all-features --no-deps -- -D warnings
python3 -B benchmarks/m4/adaptation/force_reference/test_short_cross.py -v
python3 -B benchmarks/m4/adaptation/force_reference/test_short_gas.py -v
```
