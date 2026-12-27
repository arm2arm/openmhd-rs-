# Passive entropy transport on the synchronized moving faces

Registered 27 December 2026 UTC. Use the three four-interval cases
in [the protocol](PROTOCOL.md). The [observer](../../../../../../crates/mhd-vector-pot/src/moving3/ledger/entropy.rs)
records two estimates of advected log entropy. Use unit reference
pressure and density, s = log P − γ log ρ and γ = 5/3. No extra scalar
enters the pressure, limiter, flux or force update.

For each oriented periodic image, let f₀ and fₚ be the signed ALE mass
rates, including face area, at the beginning and Euler predictor.
The left owner loses a positive flux. Use s at each stage and form
two transports. For the donor estimate take the upwind cell at each
stage separately. For the centred estimate take the arithmetic mean
of the two adjacent specific entropies. Neither estimates a gradient
of s. They bracket different choices of interpolation and need not
bound a reconstructed flux. For both, take the geometric correction
from the actual shared sweep applied to cell averages of ρs.

    Fₘ = Δt (f₀+fₚ)/2 − δV mean(ρ)
    Fₛ = Δt (f₀ s*₀ + fₚ s*ₚ)/2 − δV mean(ρs)

Each correction mean contains four values, two owners at two stages.
A periodic self-image has no correction or cell update. For each
owner collect signed inflows I. Record Δ(ms) − Iₛ for both estimates
on the gas step, separating both kicks. A pure reference change s → s+3
must add 3 Fₘ to the face transport, leaving this residual unchanged.
Report signs, absolute sums, signed sums, extrema and sensitivity to
the interpolation. Entropy is measured in units of cᵥ times mass.
The residual can include numerical mixing, errors of this passive
quadrature and irreversible effects. There is no acceptance threshold
on the sign of a cell's residual.

Require complete records, 64 moving owners, distinct image keys,
positive masses, densities and volumes, advancing timestamps, a
nonzero swept-volume adjustment and matching full-state hashes.
Reconstruct face mass, both entropy transports and the shared
correction independently from the recorded rates and states. Require
each face identity, both incident cell sums, changes in cell mass
and the reference-shift test to agree within 10⁻¹³ absolute. Require
total volume one and all periodic sums, entropy continuity and
kick-induced differences in s to agree within 10⁻¹¹ absolute.
Require identical initial outer thermodynamics across all three runs.
Keep any failures. The numerical estimates do not establish an
entropy inequality or validate mixed clocks.

Run each method in `test_transport.Transport` on REANA with
`python3 -B test_transport.py Transport.test_NAME -v`, staging it
with `transport.py` only. Use one CPU and 1 GiB per independent
workflow. Require all these controls and the Rust controls before
the coupled runs. Use `python3 -B transport.py rows` for the
independent reduction from their archived receipts and native text.
