# A magnetic field in the gas box: results

The rules are in [PROTOCOL.md](PROTOCOL.md). They were written on 30 December 2026, after the two boxes of this project and before the two of AREPO.

**The first comparison fails.** All limits on the boxes of this project hold, but three of thirteen against AREPO do not.
In thin gas the field is up to 1.7 times too strong. There the right answer is known without any code, and AREPO has it.

On 1 January 2027 the [local curl trial](thin/README.md) reduced
the thin-gas excess at z = 3 but triggered the magnetic pressure
guard at 32³ before z = 0. No 64³ trial followed. The original
results and limits below are unchanged.

The [divided periodic gas comparison](divided/README.md) tests the opt-in
MPI path on a small gas box. The external limits below are unchanged.

The [dark gravity clock study](clocks/README.md) uses small manufactured
boxes to test the driver and restart files. The comparisons below used the
shared clock and retain their original limits.

## The boxes of this project

<!-- replay: python3 tables.py own -->

| Quantity | 32³ | 64³ | Limit | Holds |
|---|---:|---:|---:|---|
| Heat against the box without a field | 0.26% | 0.06% | 1% | yes |
| Mass of the largest halo against the same | 0.76% | 0.08% | 1% | yes |
| Energy equation, open part over kinetic energy | 0.47% | 0.12% | 2% | yes |
| Energy of the field against its account | 1.31% | 0.06% | 3% | yes |
| Change of the gas mass | 0e+00 | 2e-12 | 1e-10 | yes |
| Largest change of the median field from 32³ to 64³ below the mean density | | 20% | 25% | yes |

## Against AREPO at 64³

Sizes of the field over its seed. The bins hold gas of one density over the mean, and the numbers are medians by mass.

<!-- replay: python3 tables.py arepo -->

| | This program | AREPO | Factor | Limit | Holds |
|---|---:|---:|---:|---:|---|
| Density 0.032 to 0.1 | 0.396 | 0.23 | 1.72 | 1.25 | **no** |
| Density 0.1 to 0.32 | 0.64 | 0.412 | 1.55 | 1.25 | **no** |
| Density 0.32 to 1 | 1.1 | 0.992 | 1.11 | 1.25 | yes |
| Density 1 to 3.2 | 2.12 | 2.7 | 1.28 | 1.6 | yes |
| Density 3.2 to 10 | 5.15 | 7.07 | 1.37 | 1.6 | yes |
| Density 10 to 32 | 13.1 | 17.3 | 1.33 | 2.0 | yes |
| Density 32 to 1e+02 | 27.7 | 41 | 1.48 | 2.0 | yes |
| Density 1e+02 to 3.2e+02 | 49.8 | 102 | 2.04 | 2.0 | **no** |
| Density 3.2e+02 to 1e+03 | 83.4 | 223 | 2.67 | 3.0 | yes |
| Density 1e+03 to 3.2e+03 | 152 | 449 | 2.95 | 3.0 | yes |
| Density 3.2e+03 to 1e+04 | 314 | 930 | 2.97 | 3.0 | yes |
| Mean by volume | 1.51 | 1.49 | 1.01 | 1.25 | yes |
| Mean by mass in the largest halo | 194 | 467 | 2.40 | 4.0 | yes |

h|∇·b| over |b| is 0.16 with a linear fit and 0.16 with the fluxes through the faces in this program, and 0.13 in AREPO with its own estimate.

## Who is right in thin gas

The dark matter of the voids has not folded yet. A field that is frozen into it follows from where the particles started: with the place q on the first lattice and x now,
b = (∂x/∂q) b₀ / det(∂x/∂q). [frozen.py](frozen.py) computes this from the particles of the AREPO run, whose names tell where they started. The gas of the voids moves with the dark matter.

<!-- replay: python3 tables.py frozen -->

| Density over the mean | Exact, 32³ | This program | AREPO | Exact, 64³ | This program | AREPO |
|---|---:|---:|---:|---:|---:|---:|
| 0.032 to 0.1 | 0.23 | 0.49 | 0.25 | 0.21 | 0.40 | 0.23 |
| 0.1 to 0.32 | 0.41 | 0.67 | 0.42 | 0.41 | 0.64 | 0.41 |
| 0.32 to 1 | 0.87 | 1.07 | 0.85 | 1.03 | 1.10 | 0.99 |

AREPO follows the exact field within 11% in all six cases. This program is 1.6 to 2.2 times too high in the two thinnest bins and improves only slowly with the grid.
