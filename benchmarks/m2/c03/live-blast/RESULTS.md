# Gas-driven periodic blast measurements

All six fixed, moving-plane and boosted histories from `eb1ad9b794`
passed the [registered checks](PROTOCOL.md) through t = 0.02. Compared with
fixed sites, gas-driven planes reduced the magnetic-vector L₁
difference from the matched Athena++ constrained-transport (CT)
solution by **4.13% at 8³ and 3.69% at 16³**. The limited-face
RMS divergence increased at both resolutions.
The [clock comparison](clocks/RESULTS.md) repeats the remap against
both recorded linear CT clocks and the 8³ donor-cell control.

## Initial state

Five Rust and seven Python [controls](rows/provenance.json) passed
in separate REANA workflows. Both [independent seeds](through-seed.json)
matched the projected native snapshots byte for byte. Remapping onto
each matched Athena++ grid gave zero maximum component difference.
The largest discrepancy from the analytic state was 1.43 × 10⁻¹⁴.
The box volume and total mass were both 1 and the total momentum
was zero in each case.

| Grid | Hot cells | Hot volume fraction | Energy integral |
| --- | ---: | ---: | ---: |
| 8³ | 8 | 1/64 | 53.8203125 |
| 16³ | 32 | 1/128 | 52.66015625 |

The excess thermal energy above the cold box halved from 2.3203125
to 1.16015625 as the hot volume fraction fell from 1/64 to 1/128.
Each comparison uses the CT run with the same initial cells.
The two grids alone cannot yield a convergence order.

Use Python 3 and NumPy from this directory. The [registered
criteria](PROTOCOL.md) keep the high-resolution C03 limits at their
original resolution.

    python3 -B live_blast.py rows --through seed

## Motion, budgets and restart

The [8³ histories](through-8.json) took 128 synchronized steps each
and the [16³ histories](through-16.json) took 256. Each restored its
midpoint, repeated every subsequent stage record and matched the
final native checkpoint exactly. Fixed sites stayed put. The two
moving grids at each resolution reached the same peak relative
volume change, max |N³V − 1|, to the precision shown. Removing the
joint boost (2, −1, 1/2) gave the following maxima.

| Grid | Peak volume change | Normalized L₁ difference | Plane path difference |
| --- | ---: | ---: | ---: |
| 8³ | 8.337% | 7.04 × 10⁻¹⁴ | 1.26 × 10⁻¹⁵ |
| 16³ | 10.917% | 2.95 × 10⁻¹⁴ | 2.18 × 10⁻¹⁵ |

The table gives extrema over all three histories, including both
predictor and corrector stages. The final row uses only accepted
corrector transfers to account for the change in integrated magnetic
energy, normalized by initial total energy.

| Measurement | 8³ | 16³ |
| --- | ---: | ---: |
| Stages | 768 | 1,536 |
| Minimum density | 0.49467 | 0.26163 |
| Minimum pressure | 0.69472 | 0.56254 |
| Minimum timestep limit / actual step | 1.72988 | 1.67488 |
| Maximum normalized gas budget error | 2.90 × 10⁻¹⁵ | 1.09 × 10⁻¹⁴ |
| Maximum normalized mean-field error | 4.33 × 10⁻¹⁵ | 1.41 × 10⁻¹⁴ |
| Maximum geometric conservation residual | 2.08 × 10⁻¹⁷ | 1.08 × 10⁻¹⁷ |
| Maximum projection residual | 9.986 × 10⁻¹² | 9.999 × 10⁻¹² |
| Maximum normalized corrector S21 residual | 8.36 × 10⁻¹⁷ | 7.28 × 10⁻¹⁷ |

The fixed runs reported 11,436 and 43,560 face reconstruction
fallbacks at 8³ and 16³ respectively. Each moving run reported
11,468 and 43,460 at the corresponding resolutions.

## Differences from Athena++ at the same resolution

The conservative overlay closed the source and target volumes.
The spatial columns give absolute volume-weighted L₁ differences
in the code units of the fixture. The last column sums absolute
magnetic-energy differences over Fourier shells. The boost gives
the same values as planes to the precision shown.

| Grid | Motion | Density | Pressure | Magnetic vector | Magnetic energy | Gas energy | Magnetic shell sum L₁ |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8³ | Fixed | 0.013594 | 0.47993 | 0.122860 | 0.91033 | 0.76134 | 0.10128 |
| 8³ | Planes | 0.012709 | 0.45684 | 0.117780 | 0.87039 | 0.72108 | 0.09468 |
| 16³ | Fixed | 0.008337 | 0.22306 | 0.056274 | 0.43842 | 0.35509 | 0.04162 |
| 16³ | Planes | 0.007879 | 0.21682 | 0.054197 | 0.42167 | 0.34369 | 0.03947 |

The fixed and unboosted moving magnetic vectors differed from one
another by 0.006891 at 8³ and 0.003194 at 16³ in the same norm.
The moving field's central inversion residuals were 1.83 × 10⁻¹⁵
and 2.12 × 10⁻¹⁵. At 16³ the spatial L₁ errors fell with motion
even as the signed mean magnetic-energy difference from CT grew
from +0.041595 to +0.042048. The full record includes every
component, signed mean and shell.

## Native divergence at 0.02

Each entry gives the volume-weighted RMS of the native divergence
in field per unit length followed by the RMS after local scaling
by the C03 equivalent cell radius and field magnitude.

| Grid | Motion | Least-squares trace | Arithmetic faces | Limited faces |
| --- | --- | ---: | ---: | ---: |
| 8³ | Fixed | 0.19296 / 0.001520 | 0.19296 / 0.001520 | 0.31876 / 0.003036 |
| 8³ | Planes | 0.20664 / 0.001669 | 0.21088 / 0.001705 | 0.33492 / 0.003241 |
| 16³ | Fixed | 0.14571 / 0.000588 | 0.14571 / 0.000588 | 0.21776 / 0.000950 |
| 16³ | Planes | 0.14435 / 0.000590 | 0.14141 / 0.000573 | 0.23560 / 0.001024 |

All three raw measures rose with motion at 8³. At 16³ the raw
least-squares and arithmetic-face measures fell by 0.93% and 2.95%
while the limited-face measure rose by 8.19%. Local scaling
reversed the sign of the least-squares change at 16³. The CT
reference uses its own staggered operator, with RMS 4.01 × 10⁻¹⁴
and 1.28 × 10⁻¹³ at 8³ and 16³ respectively.

The coordinate planes preserve connectivity. Arbitrary Voronoi
motion and paper-level validation remain open. The 64³ C03 limits
and earlier failures stand unchanged.

    python3 -B live_blast.py rows --through 8
    python3 -B live_blast.py rows --through 16
