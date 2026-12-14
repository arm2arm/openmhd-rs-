# B01 nonconstant cleaning on moving cells

Registered 14 December 2026 UTC, before the instrumented builds.

Replay the six released 8³ restarts at window 36 of 128, starting at
35 T/128. Use the original standing and travelling catalogues and the
three registered boost vectors, four threads, level eight, the rounded
periodic chart and resolved limiters. Preserve the clock, gas, magnetic
operator and checkpoint of each wave. Use the absolute error limit from the
[deforming scalar controls](../../../../crates/mhd-vector-pot/tests/m2c_coupled/gauge_transport.rs).
Use Rust 1.85.1 in release mode. Apply the example-only recorder to
`d956960aac2a017757c75a7fdd41a7df128b7018` and also build on
`b8b6fa6e`. Compare the complete standard output and endpoint checkpoint
against the original SHA-256 for each case. Keep any mismatches and
report each version separately. Never splice trajectories.

Use the actual predictor integrals, potential, scalar and field in
endpoint cell order. Pair by entity and clock with the native snapshots.
Check every interval and every cell at both stages. Independently fit
each component of A to a complete quadratic at the volume centroid in
the periodic unit cube, using every image in radius R = 4 V^(1/3)
with objective weight (1 − |d|²/R²)^4. Use code units, binary64,
unit magnetic permeability and ideal gas γ = 5/3. Recover pressure from
total energy after subtracting kinetic and magnetic energies. Require
positive volumes, masses and pressures, full rank and finite results.

With c² = γ P/ρ and r = (3V/4π)^(1/3), evaluate
f = c² div A − 0.15 c φ/r. Compare φ* with φ₀ + Δt f₀ and accepted φ
with φ₀ + Δt (f₀ + f*)/2. Require both absolute maxima ≤ 2e−13.
Use the native interval step argument. Cover nonconstant φ and changing
volumes in every frame. Quantify whether dropping divergence, dropping
damping, freezing the rate or freezing the radius at the second stage
would exceed the same tolerance. Report face changes where they occur.
A control below the limit cannot demonstrate sensitivity to that error.

Stop on failed input or stage checks. This test covers the implemented
Heun cleaning equation for this window. It cannot certify full-period
transport, auxiliary velocities, magnetic convergence or all of B01.

## Amendment after the restart preflight, before evolution

The original checkpoint correctly rejected a different executable before
the first interval. Raw file digests cannot match across builds. Retain
that failed comparison. Use the existing rounded-chart migration command
on a copy of the exact pinned parent. Require the seal, format, length,
original binary and original checkpoint hash. The reader must rebuild
the stored witness and reproduce the new checkpoint. Check separately
that only source and binary fingerprints and the seal may change.

For the comparison only, hash the endpoint using its original build
identity and recomputed seal. Require the original endpoint digest.
Hash the entire native stream after substituting just the validated
parent and endpoint digests on their two prescribed lines. Require the
original native digest. Keep both raw hashes alongside the comparison.
No state word, clock, ledger, reference value, tolerances or solver
code may change. Do not feed any comparison bytes back to the solver.
