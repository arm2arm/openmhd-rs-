# Heating before the cold fold and a screen for gas shock measurements

27 December 2026 UTC. This is a retrospective measurement plan, written
before this reduction of the existing profiles. The earlier entropy,
pressure and central heating failures are already known. No new
evolution, amended tolerance or new qualification is part of this study.

## Sample and integrity

Use each accepted row of the [Drift](../slurm/INFALL.md),
[limited-linear](../slurm/LINEAR.md) and [32³](../slurm/SPATIAL.md)
integrated-layer calculations at softening 1/16. These are the archived
unpaired histories, including partial 8³ trajectories. Use both original
192 and 384 interval clocks. Keep the [crossing](../CROSSING.md)
conditions, periodic comoving unit cube, Einstein–de Sitter expansion,
G = H₀ = 1, 16% gas, γ = 5/3, fixed regular gas cells, binary64,
zero magnetic field and the recorded supercomoving gas quantities.
There are N planes with transverse area one, volume 1/N and N² cells each.

Check all three SHA-256 digests in the [original attribution
archive](../../../../tests/reference/c2_coupled_box/27553dae41/local.json),
revision and both CSV segment digests, including failed continuations.
Use the original join with its check of the repeated restart row. Verify
the clock, pressure, density, gas mass, plane entropy, finite values and
the accepted step counts. Reconcile the original thermal minimum, final
heating and reversal diagnostics when available. Preserve early stops.
No extrapolation through a rejected or missing step.

## Heating and timing

Use the last recorded a ≤ 0.4 for the continuum cold map's fold. Also
find the first *measured* reversal of particle labels N/2 ± 1 with the
original linear interpolation of signed separation in a. Record the last
sample strictly before this reversal if present. No interpolation of
the gas profiles. These times depend on different physical questions.
The presence of multistreaming collisionless matter does not locate a
gas shock.

Use Kᵢ = pᵢ/ρᵢ^γ and Rᵢ = Kᵢ/Kᵢ(0). For each selected frame record the
minimum R, central two-plane mean R, peak density relative to the gas
mean, mass fraction below 1−10⁻¹⁰ and

    L = Σ mᵢ log Rᵢ / Σ mᵢ
    Q/Q_min = Σ pᵢ / [min Kᵢ(0) Σ ρᵢ^γ].

Report separately the signed positive and negative parts of L.
L measures the resolved mean entropy change in units of cᵥ for the
initially constant K. It includes numerical mixing. For every run find
the time and Eulerian plane with the smallest R through a = 0.4, breaking
reflection ties by searching the left half, after a symmetry check.
Use the existing [independent Fourier decomposition](../slurm/HEAT.md#identify-the-local-loss)
at 256 and 512 positive modes. Require both the original 10⁻¹⁰
identities and a change below 10⁻⁷ in each cumulative term. At this
minimum and in the central planes at the last pre-fold sample, give the
hydro, mass-transport work minus kicks, and potential curvature terms
in R−1. These are fixed-volume histories, not particle tracks.

Compare pre-fold profiles on the same recorded a for both clocks
and each neighboring resolution. Restrict density by volume and
log R by gas mass, preserving the integral of each. Report absolute
mean density difference in mean-density units and absolute mean log R
difference with averaged mass weights. This comparison uses each mesh's
resolved entropy. It avoids turning the velocity variance of merged
planes into extra heat. Refining N changes both gas and particle
sampling. The comparison cannot assign a discrepancy to one species.

## Can these profiles support a jump estimate?

For each saved output after a = 0.4, search the two half-boxes
independently, outward from x = 1/2. Use outward velocity v = ±qₓ.
The **candidate** is the internal face with largest positive adjacent
log pressure drop outward. Break ties toward the centre. This is a
pressure-gradient location, never by itself a shock position.

Exclude the two cells touching the candidate face. On each side require
two further consecutive cells within the same half-box. The inner pair
samples downstream gas d and the outer pair upstream gas u. Thus
three cells on each side are needed even to try the measurement.
Report missing support separately. A sharply varying or nonuniform
flank may also prevent extracting one-sided states. Use the observed
range on each flank for ρ, p, K and v. Require all four downstream
ranges to be strictly above their upstream counterparts, with the
gap between the ranges larger than the larger within-flank span.
This is a diagnostic of local contrast relative to the background
variation. It adds no physical acceptance threshold.

For each supported contrast, test two necessary conditions for an
ideal-gas shock with smooth external forces. Eliminating the shock speed
between the mass, momentum and energy jump conditions gives

    ρ_d/ρ_u = [(γ+1) P + (γ−1)] / [(γ−1) P + (γ+1)],  P = p_d/p_u
    (v_d−v_u)² = (p_d−p_u)(1/ρ_u−1/ρ_d).

Evaluate both sides as intervals using the outermost independent values
on each flank. The first right-hand side increases with P. All factors
in the second relation are positive after the separation check.
Require overlap of each pair of intervals to relative roundoff 10⁻¹².
The ranges discard correlations. Overlap is necessary for the recorded
ranges to admit a jump and is insufficient to identify one. Tally every
outcome by side, retain the final candidate and flag simultaneous
possibilities on both sides. A missing or incompatible pair means that
this stencil cannot measure the jump. It cannot establish the absence
of a physical shock. A positive screen would still require an independent
trajectory speed, spatial convergence and resolution of the original
source and entropy failures before assigning a shock position.

Run the synthetic reader checks on REANA. They include an ideal-gas
shock, a boost with reflection, lack of spatial support, non-shock
compression, incompatible jumps, timing and conservative profile
restriction. The full reduction of existing data uses NumPy and the
repository's original readers. No solver or external reference is
needed. See [the report](README.md) for reproduction.
