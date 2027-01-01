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

## Result

[All predictions](evidence/kernel.json) agreed within 2.00 × 10⁻¹⁵.
The normalized weights give Σ wᵢ² = 0.09774342 and max wᵢ = 0.2027294.
Removing the same mass for the seed reduces the measured density by
0.11742% at 8³ and 0.93936% at 16³. The predicted ratio of Bondi
rates is 0.9917709343. This accounts for the observed 0.823% drop
without changing the radiation model.

| Grid | Evidence for this grid | First transfer capacity | Complete 0.002 seed in one transfer |
|---|---|---:|---|
| 8³ | Expansion and source | 0.410609 | Yes |
| 16³ | Expansion and source | 0.0513261 | Yes |
| 32³ | Analytic projection | 0.00641577 | Yes |
| 64³ | Analytic projection | 0.000801971 | No |

At 64³ the most heavily weighted donor would reach the half-cell
cap before the seed was complete. Even with the prescribed host,
activation requires the completed seed. A single additional interval
would no longer be the same active-source measurement.

To repeat, use [kernel.py](kernel.py), [case.py](case.py),
[reduce.py](reduce.py), [cases.json](evidence/cases.json) and
[summary.json](evidence/summary.json) in a fresh REANA directory.
Run `timeout 900 python3 -Bu kernel.py` and compare the file digest
against [the receipt](evidence/kernel-receipt.json).

The [subsequent source experiment](SEED.md) tested these capacities
at 16³, 32³ and 64³ using a separate fixed-epoch gas state.
