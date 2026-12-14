# Reciprocal particle force diagnostic

14 December 2026 UTC · [Earlier work decomposition](README.md) · [M4](../../../../../docs/ROADMAP.md)

Keep the archived two-interval, 27-cell, 64-particle changing-contact
paths. Compare both gas assignment laws (centroid and volume) on both
nnewl2 and REANA traces. Use the same binary64, periodic unit box,
G = 1, 8³ PM grid, ideal gas with γ = 5/3 and h = 1/256 as the
[contact test](../CONTACT.md). Use only the recorded paths. No change
to the evolution, clock, force, heating, stored trace or tolerance.

For particles i and j, let W be the cloud-in-cell (CIC) node weights,
K the symmetric potential operator, and d the unwrapped drift. Remove
the particle diagonal. Evaluate the original mean pair force F from
the two spectral endpoint kicks. Integrate the derivative of W along
each drift and contract with the other particle's mean deposited
potential. Call the resulting directed force G. This is the same
two-point Gauss rule as the earlier path diagnostic on a single voxel.
Reject a trace crossing a grid plane in this calculation. The earlier
piecewise integrator remains the independent check for general paths.

Test the reciprocal part Rᵢⱼ = (Gᵢⱼ − Gⱼᵢ)/2. Keep the spectral
gas–particle and gas–gas interactions unchanged. Split the particle
energy residual into the sum of

1. actual kick work less the mean-force drift work,
2. the drift work of the spectral minus the directed force from gas,
3. the drift work of F − R over the particle pairs, and
4. the drift work of R − G over the particle pairs.

The last term measures the work that antisymmetrization cannot supply.
For a pair it is −(dᵢ + dⱼ)·(Gᵢⱼ + Gⱼᵢ)/2. Translating both particles
together tests the obstruction directly. A reciprocal pair cannot do
net work under a common displacement. Its grid energy can still change
with phase.

Before interpreting a result, reproduce the saved kicks and potential
energy, the self-excluded particle work from the independent path
integral, the per-pair change in interaction energy, the four-term sum
and both forms of the pair defect to 10⁻¹⁰ in code units. Check zero
net impulse before and after the force comparison. Require the two
platforms to agree to 10⁻¹⁰. Include an unequal-mass translating pair
and its reversal. Report signed residuals and the sum of absolute
per-particle defects for each interval so cancellation is visible.
A smaller frozen-path residual alone cannot justify changing the
integrator. Only consider a live implementation if the correction
improves both measures in every interval under both gas laws.
