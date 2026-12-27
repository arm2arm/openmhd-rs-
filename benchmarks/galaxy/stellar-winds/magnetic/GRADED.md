# A graded atmosphere around a fixed gas disc

**Frame-zero proposal, 27 December 2026.** No new site count, mesh
measurement or scientific verdict is available. The [original fivefold
experiment](../FIVEFOLD.md) remains the hydro reference. Its all-owner
audit (`c6fbed19:benchmarks/galaxy/stellar-winds/magnetic/SUPPORT.md`)
found 180 atmospheric supports over 256 in each galaxy, with maximum
935. Of these, 76 had no nonzero potential in the stencil. The 100,000
disc owners reached at most 203. A different magnetic field cannot
repair those geometric failures.

## Interface and fixed inputs

Use the opt-in [assembly function](../../../../crates/galaxy-sim/src/models/graded.rs)
from the galaxy driver at the same point as [the old call](../../../../crates/galaxy-sim/examples/galaxy.rs).
It takes **one** `Matter` in the centred xy chart and returns
`Result<(Gas, Vec<Body>), models::GradedError>`. For either supplied disc,
record its length before moving it into the function.

```rust
let disc_count = galaxy.gas.len();
let (gas, bodies) = galaxy_sim::models::assemble_graded(galaxy, 500.0, 1e-9, 2.1e4)?;
let atmosphere_count = gas.len() - disc_count;
```

Use the original `Galaxy::barred()`, key 2, 750,000 halo particles,
125,000 bulge stars and 400,000 disc stars. First hold all 100,000
original disc gas tuples fixed to isolate the atmosphere change. In the
second geometry supply the separately registered revised gas tuples while
retaining exactly the same collisionless sample. The caller owns that
replacement, the stellar mass target, feedback settings and magnetic data.
Apply the same geometry to thermal and kinetic starts. Keep the requested
0.1 μG toroidal peak. This function never samples the field or resizes
the disc in response to its errors.

[Both assembly paths](../../../../crates/galaxy-sim/src/models.rs) add half
the box width to positions, preserve the order of the supplied bodies and
assign their usual sequential IDs. The first `disc_count` sites and cells
retain the input order. For mass m, velocity v, specific thermal energy u
and metal fraction Z, use momentum m v, energy m(u + |v|²/2) and tracers
[m Z, 0, 0, 0]. The legacy path still appends `Matter.around` and the
14³ scattered fill with key 99. Only the new path discards both.

The new points all become real, unweighted closed-box Voronoi generators.
As before, use binary64, γ = 5/3 and `Motion::Flow` at t = 0. Positions
are in kpc, velocities in km/s, masses in 10¹⁰ solar masses. Atmospheric
cells have zero momentum, four zero tracers, mass 10⁻⁹ V and energy
2.1 × 10⁴ times that mass. Thus the imposed density and specific thermal
energy are fixed. The total atmospheric mass depends on the atmospheric
volume. Changing the tessellation can also change disc volumes, centroids,
densities and pressures at fixed conserved contents. Recheck all of them.
The initial metal tracer distinguishes these two populations for a
positive disc metallicity. Preserve the prefix as an independent check.

## Geometry rule

Let W be the box width and pᵢ the translated disc sites. Let d₁₂,ᵢ be
the distance to the twelfth **other** real disc site. The initial sizing
lengths in kpc are

```text
cap = W / 16
a_i = min(cap, 0.55 d_12,i)
s(x) = min(cap, min_i [a_i + 0.18 |x - p_i|])
d(x) = min(1.15 cap, min_i |x - p_i|)
```

The neighbour statistic supplies a local scale without letting a single
close pair set the resolution. The minimum over all sites is continuous,
with |s(x) − s(y)| ≤ 0.18 |x − y|. The tree search uses the smallest
aᵢ in each node and distance to its bounding box as lower bounds. It may
skip a node only if neither minimum can improve. The same rule applies
above, below and radially outside the disc, all the way to the walls.
There is no coarse shell or second background population.

1. Traverse the cube depth first, children 0 through 7 with x, y, z as
   successive bits. Subdivide a cube of side L at centre x if L > 1.35 s(x).
   A whole cube of circumradius R can be excluded when
   d(x) + R < 1.15 [s(x) − 0.18 R]. This follows from the two distance
   bounds. Also skip cubes wholly inside the protected layer below.
2. Keep a central layer free of atmospheric generators. With r and z
   measured from the box centre in kpc, exclude
   |z| < min(W/32, 0.16 − 0.1 max(0, r − 9)). For a cube, test its
   largest |z| and largest r. This engineering choice leaves 35 pc
   beyond the 125 pc seed height inside 9 kpc at W = 500 kpc, then
   tapers to zero. It assumes an isolated, untilted disc. It cannot
   guarantee clearance of volume centroids or fitted field leakage.
3. In each remaining leaf use the existing SplitMix64 sequence
   (`models::Random`), independent key `0x6772616465640001`. Draw
   f = floor(8 U), then visit octants i XOR f for i = 0…7. For each
   axis with octant bit b add L(0.5 b + 0.4 U − 0.45) to the centre
   using a fresh U in [0,1). Reject protected points, d(x) < 1.15 s(x)
   and points closer than 0.3 s(x) to any wall.
4. Insert in proposal order, requiring distance at least
   [s(x) + s(y)]/2 to every earlier atmospheric point y. This continuous
   exclusion rule also applies across leaf boundaries. For a conflict
   with distance D, the slope bound gives D < s(x)/0.91 and a pitch
   ratio below 1.2. Therefore a search within ±1.2 s(x) on each axis at
   bin levels k−1, k, k+1 suffices, with k = floor(log₂(W/s(x))) and
   bin width W/2ᵏ. Query keys in fixed order. Hash iteration plays no
   role in site IDs. The temporary cubes and bins disappear before
   the actual Voronoi build.

These are proposal and spacing rules. Finite proposals do not establish
a covering radius, a bound on neighbouring Voronoi volumes or a maximum
two-ring count. No generator is moved by a relaxation pass. As a sizing
guide, a two-sided planar layer of area A with initial pitch b and
growth 0.18 would contribute approximately A(b⁻² − cap⁻²)/0.18 sites
before saturation if its number density were s⁻³. A box entirely at the
cap would give 16³. These are geometric scalings only. Very fine
replacement discs can exceed the budget.

Require at least 13 distinct, finite, in-box disc sites, positive finite
width, volume, density and thermal input, valid disc masses, velocities
and thermal energies, and Z in [0,1]. Reserve room in the u32 site
index for the atmosphere. Reject any aᵢ below W/2²⁰, more than 8,000,000
visited proposal cubes, an empty atmosphere or a millionth accepted
atmospheric site. Refuse mesh or nonpositive/nonfinite mass, volume or
thermal failures. A failure returns no partial galaxy. The site budget
is independent of the O1 limit. Never truncate supports, skip zero-field
cells or change the slope or spacing after observing a failure.

## Controls and decision at time zero

Require a matching compiled source and toolchain preflight first. On
REANA give each of the following controls its own workflow and submit
ready cases concurrently. Use the same build, one native library thread
and one test harness thread. Request one CPU and 4 GiB per control,
except two CPUs for the explicit thread comparison. Set
`RAYON_NUM_THREADS=1` for the default pool. The comparison builds
its own pools. Use the applicable command with `NAME` from the table
and require one selected and passing test per workflow.

```sh
cargo test --locked -p galaxy-sim --lib -- --exact NAME --test-threads=1
cargo test --locked -p galaxy-sim --test graded -- --exact NAME --test-threads=1
```

| Target | Exact test name |
| --- | --- |
| lib | `models::graded::tests::envelope_matches_an_exhaustive_search` |
| lib | `models::graded::tests::boundary_between_bin_sizes_does_not_hide_conflicts` |
| lib | `models::graded::tests::exhausting_the_site_budget_is_an_error` |
| graded | `old_and_graded_assembly_preserve_the_supplied_matter` |
| graded | `ignored_around_and_thread_count_do_not_change_the_mesh` |
| graded | `revised_disc_obeys_the_continuous_separation_rule` |
| graded | `complete_first_support_on_the_small_disc` |
| graded | `reject_invalid_or_unrepresentable_starts` |

The [integration controls](../../../../crates/galaxy-sim/tests/graded.rs)
use a synthetic 25-site disc and a changed aspect ratio. They check
the legacy fill count, positions, ordering, conserved states, volume
closure, thread parity, all-pairs spacing, complete first supports and
rejections. Retain the existing spatial, stage-zero and independent
Cartesian support controls as separate prerequisites.

After review, use an independent workflow for each ready geometry and
feedback prescription. Preserve the original snapshots. Archive the
input and output digests, including ordered bodies, disc tuples, final
sites, IDs and support counts. Require matching geometry and atmosphere
between modes. Record gas counts by population, volume closure, wall
incidence, diameter evidence, gradient inversions and neighbouring
ratios of V^(1/3) across the transition. Compare the legacy replay
with the sealed hydro samples separately. The existing
[`System::adapt`](../../../../crates/galaxy-sim/src/system.rs) may
remove low-mass cells or split large ones after the start. Recheck
the supports whenever the geometry changes.

Use the all-owner survey at
`4b18e752:crates/galaxy-sim/src/magnetic/resolution/support.rs`. For
every owner including the target, take the complete union through two
face rings, exclude walls and retain real centroids within 4 Vᵢ^(1/3).
A single count above 256 rejects the mesh. Keep the independent
opposite-wall, diameter ≤ 8h and gradient checks. Resolve ambiguous
diameter bounds before acceptance. Require the registered rank,
conditioning, wall, fit and adjoint evidence separately. Recheck the
fixed peak, analytic atmospheric clearance, reconstructed leakage,
pressure, curl and both divergence diagnostics on each new mesh.
The original disc resolution failure remains open. Fresh matched
hydrodynamic controls and all coupled MHD prerequisites still precede
any evolution.

## Atmosphere-only comparison

The first pair uses the original 100,000 disc cells, including their
velocities, masses, energies and tracers. It isolates the effect of
changing the atmosphere. It cannot repair the original disc resolution.
Use [graded.sh](graded.sh) with four CPUs, 16 GiB, four Rayon workers
and one thread per native library. Each feedback case is independent.
The original movie executable produces frame zero only. The new
`wind-disc magnetic-graded MODE FRAME_ZERO` checks that frame's existing
SHA-256, regenerates the disc and compares every disc generator and gas
state with the original. It compares all bodies by their ordered byte
digest both before and after the new system initialization. No checkpoint
from the new setup is written and no step is taken.

Record all totals in the isolated model units of kpc, km/s and 10¹⁰
solar masses. Test relative box volume error ≤ 10⁻⁹, finite totals,
positive volume, closed walls and a disc–atmosphere interface. Hash the
ordered input tuples and body records, and the final gas, sites and IDs.
Report the smallest absolute atmospheric centroid height inside 9 kpc and
the largest adjacent h ratio across the transition. These two descriptive
statistics have no new cutoff. Apply the existing [all-owner checks](SUPPORT.md)
and [resolution thresholds](RESOLUTION.md), including the exact original
peak and analytic atmosphere checks. Keep incomplete diameter evidence
separate. A confirmed geometric failure still allows diagnostic reporting
of the reconstructed field. No matched control or coupled evolution is
released by this measurement.

### Preflight and controls on the original disc

The [independent review](GRADED_REVIEW.md) covers the assembly at
`06c18cdc`. The two frame-zero diagnostics use the integrated release
driver at `d2157038509d822782006096274e9bf4ec874dcf`, including the
direct check for nonzero analytic field in the atmosphere. Rust 1.101.0
on x86_64 built it with the lock file and LTO disabled. The executable
SHA-256 is `3a9fa231cd7cfeb0346480dd4edf05c9c33a58275bdf15935a86c65bbfc2d732`.
The original executable has SHA-256
`1808b01b2d0a69d1426feb697ded8cd4169859f994375d6bd171f3d300f21ae3`.

REANA preflight `oc3-gradepred215703-build.1` checked the linked
libraries, script, both drivers, four test binaries and 22 exact names.
The eight assembly checks above ran alongside the 14 prior magnetic
and driver controls. One upload stopped at 65,536 bytes. The missing
binary data was uploaded to the same unstarted workspace before its
first execution. The [archive](graded/controls.json) retains the preflight
output and each workflow's receipt and test output.

<!-- replay: python3 graded_controls.py -->

The build preflight and all 22 individual controls passed.

## Atmosphere-only result

**Both starts clear the necessary geometry checks and fail the magnetic
resolution checks.** Workflows `oc3-maggraded215703-{thermal,kinetic}.1`
returned status 1 from the field screen. The [thermal](graded/thermal.log)
and [kinetic](graded/kinetic.log) measurements agree on every physical
row and on the ordered hashes of the bodies, input tuples, sites, gas,
IDs, atmosphere, sampled potential and support counts. The feedback
checkpoint hashes differ, as expected. Neither original frame changed.

<!-- replay: python3 graded_report.py -->

| Population | Cells | Minimum | Median | Maximum | Above 256 |
|:---|---:|---:|---:|---:|---:|
| disc | 100000 | 34 | 66 | 179 | 0 |
| ambient | 112216 | 20 | 81 | 164 | 0 |

Both starts FAIL the field screen with peak 0.28642 μG, vector L1 2.54601 and energy ratio 2.27588.
The fitted gradient and face divergence ratios are 0.38708 and 0.35762.
Atmospheric magnetic energy is 0.57851 times the reference energy and the largest atmospheric magnetic to thermal pressure ratio is 11.232.

The original atmosphere had 127,521 cells and 180 overfull supports.
The new one has 112,216 cells and no overfull supports. The largest
count fell from 935 to 164. The largest adjacent h ratio across the
206,685 transition faces is 2.417. There are 1,033 wall faces. Relative
volume closure error is 1.44 × 10⁻¹⁴. Both runs have zero singular
gradients, opposite-wall cells, failed fits and unresolved or failed
diameters. This census tests first supports, without qualifying the
bounded constrained operators.

Inside 9 kpc the nearest atmospheric centroid is 133.31 pc above or
below the midplane. The analytic field vanishes in every atmospheric
cell and its peak is 0.0999884 μG. The numerical curl still leaks into
the atmosphere. With the old disc the median full vertical support
near the peak spans just 1.36 local cell lengths. Even the analytic
samples give integrated divergence ratios of 0.591 and 0.575. The
first number uses the weighted gradient trace, the second the shared
arithmetic face flux. The [revised disc](LAYERED_DISC.md) is a separate
experiment with its own sampling and construction checks.
