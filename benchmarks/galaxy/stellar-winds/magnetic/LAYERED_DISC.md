# Symmetric layers for the isolated barred disc

**Frame zero only, registered 27 December 2026 before running this sample.**
The local study at `7cb92fb5:benchmarks/galaxy/stellar-winds/magnetic/LAYERS.md`
found four spacings that passed on all three layouts. The largest uses
100 × 100 × 5 pc. Its perturbed peak was 0.099096 μG and its vector error
was 8.49%. That experiment used uniform fluid and a small patch. Whole-disc
counts and magnetic errors on the new geometry are unknown.

## Input and scope

Start from the [original fivefold sample](../FIVEFOLD.md) with
`Galaxy::barred()`, key 2, 750,000 halo particles, 125,000 bulge stars,
400,000 disc stars and 100,000 gas tuples. Before any placement, call

```rust
galaxy_sim::models::layered_barred_disc(&mut matter)?;
```

The [function](../../../../crates/galaxy-sim/src/models/layered.rs) returns
`Result<(), GradedError>`. Supply a fresh isolated sample in its centred
xy chart. It checks positive sample length, the original equal masses,
heat and metallicity, and finite gas coordinates and velocities. The
caller owns the seed and identity of the input. The only write replaces
`matter.gas` after the entire new vector succeeds. Bodies, their order,
the scalar metal fraction and even the loose `around` points stay intact.
Only after the sample checks below may a separate experiment call
[`assemble_graded`](GRADED.md) with 500 kpc, density 10⁻⁹ and specific
heat 2.1 × 10⁴ in code units. That call ignores the loose points.

Use exactly the same gas and collisionless inputs for both feedback modes.
Keep the compact vertical potential with R = 9 kpc, H = 125 pc and
0.1 μG toroidal peak. No new seed, potential, production default, star
formation target or support limit is selected here.

## Column quadrature

Use binary64, kpc, km/s and 10¹⁰ solar masses. The model parameters come
from [models.rs](../../../../crates/galaxy-sim/src/models.rs). Write
M = 0.5, D = 3, q = 0.995, J = 9.4 and define

```text
F(r) = 1 - (1 + r/D) exp(-r/D)
Sigma(r) = M exp(-r/D) / (2 pi D²)
M(<r) = M F(r) / q      for 0 <= r <= E, F(E) = q
```

1. In the first quadrant take x and y at the half steps of the 0.1 kpc
   Cartesian lattice. Retain all centres at r ≤ J. Reflect into all four
   quadrants. This gives a 400 pc radial buffer around the seed. Use
   positive midpoint weights 0.1² Σ(r), normalized together to M F(J)/q.
   This approximates the exponential within each square. The circle cuts
   the lattice by centre and the normalization corrects the total inside J.
2. Use 28 annuli from J to E (about 22.3 kpc). The edges are
   J + (E − J)(1.1ᵏ − 1)/(1.1²⁸ − 1), k = 0…28. For each width w and
   midpoint r, take N = 8 round(2πr/(8w)) uniformly spaced sector
   centres. Each column gets [M(<outer) − M(<inner)]/N. This integrates
   the annulus exactly in the continuum model. The first annulus is
   about 96 pc wide. The radial pitch then grows by 10% per ring.
   Centred sectors and the square grid do not share an exact seam.
3. At each column radius keep the original gas scale height
   h = clamp(12²/[π G Σ_total(r)], 0.02, 0.9), with Σ_total using
   5.5 in place of M. Set T = max(h atanh(q), 0.140). Retain the
   original vertical quantile wherever it includes the three extra
   layers on each side of the 125 pc seed. Only the thin inner columns
   (roughly r < 4.4 kpc) extend to 140 pc. If Q = tanh(T/h), the
   fraction of column mass newly placed beyond the original cut is
   (Q − q)/Q < 0.005. Its integral over the disc is below 0.0025
   code mass. The preflight reports the actual redistributed mass.
4. In the core use 28 positive centres (k + ½) × 0.005, k = 0…27,
   and their negatives. Outside J, in annulus k = 1…28, begin with
   b = min(0.005 × 1.35ᵏ, 0.6w) and ceil(0.140/b) equal positive
   bins. After the uniform part multiply the bin width by 1.25 each
   time, capped at 0.1 in the core or w in the annulus. Retain nominal
   midpoints strictly below T. End the last retained bin at T, even
   when a short remainder would give another partial bin. This avoids
   a pair of sites arbitrarily close to one another at the cut.
5. For a column of mass C, give the site in the positive interval [a,b]
   mass C [tanh(b/h) − tanh(a/h)]/(2Q), with identical mass at −z.
   The sampler differences logistic tail probabilities for precision.
   The intervals telescope to C on both sides together. These weights
   describe the input columns. A subsequent unweighted Voronoi build
   can change cell volumes, pressure and the sampled density profile.

The velocity is (−y,x,0) times sqrt(max(0, Galaxy::circular(r) − 12²r/D))/r.
Use the same pressure correction at every height. For each first-quadrant
column traverse positive bins by increasing z. For each bin visit z then
−z, within that y then −y, and emit each tuple immediately followed by its
antipode with opposite velocity. Core x then y indices increase, y fastest.
In the annuli increase k then the sector index in the first octant and
emit each first-quadrant column followed by its xy swap.

| Predicted ledger | Value or identity |
| --- | --- |
| Gas mass, metal fraction, metal mass | 0.5, 0.01, 0.005 |
| Specific internal energy, total internal energy | 12²/(2/3) = 216, 108 |
| Total linear momentum | Exactly zero in adjacent pair order |
| Angular momentum | Lz = Σ C r vφ > 0, transverse components cancel by reflection |
| Kinetic energy | Σ C vφ²/2 |

The discrete kinetic energy and Lz need not equal their old finite-sample
values. Log both pairs. Preserve the rotation sense and use γ = 5/3 at
assembly. The mean cell mass changes and the new gas masses span a range.
The legacy target and automatic splitting or merging need separate review.

## Counts and atmosphere cost before building

The following integer sums fix the counts independently of a run.
Let S contain pairs of positive odd integers i,j < 188 with
i² + j² < 188². The Cartesian column count is 4 |S| and the fine slab
count is 224 |S|, about 1.55 million sites by area. For one column let
n be the number of nominal positive midpoints strictly below T under the
width rule above. The full disc count is

```text
8 sum_{(i,j) in S} n(hypot(i,j)/20) + 2 sum_{k=1..28} N_k n(r_k)
```

Expect roughly two million disc sites. The sampler counts the bins in
the compact column plan before allocating the tuple array or evaluating
speeds. Reject above **3,000,000 disc sites** or on allocation failure.
At most 192 MB of 64-byte tuples are requested, excluding the input,
column plan and all later mesh storage. No partial sample escapes.

A regular interior site has twelve same-column neighbours within 30 pc,
so the [graded atmosphere](GRADED.md) starts with 0.55 d₁₂ = 16.5 pc.
The last such fine site on the upper side is at 107.5 pc. At 160 pc
directly above it the cone gives 25.95 pc. Halfway between columns the
horizontal distance raises that estimate. These are individual cone
values, not a lower bound on the envelope. Growing the vertical steps
outside the buffer, then both pitches in the annuli, avoids imposing
a 16.5 pc anchor on the entire flared surface.

For a cost illustration, a two-sided layer of projected area A with
pitch s = b + 0.18 z above its inner edge and number density η/s³
contributes approximately η A/(0.18 b²) sites before saturation.
At A = πJ², b = 0.028 kpc and η = 0.5 this gives about 0.98 million
before disk clearance removes proposals. The assumed η corresponds to
about 26% occupancy by spheres of radius s/2. For example, with pitch
28 pc a continuous array of vertical lines at 100 pc separation would
exclude about π(1.15 × 28/100)² of each horizontal square where the
lines continue. Exclusion increases with pitch. The central columns
end earlier, the protected height tapers outside 9 kpc, and the outer
disc and distant box add cost. This estimate has little margin. Keep the
existing 999,999 atmosphere and 8,000,000 proposal-cube limits. Either
failure stops the trial. Do not remove gas, trim supports or retry with
a changed pitch under this registration.

## Separate controls and preflight

Require the same reviewed source, toolchain and build preflight first.
On REANA submit each ready control concurrently in its own workflow.
Use one CPU, one Rayon and harness thread, serial native libraries and
4 GiB per control. Each command must select exactly one passing test.
Use the release build for the large sample. The preflight never calls
assembly, the atmosphere generator, a Voronoi constructor or a field fit.

```sh
cargo test --locked -p galaxy-sim --lib -- --exact models::layered::tests::inner_buffer_has_twenty_eight_positive_slabs --test-threads=1
cargo test --locked -p galaxy-sim --lib -- --exact models::layered::tests::fractional_edge_does_not_create_a_sliver --test-threads=1
cargo test --locked -p galaxy-sim --lib -- --exact models::layered::tests::exact_cost_or_rejection_before_sampling --test-threads=1
cargo test --locked -p galaxy-sim --test layered -- --exact invalid_start_does_not_change_any_population --test-threads=1
```

After these controls, run the explicitly ignored whole-sample preflight
alone, with one CPU, one thread and 4 GiB. Keep its full output.

```sh
cargo test --locked --release -p galaxy-sim --test layered -- --ignored --exact whole_sample_preflight --nocapture --test-threads=1
```

The [preflight](../../../../crates/galaxy-sim/tests/layered.rs) checks
the original component counts and budgets, compares bitwise encodings
of all ordered body fields by SHA-256, compares the loose sites and
metal fraction by bits, and records the new gas SHA-256. Encode integers
and binary64 values little-endian. Body fields are id (u64), kind (u8
in declaration order), mass, position, velocity, metals and birth time.
Gas fields are position, velocity, mass and specific heat.

Independently enumerate integer square centres, solve the radial survival
equation, sum ring widths and integrate each bin by tanh. Demand exact
counts, exact core z levels, all coordinates within 2 × 10⁻¹² kpc and
positive masses within both 2 × 10⁻¹² of column mass and 2 × 10⁻⁹
relative per bin. Require relative column closure below 2 × 10⁻¹².
Check speed to 10⁻⁹ km/s, |x·v| below 10⁻¹⁰ kpc km/s, zero vertical
speed, positive spin and equal antipodal weights. Require exact specific
heat, exact paired momentum and absolute total errors below 10⁻¹² in
mass, 10⁻¹⁴ in metal mass and 2 × 10⁻¹⁰ in heat.

A passing sample only permits a later geometry check. Require the
graded controls separately. Atmospheric sites can still enter gaps
between columns outside the protected region, and their cells or fitted
stencils can reach into the seed. Test every real owner, the column
transition, diameter, pressure, atmospheric clearance and leakage,
both divergence diagnostics and all original magnetic limits. Retain
the failures on the old meshes. The local patches and this quadrature
cannot qualify an evolution, replace the matched hydro comparisons or
establish stability under differential rotation.

## Measured sample

The [independent review](LAYERED_REVIEW.md) covers the sample source
`6d2f1768`. The [build preflight](layered/preflight.sh), four individual
controls and release sample ran on REANA at the integrated revision
`28fb1e2e2783698c55f4b44badb8f0fabc93a4e1`.
All six workflows finished successfully. The first request to create the
whole-sample workflow failed before creation. After confirming absence
twice, a fresh submission ran as `oc3-laywhole28fb1e2-sample.1`. Its
[full record](layered/sample.json) includes the four test receipts,
preflight, binary pins and original and replacement budgets.
The release test executable SHA-256 is
`f357d89f5d7f591a224c895fe5a9fdd3f9dd4318467fd28b9c22710f5e8976ab`.

<!-- replay: python3 layered_report.py -->

The revised disc has 2,181,464 sites in 35,272 columns, including 1,555,008 sites in the fine layers.
The 5,940 extended columns put 0.1882% of the gas beyond the original vertical cut.

| Quantity | Original | Layered | Relative change |
|:---|---:|---:|---:|
| Kinetic energy | 8743.824389 | 8743.711497 | -0.00129% |
| Angular momentum about z | 575.084832 | 575.193057 | +0.01882% |

Kinetic energy is in 10¹⁰ solar masses times (km/s)², angular momentum
in 10¹⁰ solar masses times kpc km/s. The column extension above is a
continuum integral. It includes a redistribution of mass within each
extended column. The revised totals are 5 × 10⁹ solar masses of gas and
5 × 10⁷ solar masses of metals. The specific heat is unchanged. The
paired linear momentum sums to zero. The test verifies all 1,275,000
ordered body records by digest before and after the operation. The
review's caution about pooling symmetric column masses applies. The
sample passes only the quadrature and initial population checks.
The [atmosphere site budget](REDESIGN.md) is a separate measurement.
