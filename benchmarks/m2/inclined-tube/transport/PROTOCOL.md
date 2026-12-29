# Direct transport of the inclined vector potential

Registered 29 December 2026 UTC for [#9](https://github.com/arm2arm/openmhd-rs-/issues/9),
before running this experiment. [Original problem](../PROTOCOL.md) ·
[Coupled short runs](../rectangular/RESULTS.md) · [Figure 15](../figure-15/README.md).

## Question and scope

How much of the field changes when the gas velocity is prescribed and the
centroid potential is advanced directly? The earlier coupled code drives the
curl toward a finite-volume induction target. Its energy over one crossing on
a fixed 32 × 32 × 64 mesh differs from the published plot. That discrepancy is
known in advance. No limit or reconstruction is selected from the plot.

Use the existing Rust `KinematicStage3` and its wide quadratic gradient with
limited linear upwind transport, an explicit Heun predictor and corrector,
zero mean field and zero gauge source. The reference velocity equals the
gas velocity. Use the same topological quadratic shared-face Stokes curl as
the original seed. Hold the geometry in the rigid mesh chart. Centroid velocity
equals the prescribed mesh velocity everywhere, and all relative face metrics
are constant. No gas, gravity, cleaning or induction correction is advanced.
There is no fluid conservation or pressure verdict in this passive control.

Use binary64 and code units with magnetic permeability one. The periodic box
is 1 × 1 × 2 with N × N × 2N cubic Voronoi cells of side 1/N. The tube has
radius 0.3 and field scale 0.001. At the centroids take the potential of
[the original inclined tube](../PROTOCOL.md#source-and-controls). Use the same
fixed, jointly boosted and rigidly comoving velocities. Keep the origin, cell
order, time sampling and field normalization fixed. The original coupled
controls use an ideal gas with γ = 5/3 and unit initial density and pressure.

## Comparisons

1. Measure the seed energy against the continuum mean squared field
   10⁻⁶ π (0.3)² √5 / 2. Compare the N = 16 and 32 seed energy and divergence
   with the archived coupled seeds. Separately measure the error of transporting
   that discrete seed. An exact cyclic shift leaves its energy unchanged.
2. Stop at t = 1/16, the common endpoint of the coupled short runs. At each N
   use fixed, boosted and comoving meshes with Δt = 1/(64N). Repeat the fixed
   case at Δt/2. For the fixed and boosted runs compare to a cyclic shift by
   (N/16, N/16, N/8) cells, and to no shift on comoving owners. Admit only
   whole-cell translations. Report RMS error relative to the initial norm
   separately for A and B, mean Euclidean B error divided by 0.001, and both
   Figure 15 ratios. The axial direction is (−1,0,2)/√5. Record the RMS of
   cell least-squares, arithmetic face and limited reconstructed face divergence
   in field per code length. Compare both clocks against the same seed.
3. For each adjacent grid pair report whether the magnetic translation error
   and absolute energy loss fall on both clocks. A trend over two refinements
   is evidence here only. It establishes no general order at the loop edge.
   Compare the primary fixed case with the archived coupled run at N = 16
   and 32. The difference includes both the changing fluid and the induction
   correction. It cannot identify either one's effect alone.
4. If the short controls pass, extend the N = 16 and 32 primary fixed runs
   to one crossing using the same clock, retaining and checking the short
   checkpoint. Compare to the original coupled full crossings. No moving
   axial series is present in the paper.

## Order and checks

Run new tests and evolutions only on REANA. Record immutable source, executable,
reader, commands, workflow IDs and input and output hashes. Submit each
independent case separately and concurrently within its phase. Use the
pinned project image and one thread for non-Rayon libraries.

- Require formatting, strict Clippy and a Linux release build. Run the new
  Rust and Python controls as separate jobs, one CPU, one thread and 2 GiB
  each, before numerical cases. Include periodic translation, comoving,
  boost, clock rejection and damaged input controls.
- Preflight N = 16 and 32 seeds before the short cases. Request four CPUs
  and Rayon workers, 3 GiB at N = 16 and 8 GiB at N = 32. Verify positive
  volume 1/N³ and the complete Cartesian product with validated shared
  faces. Require an initial normalized potential error ≤ 10⁻¹², correct
  orientation and a mean-field norm divided by 0.001 ≤ 10⁻⁹. Require the seed
  energy ratio and three divergence RMS values to agree with the archived
  N = 16 and 32 seeds to 10⁻¹¹ absolute. Use a separate N = 64 seed after
  the smaller checks if ten times the observed peak N = 32 memory fits
  within 32 GiB. Require its checks before any N = 64 short case. Four CPUs,
  four workers, 32 GiB. The large-geometry feature is required.
- Reject nonfinite or incomplete frames, an invalid gauge increment and
  steps outside the routine's CFL bound. Check mean field at every saved
  frame. Require identical comoving A and B, and identical fixed and joint
  boost A and B in owner order for these exact relative velocities. Require
  the same initial field on both clocks and an identical short frame on
  the extension. Preserve failures and do not advance a failed prerequisite.
  Each case is limited to 3,600 seconds. These are engineering checks.
  The size of transport errors, time sensitivity and divergence trends are
  measurements. No solver default or previous verdict changes.
