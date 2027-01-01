# The gas excess is concentrated inside the matched haloes

At 64³, within **200 physical kpc/h**, the median OpenMHD halo
contains **1.60 times** the AREPO gas mass and **1.01 times** its
dark mass. Within **800 kpc/h** those ratios fall to **1.028** and
**1.001**. Gas has lower mean specific thermal energy in the median
comparison. These are medians of individual ratios at redshift 1.5.

[![Gas fraction differences for eight matched groups in fixed physical spheres](evidence/profiles.svg)](evidence/profiles.svg)

[Protocol and reader correction](RADIAL.md) · [Measured differences](evidence/profiles.json) ·
[Workflow records](evidence/receipts.json) · [Replay](REPLAY.md#common-physical-radii)

The [controlled work experiment](work/README.md) subsequently
reduced the gas-fraction gap in all eight 200 kpc/h spheres when
gravitational work on transported gas was omitted. The modified
runs failed energy conservation at both resolutions.

## What changes with radius

The eight independently matched pairs come from the [64 / 512 dark
member selection](README.md#which-groups-correspond). In each pair
and at each resolution, use only the dark IDs shared across the codes
to find two corresponding centres of mass. Around each centre, sum
all enclosed gas and dark mass regardless of group membership.
Use each gas cell's centre and full mass. Convert physical radii to
comoving distances at the actual scale factors 0.4 and 0.3993654.
The small time offset remains in the comparison.

Define F as enclosed gas mass divided by enclosed total mass and
then by Ωb/Ωm = 0.0482/0.308. Each difference below is OpenMHD F
minus AREPO F. All medians in the table use eight pairs. The last
column singles out the only shared pair at 100 / 800 dark members.

| Radius (physical kpc/h) | Median difference 32³ | Median difference 64³ | Range at 64³ | Positive at 64³ | Higher-cut pair at 64³ |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 50  | 0.000 | +0.415 | −0.043 to +0.544 | 7/8 | +0.327 |
| 100 | +0.565 | +0.439 | +0.205 to +0.554 | 8/8 | +0.427 |
| 200 | +0.627 | +0.316 | +0.217 to +0.383 | 8/8 | +0.312 |
| 400 | +0.489 | +0.119 | +0.044 to +0.152 | 8/8 | +0.121 |
| 800 | +0.109 | +0.023 | −0.005 to +0.089 | 6/8 | +0.013 |

At 32³ only one 50 kpc/h sphere contains gas centres in both codes.
Zero enclosed gas produces F = 0 if dark mass is present. The zero
median there is a sampling limitation. At 64³ all eight pairs contain
gas at every measured radius.

## Mass and thermal energy

The columns below give median OpenMHD / AREPO ratios at 64³. Specific
thermal energy is the sum of the gas internal energy divided by gas
mass in the sphere. The signed work debt in OpenMHD remains separate
from heat. Ratios compare like quantities within individual pairs.

| Radius (physical kpc/h) | Gas mass | Dark mass | Specific thermal energy |
| ---: | ---: | ---: | ---: |
| 50  | 3.6102 | 1.1597 | 0.6470 |
| 100 | 2.5439 | 1.1061 | 0.7156 |
| 200 | 1.5992 | 1.0104 | 0.8382 |
| 400 | 1.1532 | 1.0003 | 0.9428 |
| 800 | 1.0284 | 1.0005 | 0.9592 |

At 200 kpc/h on the coarser grid the three ratios are 4.6644,
1.0482 and 0.4233. The gas discrepancy shrinks with refinement.
At both 200 and 400 kpc/h the sign of the fraction difference
holds for all eight pairs at both resolutions when changing to
gas sites, centring on the full dark group, or doing both. At
200 kpc/h the four fine-grid medians range from +0.308 to +0.321.
The earlier nearest-particle assignment cannot by itself explain
the sign. Two resolutions and a single volume do not isolate the
physical cause or demonstrate convergence.

## Evidence and thermal accounting

The [OpenMHD 32³](evidence/radial-native-32.json),
[OpenMHD 64³](evidence/radial-native-64.json),
[AREPO 32³](evidence/radial-ref-32.json) and
[AREPO 64³](evidence/radial-ref-64.json) records contain cumulative
and shell masses in 10¹⁰ solar masses/h, physical specific thermal
energy in (km/s)² and energies in their product. Positions are
comoving Mpc/h. Each sphere is an independent measurement. Do not
sum masses across overlapping spheres.

Two initial reference extractions failed because the reader assumed
strictly positive reconstructed heat. The HDF5 fields have 28 and
56 exact zeros. The corrected reader counts every cell with its
actual stored energy and rejects negative values. [Eleven controls](evidence/radial-check.json)
passed, including changed zero counts, periodic wrapping, boundary
equality, empty spheres and signed shell sums. The native and
reference analyses verified every sphere's membership by two searches.
The comparison verified the same shared ID digest on both sides.
Nine REANA workflows completed in this follow-up, alongside the
[two rejected attempts](evidence/rejected.json). No simulation
or physics settings changed.
