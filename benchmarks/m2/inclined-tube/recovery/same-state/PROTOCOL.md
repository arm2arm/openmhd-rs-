# Compare three induction inputs on the same Local state

Registered 30 December 2026 UTC at `4993af0cd` for issue #9.
The [phase comparison](../phase/README.md) found a reversed
resolution trend in the axial component. Different trajectories
confound the face rule and its past feedback. The full vectors
in the existing Local pairs are available at 0 and 1/16 only.
Make one diagnostic Heun interval at each state on each grid.
No history extension, acceptance change or new default.

## State and intervention

Keep the [recovery setup and limits](../PROTOCOL.md), including
binary64, HLLD Drift material traces, zero speed shift, cubic cells
in a periodic 1 × 1 × 2 box, N × N × 2N, N = 16 or 32, γ = 5/3,
μ₀ = 1, reference velocity (1,1,2), pressure and density initially
one and field scale 0.001. Use Δt = 1/(64 N). Keep the original
two screened passes. Verify the prior SHA-256 on each compressed
pair and recover both sets of gauges and fields, the Drift gas
integrals and pressure. Require byte-identical regeneration of the
saved row including the three divergence estimators. Origin is
absent from that format. Reconstruct the shift t (1,1,2) for the
auxiliary velocity grid. Mean field and mean gauge offset are zero.
This is a common input to the probes, not a full restart.

For every grid and time use one coupled Drift observer and one
Local magnetic predictor. Evaluate Drift line, Local and full Jump
at both stages with exactly the same magnetic and material inputs
at each stage. The two non-Local correctors also see Local's
predictor, not their own. Retain the common upwind raw potential
and verify the identical raw corrector curl. Check Local against
the existing native replay and, at 0, the archived first target,
raw curl and accepted field hashes. Require exact identity at 0
for Drift's opening flux and target. Keep the prior material,
positive gas, conservation, mean, exchange, CFL, fallback, solve
and spectral checks. No change to a later step.

## Measurements

For T the corrector finite-volume target and P its orthogonal
projection by the measured discrete curl symbol, report RMS(T−P)
over initial RMS(B), also relative to RMS(T−start). Separate the
null modes from the longitudinal remainder. Check squared norm
closure and the native two-pass result against the independent
[Fourier prediction](../PROTOCOL.md#freeze-each-accepted-target)
to 10⁻¹⁰ in normalized units. Compare energy and mean absolute
axial component at start, T, P and the two-pass field. Split the
per-time change into target, projection and residual screening.
Compare fine minus coarse rates since the two time intervals differ.
Report effects of switching to Drift and Jump on the Local state.
Keep actual signed changes. Do not rank against the printed curve
outside the measured times or infer accumulated performance.

For the translation check evaluate the original seeded potential
on the same mesh shifted back by t (1,1,2) and apply its actual
discrete curl. Use the same rule at t + Δt. Compare mean vector
distance divided by 0.001. Check the original integer-shift error
and initial energy, axial and endpoint estimates to 10⁻¹⁰. Report
RMS divergence of the final field from the independent linear
least-squares, arithmetic and limited shared-face estimators.

## Order

Run format and strict Clippy and cross-build the test-only binary.
On REANA require separate controls for material identity, altered
exchange, spectral modes, changed weights, same-state Local identity
and rejection of damaged frame data. One CPU and 3 GiB each.
Release all four independent matched comparisons together after
controls pass, one job per grid and time with all three inputs in
the same observer, four Rayon threads and CPUs and 16 GiB each.
Use one CPU and 3 GiB for independent reader controls and comparison.
Use one thread for the test harness and ancillary libraries. Limit
each workflow to 600 s. Preserve failures and receipts.

## First control stop and independent common curl

At `390a3d360` the N = 8 Local identity workflow stopped at its
assertion that the Drift raw curl equalled Local's on the common
predictor. That identity was a mistaken implementation assumption.
The modified magnetic traces propagate into the native raw rate.
The other five Rust and four reader controls passed. No N = 16 or
32 case was released. Preserve that failure and all earlier limits.

For the retry use the existing Local raw curl R explicitly for all
three solves. Apply the registered native two-pass frozen solver
to T − R as in the earlier recovery check. Independently evaluate
each rule's own native raw curl and final field from both stage
rates and verify each against its Fourier prediction. Record both
raw digests, the maximum difference between raw fields and between
the two final fields. Keep native Local's original target, raw
and final hashes and require agreement between both Local solves
to 10⁻¹⁰ of scale. Use the common-raw solution for all comparisons.
Repeat all controls with the updated executable and reader.
