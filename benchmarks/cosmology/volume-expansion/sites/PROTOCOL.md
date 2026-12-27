# Which sampled gas forces follow the evolving volume?

Registered on 27 December 2026 UTC for C2. The [earlier replay
with edits](../../../m4/adaptation/volume/remap/sampling/RESULTS.md)
evaluated alternative gas assignments on fixed histories. The
[deformation study](../RESULTS.md) applied integrated gravity to
moving cells. This comparison now lets the sampled gas assignment
change the motion of both species. It also measures all candidate
forces on the very same integrated trajectories.

## Two live backgrounds

Reuse the [registered offset seed and units](../PROTOCOL.md)
in binary64. Keep the 27 zero-field γ = 5/3 gas cells, 27 particles,
unit periodic cube, G = 1, total mass 3/(8π) and gas fraction 0.16.
Follow the moving coordinate planes with zero Lloyd iterations for
four synchronized steps to a total supercomoving drift of 1/1024.
Use a = 1 and Einstein–de Sitter expansion from a = 1/4 to
(2 − 1/2048)⁻². For each keep the 30³ PM grid, Gaussian length
1.5 cells, cutoff eight Gaussian lengths and comoving spline
softening 0.005. Keep all existing clocks, hydro, conservation,
pressure, mass, work, face incidence, zero-field and restart checks.
The [original controls](../expanding.json) must replay first.

## Isolate the long-range sampling

Construct four tetrahedra on each of the six oriented quadrilateral
faces, using the generator, face centroid and consecutive vertices.
At level zero use the degree-two four-point rule on that tetrahedron.
The barycentric coordinates are permutations of (b+s,b,b,b) for
s = 1/√5 and b = (1−s)/4. At levels one and two subdivide each
tetrahedron into eight equal volumes once and twice, respectively.
The central octahedron splits along the segment joining midpoints
of edges AB and CD. Normalize site weights by the total fan volume
of the owner. Check positive volumes, quadrature mass and first moment.

For `fresh`, regenerate the rule from the actual geometry at each
kick. For `retained`, hold the initial offsets from each volume
centroid and the initial normalized weights. Translate those offsets
with the current centroid. Use current gas masses for both rules.
Each owner has one contiguous block of sites. Dark matter always
uses point CIC. Deposit both species together and return gas
accelerations by the transpose of the normalized site weights.

Keep the reciprocal short field, including the gas self integral
and fully opened particle pairs. At each opening and closing kick
compute a new volume map and form

    g_live = g_volume,depth0 + (g_sampled,long − g_volume,long).

Do this for **both** species. Never feed tetrahedral points to a
particle short-pair solver. The [earlier short quadrature](../../../m4/adaptation/force_reference/TREEPM_SHORT.md)
had large force errors. Only the two acceleration arrays are
replaced here. The reported potentials, binding, face work and
expansion account use the integrated volume law on the current
state, including its original point diagonal subtraction. The
resulting defect is a diagnostic against that reference energy.
It is not the time derivative of a sampled binding energy.

For the `integrated` control apply the original force. Evaluate
all six sampled choices on each of its eight kick states without
changing that trajectory. Recover the previous integrated gas,
particle and state measurements to 10⁻¹¹ absolute ignoring
cross-build hashes. Report the maximum difference and changed
scalar count. Each of the six live runs uses one choice throughout.
Recompute the original short forces with depth one on every kick
state, including on each diverged live trajectory. Compare the
chosen accelerations with that refined total. Report the effect
of sampling separately from the effect of changing the trajectory.

## Decisions

* Require maximum vector acceleration and absolute binding
  differences between the depth-zero and depth-one integrated
  references at most 2 × 10⁻⁹ at every kick. Check net force on
  every alternative and integrated |U − Σ mΦ/2| to 2 × 10⁻¹¹.
  Require GCL within 10⁻¹² and species mass, combined momentum,
  mass reconstruction and mechanical kick work within 10⁻¹⁰.
  The cumulative energy identity must close to 10⁻¹¹. Retain the
  actual signed defects. No energy compensation is applied.
* For each species record the maximum vector norm, ordinary RMS
  and mass-weighted RMS acceleration error by permanent ID. At
  each owner sum Kᵢ ‖δgᵢ‖ over both kicks of all four steps. Report
  the maximum of these accumulated bounds. These are bounds on
  force increments at the measured states. They cannot bound the
  subsequent nonlinear divergence of trajectories.
* On every integrated trajectory kick require the **fresh**
  mass-weighted RMS error to fall from four to 32 to 256 points
  per tetrahedron, for both species. Retain all fresh and retained
  reversals. Keep this sampling decision separate from arithmetic
  integrity. The comparison sets no physical accuracy threshold
  for collapse and no release of larger calculations.
* Require exact midpoint checkpoint round-trip and exact repeated
  second-half records and final bytes. Supply the immutable policy
  and depth explicitly at restart. Recreate the initial fan from
  the named initial state in a new sampler. Require the site IDs,
  owners, masses, normalized weights and positions to reproduce
  the same per-kick SHA-256 digest. The restored fluid and particles
  alone do not specify the quadrature rule.
* Cap gas sites at 165,888 before allocation. Levels zero, one and
  two use 2,592, 20,736 and 165,888 sites. Cap the per-rule array
  payload at 64 MiB. Count the gas offsets and weights and each
  carrier's particle record, eight CIC node–weight pairs and
  acceleration, including the live particles. Report Linux peak
  RSS separately for each workflow. It also covers geometry, FFTs,
  integral reference work, buffers, multiple rules in the integrated
  control and allocator effects. Keep the 1,000,000-node volume
  limit and 500,000,000 charged short evaluations per field.

## Execution

Use one locked offline Linux release with LTO off and 16 codegen
units. Require formatting, strict Clippy, each volume-expansion
example test as `./solver TEST --exact --nocapture`, and every
method of Sites with review.py, compare_sites.py and
test_compare_sites.py staged flat. Run the tests on REANA first.
Run all cases within each stage concurrently in separate workflows,
one CPU, one Rayon and OpenMP/BLAS thread and 2 GiB for Rust or
1 GiB for Python. The two backgrounds already have independent
integrated controls, so both new groups can run concurrently.
For REGIME = static and expanding and LEVEL = 0, 1, 2 use

```sh
python3 -B test_compare_sites.py Sites.test_NAME -v
timeout 900 ./solver sites REGIME integrated 0
timeout 900 ./solver sites REGIME fresh LEVEL
timeout 900 ./solver sites REGIME retained LEVEL
```

Archive all receipts and compressed outputs. Replay the two groups
with `python3 -B compare_sites.py rows --through expanding`. Retain
any failure. The moving product planes do not allow split and merge.
An edit comparison needs its own synchronized fixture.
