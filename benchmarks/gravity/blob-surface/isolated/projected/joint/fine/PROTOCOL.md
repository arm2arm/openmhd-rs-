# Confirm the 7/16 joint opening fraction at 16³

Registered 31 December 2026 UTC for [issue 492](../../../../../ISSUE_492.md)
before submitting the 16³ histories. The [8³ joint scan](../RESULTS.md)
found its smallest combined opening and closing seam mismatch at
t = 7/16 = 0.4375 rather than at one half. All 36 coarse histories
completed and passed their registered checks. This protocol carries
only the selected fraction and the half-reduction control to 16³.
It changes no threshold and does not qualify collapse by itself.

## Fixed configuration

Use the same binary64 cloud fixture as the coarse scan: fixed cubic
Voronoi cells in the periodic unit cube, G = μ₀ = 1, spline softening
ε = 1/16, γ = 5/3, initial pressure 0.1, smooth density excess and
differential rotation with both spin signs, and initial guide Bz = 1/8
or zero. Use 16³ cells, 32 global steps of Δt = 1/256 through t = 1/8,
one rank and one summation lane. Gravity is isolated and direct over
all cell centroid masses; gas and magnetic faces remain periodic.
There is no cooling, pressure floor, refinement or clock change.

Use the registered joint seam rule from the [coarse protocol](../PROTOCOL.md):
at opening remove fraction t = 7/16 = 0.4375 or the control t = 1/2
of the opposing antisymmetric normal impulse on each periodic opposite
pair, preserving the common pair impulse and every interior component.
Recompute the full two-stage Heun MHD transfers and endpoint direct
gravity. At closing use the centered periodic potential-gradient
projection that supplies exactly the signed face work minus opening
work, with saving and capacity margin above 10⁻¹⁰, no missing bracket
or clipped fraction, and the same positivity, entropy, energy, mass,
momentum, kick, mean-field and work guards. Stop on any failure and
retain the last accepted step.

Use the verified locked Linux build at source
`a4e353b1080e93a8e654f400f0004aa543da8a09`, executable SHA-256
`0894fae629df6ee3aa08f977c2b4c28042f270f1398ef76c61ce7b76dd8b238a`.
Its formatting, strict Clippy, release build and the 35 Rust controls
passed in the coarse study; the unchanged reader's six controls also
passed. Reuse those receipts and require the same reader source hashes.

Run the eight histories (two fractions × guide/zero × plus/minus) as
separate REANA workflows, one CPU and one thread for each runtime,
6 GiB and at most 900 s per history including the independent audit.
The reader must reconstruct the header fraction, opening interval,
closing projection, face transfer, work, direct gravity, energy,
entropy, positivity, divergence and both mismatch sums.

Report for both fractions and all four field/spin cases: the
accumulated E_open, E_close and E_total, normalized R and component
ratios, closing factors and contacts, impulse change, peak density
ratio, core mass, signed specific Lz, magnetic energy, polar outward
flux, seam mass, minimum pressure and density, energy and entropy
residuals, and all three divergence diagnostics. Compare the two
fractions at 16³ and report whether the coarse ordering persists.
Do not run 32³ or change production defaults in this registration.
