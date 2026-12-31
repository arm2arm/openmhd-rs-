# Flux freezing in gas mass coordinates

30 December 2026 UTC. This diagnostic uses the stored
[planar growth histories](../PROTOCOL.md). The 8³ growth and
Fourier comparisons are already known. Require all controls below
before reducing the guide cases. Include every available warm
guide run on both geometries and clocks, including earlier
failed growth cases. No new evolution, fit, pass threshold or
change to the preceding decisions.

## A material prediction independent of the growth rate

Take x = 0 as the reflection plane of the prescribed initial
perturbation. Continuity and transverse induction in comoving
variables transport gas mass and transverse flux by the same
one-dimensional flow. Their cumulative integrals from this
stationary plane label the same material. For the prescribed
smooth initial density (whose cell averages were initialized
exactly) and uniform comoving field, a material boundary at
initial coordinate q carries mass fraction and normalized flux

    F(q) = q + ε sin(2πq)/(2π)
    Ψ(q) / B₀ = q

where ε = 0.001. At the final epoch, sum all gas masses by
current x slab, divide by the measured total and prefix-sum to
obtain F at each boundary. Invert analytically specified F by
bisection in [0,1]. It is strictly increasing. The predicted mean
Bc,y / B₀ in slab i is (qᵢ₊₁ − qᵢ) / Δxᵢ. Compare with
Σ V B*,y / (√a B₀ Δxᵢ) using the actual cells. Report the
width-weighted RMS and maximum absolute error in units of B₀,
peak cumulative flux error, and RMS relative to the predicted
nonuniform signal. Preserve the signed errors in every slab.

Check the position of the symmetry face in every saved geometry,
transverse scatter and reflection symmetry at both endpoints,
initial masses and field, total mass and mean field with the
original 10⁻¹⁰ consistency scale. Report rather than suppress
any asymmetry. Include inversion residuals. Compare spatial
refinement and clock doubling at identical scale factors.
The prediction uses the observed mass distribution. A biased
gravitational or hydrodynamic solution can satisfy it. This is
a consistency diagnostic on a smooth symmetric slab, with no
claim about general three-dimensional material surfaces.

## Controls

Use a separate REANA job per control with one CPU, one thread and
1 GiB. Exercise the inverse including endpoints, an exactly
represented smooth initial profile, a manufactured nonuniform
compression with independent known boundary labels, a redistribution
that preserves total flux but violates the local law, and invalid
geometry or inventory. Stop if a control fails. Recheck the
original archive checksums, endpoint records and decisions.
