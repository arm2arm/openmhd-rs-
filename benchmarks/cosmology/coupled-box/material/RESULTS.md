# Gas work in a smooth material sheet

**All twelve short histories passed the momentum, work and adiabatic
checks. The density differences grew on grid refinement.** This is a
[one-dimensional reference](PROTOCOL.md) with no mass crossing the
gas faces. Its initial velocity representation differs from the
[fixed-cell experiment](../common-viscosity/refinement/README.md).
The 3D work and shock items remain open.

## What closed over the short interval

All 45 intervals from the twelve histories converged in three
iterations each. On the 57 recorded boundaries the largest absolute
net force was 3.68 × 10⁻¹⁹ and the total momentum stayed within
1.37 × 10⁻¹⁹ of zero. The [independent reconstruction](material.py)
from density jumps agreed with the gravitational fields within
6.39 × 10⁻¹⁶. The maximum difference between reported and independent
path loads was 1.01 × 10⁻¹⁷ or less.

The largest absolute residual in the potential work identity was
1.94 × 10⁻¹⁹. Including the gas pressure work and both kinetic energies,
the largest absolute mechanical residual was 5.11 × 10⁻²⁰. The least
cell entropy ratio was 0.9999999999999993. The central entropy and
total internal energy relative to the adiabatic prediction stayed
within 5 × 10⁻¹⁶ of unity. This is a smooth isentropic model by
construction. It has no mechanism to produce irreversible shock heat.

The original expansion account retains a negative defect. In each
interval [a,b] the kick-to-drift ratio is √(ab), while the expansion
account weights the binding change by (a+b)/2. Their difference
times ΔU predicted the signed defect to within 5.12 × 10⁻²⁰ per
interval. The table shows the cumulative measured defect over the
same duration, with no subtraction of this prediction.

| Gas layers | 1 interval | 2 intervals | 4 intervals | 8 intervals |
| ---: | ---: | ---: | ---: | ---: |
| 16 | −2.7672e−12 | −6.9180e−13 | −1.7295e−13 | −4.3237e−14 |
| 32 | −2.7772e−12 | −6.9430e−13 | −1.7357e−13 | −4.3393e−14 |
| 64 | −2.7796e−12 | −6.9491e−13 | −1.7373e−13 | −4.3432e−14 |

## Refinement and changed initial conditions

All nine maximum profile differences decreased at both clock refinements
on each grid. At fixed clock eight of those nine measures decreased
on refining the grid pair. The density difference grew at all four
clocks. Entropy summaries at roundoff also lack a monotone trend.
The [full comparison](results.json) reports every adjacent difference.
The table shows absolute maxima after restricting the fine layers at
the common endpoint with eight intervals.

| Profile | 16 vs 32 | 32 vs 64 |
| --- | ---: | ---: |
| Gas face position | 5.8124e−8 | 3.0356e−8 |
| Gas face velocity | 1.2235e−5 | 6.4052e−6 |
| Particle velocity | 1.2876e−6 | 3.3345e−7 |
| Gas density | 4.4859e−8 | 6.0262e−8 |
| Mean pressure | 1.3163e−7 | 3.2885e−8 |
| Mass-weighted gas velocity | 9.8483e−4 | 2.8134e−4 |

The new linear gas velocity includes positive kinetic energy from
within-layer variations. It also changes the mean velocity. Relative
to the old initial thermal energy, the net change in initial kinetic
energy was −0.7936%, −0.07746% and −0.01724% at 16, 32 and 64 layers.
A comparison of integrated energies must include both changes.

## Why the largest density difference grows

The original comparison uses 16 material intervals for the first
grid pair and 32 for the second. Its largest discrepancy is in the
second layer on each side of the centre. Those layers move closer
to the density peak when the number of intervals doubles. On the
finest clock, the density of the coarser solution there rises from
0.02586 to 0.03709. The absolute difference increases despite a
decrease in its magnitude relative to this density, from 1.735 to
1.625 parts per million.

As a post hoc comparison, group both pairs by the same 16 original
material intervals. Sum the mass between their matched outer faces
and divide by the evolved width. The last column uses the same
32- and 64-layer histories as the third column.

| Intervals in time | 16 vs 32 on 16 layers | 32 vs 64 on 32 layers | 32 vs 64 on 16 layers |
|---:|---:|---:|---:|
| 1 | 4.5070e−8 | 6.0580e−8 | 1.3906e−8 |
| 2 | 4.4909e−8 | 6.0338e−8 | 1.3858e−8 |
| 4 | 4.4869e−8 | 6.0278e−8 | 1.3846e−8 |
| 8 | 4.4859e−8 | 6.0262e−8 | 1.3843e−8 |

These are maximum absolute density differences. At eight time
intervals the difference on the common set of material labels
decreases by a factor of 3.24. The original maximum still grows
at every clock. Averaging over the same mass can conceal changes
on smaller scales. Neither comparison determines an asymptotic order.

The [reconstruction](support.py) also separates the edge motions.
Write h for width and m for mass with c and f denoting the two
solutions restricted to the same labels. The density difference is

    ρf − ρc = (mf − mc)/hf − mc (hf − hc)/(hc hf).

Initial widths and outer velocity jumps agree, so the subsequent
width difference comes from acceleration. Invert the periodic mass
matrix separately for the pressure and gravity impulses. Each
velocity increment contributes half its own drift plus every later
drift to the final displacement. At the two original maxima on the
finest clock, the pressure contributions to the width differences
are +1.143 × 10⁻⁷ and +4.756 × 10⁻⁸. Gravity contributes
−6.048 × 10⁻⁹ and +2.991 × 10⁻⁹. Pressure dominates both.
This attribution uses the loads along the recorded trajectories.
It does not predict the trajectories with either force removed.

All [five analytic controls](support-controls/provenance.json)
passed separately on REANA. The [full record](support.json) retains
the initial acceleration errors, both extrema, reflected partners
and all impulse contributions. No additional evolution was used.

## Which terms move the initial power?

The [independent split](POWER.md) compares only the initial instant.
Material force agreed with the Fourier force on the same uniform
targets to within 1.51 × 10⁻¹⁴ in relative L1. Relative to the
continuous initial sheet, the errors were larger. The covariance
column is the signed power of the velocity variation and the next
column is the signed power change due to the new mean velocity.
Parts per million use the sum of absolute continuous plane powers.

| N | Force error, relative L1 | Power error, relative L1 | Covariance, ppm | Mean change, ppm | Sum, ppm |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 1.4164% | 1.2141% | +28816.55 | −17254.08 | +11562.47 |
| 32 | 0.3327% | 0.3067% | +7680.85 | −4284.52 | +3396.33 |
| 64 | 0.08163% | 0.07904% | +1946.29 | −1077.20 | +869.09 |

At N = 64 the old work minus nominal kick power is almost exactly
the signed contribution of the accepted mass flux minus the smooth
analytic flux. The last column shows how much cancellation lies
behind that agreement. It sums absolute plane differences between
the preceding two columns. All three are in ppm of the continuous
power norm.

| Method | N | Work minus kick | Flux contribution | Absolute plane differences |
| --- | ---: | ---: | ---: | ---: |
| Drift | 16 | −22367.10 | −16449.26 | 16419.82 |
| Drift | 32 | −5043.71 | −4991.89 | 7188.12 |
| Drift | 64 | −735.15 | −735.17 | 1773.54 |
| Limited linear | 16 | +5005.45 | +10923.21 | 16419.88 |
| Limited linear | 32 | −802.69 | −750.89 | 7188.10 |
| Limited linear | 64 | −272.30 | −272.33 | 1773.56 |

On the finest grid the smooth shared flux minus the two local
material face rates contributes −869.10 ppm. This nearly cancels
the +869.09 ppm in the first table of powers. The remaining small
differences include the time extrapolation and nominal kick terms.
Changing the adjacent clock pair used for the intercept changed
the normalized terms by at most 4.47 ppm. The two finest pairs on
the 16-layer grid differ by less than 0.070 ppm. The cancellation
in the signed sum does not justify replacing the local force by a
single correction. A conservative fixed-grid update still needs
one common flux on each shared face.

## Replay

The [61 primary receipts](rows/provenance.json) contain 44 exact Rust
tests, five independent reader tests and twelve trajectories on REANA.
The locked release was built at `9a8442c0b1`. All five [power controls](controls/provenance.json)
passed. The [power comparison](power.json) verifies the twelve current
streams, the original Fourier references and all thirty fixed-cell
ledgers. From this directory use

```sh
python3 -B material.py rows | cmp - results.json
python3 -B power.py rows | cmp - power.json
python3 -B support.py rows | cmp - support.json
```
