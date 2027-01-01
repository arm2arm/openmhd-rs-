# Does removing the seed explain the resolution dependence?

Exploratory calculation specified on 1 January 2027 after the
[measured density difference](README.md). Use one independent REANA
reduction on the 16 existing divided cases with one CPU, 2 GiB and
a 900 s limit. No additional dynamics or refitting of parameters.

The endpoint density before seeding is uniform. Compute the distances
from the central site to the gas lattice analytically in integer
quarter-cell units, accounting for periodicity. Use the first 40
neighbours and the 41st distance as support radius. Evaluate the
cubic spline as a difference of truncated cubes. With weights wᵢ
normalized to sum to one, each cell has initial mass m and loses
S wᵢ to a seed of mass S. Sampling again with the same volume weights
therefore gives

    ρ_after / ρ_before = 1 − (S / m) Σ wᵢ².

Because each donor loses the same fraction of its energy as of its
mass, a uniform gas retains the same specific heat. At fixed seed
mass the Bondi rate should change by the density ratio alone.
Compute the largest permitted first transfer m / (2 max wᵢ) using
the half-cell cap. Require the cap to permit the complete seed
at both measured resolutions. Predict the kernel radii and
post-seed densities for all 16 cases and the 16³ / 8³ Bondi ratio
for each matched pair of one-rank jobs. Check relative errors
against 10⁻¹⁰. This diagnostic uses known measurements and cannot
count as an independent convergence test.

For planning only, evaluate the same first-transfer capacity at
32³ and 64³ for the same uniform box, stellar aperture and lattice
offset. If the seed is capped, report the capacity and leave the
single-interval active rate undefined. Do not extrapolate this
calculation to clustered gas, a different offset or another kernel.
