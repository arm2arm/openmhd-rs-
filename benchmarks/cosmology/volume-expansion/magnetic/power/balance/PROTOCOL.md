# Do centroid motion and actual face mass transfer explain the full defect?

Registered 30 December 2026 UTC before execution. Extend the
[long comparison](../long/PROTOCOL.md) and [centroid check](../long/CENTROIDS.md)
to all intervals and both parts of the [full TreePM law](../PROTOCOL.md).
Keep all previous limits and failures. No correction or new solver.

## Histories

Repeat only the five archived tree histories, guide at n = 3 and 6 on
two and four steps, plus zero field at n = 3 on four steps. Hold fixed
the original unit cube, 27 live dark particles, n × 3 × 3 gas, PM 30³,
zero grid origin, G = 1, Gaussian length 0.05, cutoff 0.4, spline
softening 0.005, binary64, γ = 5/3, expanding clock, synchronized
product-plane motion without Lloyd shifts, field and seed. Retain the
original independent divergence, magnetic source, incidence, recoil,
mass, momentum, expansion and kick-work checks. Use both actual kick
boundaries and all signed corrector face transfers. Require exact native
physical records and final digests against [the originals](../rows/provenance.json)
excluding resource data. Require identical diagnostics on midpoint restart
for the four-step histories.

## Prediction before inspecting the direct energy difference

Use the [same planar symmetry checks](../short/PROTOCOL.md). Reconstruct
the long deposited potential and translation derivative using the
previous planar operator. Integrate the short gas–point and gas–gas
potentials independently on the same slabs. With the earlier transverse
kernel P and its primitive J, the even second primitive is

    F(z) = 2π [ |z| ∫₀ᵘ r² K dr − ½ ∫₀ᵘ r³ K dr + ½ u² ∫ᵤᶜ r K dr ],
    u = min(|z|, C).

Use its four-corner difference for two slab averages, including the
same-cell term with half weight in energy. Evaluate edge potentials
with J or P. Translation and width derivatives use the edge difference
and the edge mean minus the volume mean, each divided by width.
Sum the nearest three axial images. Short gas–point forces are reciprocal.
Use both species in cross work. The discrete position derivative gB
is minus the rigid translation derivative per unit mass.

With t the mean scale factor, D the drift, w the volume-mean opening
post-kick plane velocity and c the predicted mean of the two face
speeds, define the following predictions per step.

* C = t D Σ mean(m gB) (w − c). The mean averages endpoint products.
  Check centroid and width changes from plane velocities to 1e−14.
* M = t Σ fᵢⱼ ∫₀¹ (Φⱼ − Φᵢ) dλ for the actual signed transfers from
  i to j. Φ is the mass derivative of the long plus short gas binding
  including gas–point interactions. Match transfers to each cell mass
  change and verify the volume and face forms of M within 1e−14.
* S = t Σ Δwidth ∫₀¹ m ∂Φ_target/∂width dλ. Vary only the target row
  in this derivative. Interpolate measured masses, centroids, widths and
  points linearly on the chord between accepted boundaries as previously.

Compare C, C+M and C+M+S directly to the **full** native defect including
point pairs and after subtracting both magnetic source works. A sufficient
explanation at the existing arithmetic precision requires absolute
difference ≤1e−14 per step and per history. Report signed remainders,
whether adding M and S reduces absolute error, and any sign or ordering
changes across n, step count and field. Never fit a term to the defect.

Separately reconstruct the full budget. Include the difference of spectral
and binding-gradient work, clock weighting, changes from opening velocity
to each midpoint velocity, integrated translation minus endpoint
trapezoid, and both native point-only terms. Measure short quadrature
disagreements separately. Do not assign any difference to heat. Check
the reconstruction before any adjustment against the native defect to
1e−14. Compare component bindings and kick work to native PART values
at 1e−14 and retain discrepancies. Use orders four and eight on the
chord, splitting long terms at mesh knots. The short integral is smooth
across those grid knots and uses the whole chord with two and four
radial panels respectively. Check each integrated component under
refinement within 1e−14. Keep all signed terms even when checks fail.

## Release and costs

Use the [same build](../REPLAY.md) and [probe resources](../short/PROTOCOL.md)
with CPU and numerical threads each one. Run format, strict example
Clippy and locked offline musl release builds. Before evolution require
all example tests in separate concurrent REANA jobs (2 GiB each).
Submit the five independent repetitions concurrently, 2 GiB and 900 s
per job. Retain ≤500 million charged short nodes per boundary including
the original probe replay, optional doubled rule and 2 million reserved
nodes. The new reader can use the two reserves together per interval,
at most 4 million short nodes and 256 long solves. Require manufactured
Python controls before reductions. Use separate concurrent REANA jobs
with 1 GiB for these tests and the five readers, 300 s per reduction.
Record overflows or failed comparisons. No larger or nonlinear run.
