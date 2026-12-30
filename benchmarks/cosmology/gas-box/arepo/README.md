# The gas box against AREPO: results

The limits are in [PROTOCOL.md](PROTOCOL.md) and were written before AREPO ran. State of 29 December 2026.

**The two codes are not in agreement by the registered rule.** At 64³ without joining and splitting of cells, five of seven limits hold. The mass of the largest halo
and its temperature miss theirs. The pair with joining and splitting has no verdict, because the [refined box](../refinement/README.md) of this program was withdrawn at 32³.

<!-- replay: python3 tables.py limits -->

| Difference at z = 0 | 64³ | Limit | 32³ | 32³, cells joined and split |
|---|---:|---:|---:|---:|
| Power of all matter, k below a quarter of the Nyquist wavenumber | 1.8% | 2% | 2.2% | 2.0% |
| Power of the gas, k < 0.4 h/Mpc | 2.3% | 5% | 10.6% | 8.7% |
| M200 of the largest halo | **7.7%** | 5% | 2.0% | 0.8% |
| Its gas over the cosmic share | 3.3% | 5% | 43.4% | 45.5% |
| Its temperature | **12.9%** | 10% | 81.5% | 141.3% |
| Mean temperature by mass | 7.4% | 10% | 26.3% | 156.1% |
| Number of halos with at least 100 particles | 5.6% | 10% | 0.0% | 3.3% |

Only the column for 64³ decides. Numbers: [64³](rows/arepo-64.json), [32³](rows/arepo-32.json), [32³ refined](rows/arepo-refined-32.json).

<!-- replay: python3 tables.py numbers -->

| At z = 0, no joining or splitting | This program, 32³ | AREPO, 32³ | This program, 64³ | AREPO, 64³ |
|---|---:|---:|---:|---:|
| Mean temperature by mass, million K | 1.76 | 2.22 | 2.43 | 2.61 |
| Temperature of the median cell, million K | 0.12 | 0.46 | 0.25 | 0.52 |
| Gas mass above 100 000 K | 56% | 69% | 61% | 71% |
| Largest halo, M200 in 1e14 Msun/h | 1.19 | 1.16 | 1.37 | 1.26 |
| Its temperature, million K | 13.8 | 25.0 | 16.0 | 18.0 |
| Its gas over the cosmic share | 92% | 52% | 91% | 88% |
| Halos with at least 100 particles | 29 | 29 | 178 | 168 |
| Cell masses over the mean | 0.02 to 18.0 | 0.14 to 3.1 | 0.03 to 69.1 | 0.13 to 3.3 |

## Where the codes part

**In dense gas.** The table gives the share of the gas mass and its mean temperature in million K at 64³. AREPO has 3.8% of its gas above 1 000 times the mean density
and this program 13.6%, and the gas of AREPO there is more than twice as hot.

<!-- replay: python3 tables.py density -->

| Density over the mean | This program, share | Temperature | AREPO, share | Temperature |
|---|---:|---:|---:|---:|
| 0.1 to 1 | 19.8% | 0.092 | 22.4% | 0.11 |
| 1 to 10 | 25.7% | 0.56 | 33.2% | 0.72 |
| 10 to 100 | 22.7% | 2.2 | 25.7% | 2.7 |
| 100 to 1000 | 16.6% | 5.2 | 13.4% | 8.1 |
| 1000 to 10000 | 11.3% | 7.7 | 3.8% | 18 |
| 10000 to 100000 | 2.3% | 9.6 | 0.0% |  |

In the largest halo the gas of AREPO is 0.16 to 0.65 times as dense inside a quarter of its radius, and denser outside. The dark matter differs by less.

<!-- replay: python3 tables.py halo -->

| Radius over r200 | Gas, AREPO over this program | Dark matter, the same |
|---|---:|---:|
| 0.025 |  | 0.79 |
| 0.040 | 0.16 | 0.61 |
| 0.063 | 0.29 | 1.17 |
| 0.100 | 0.42 | 1.03 |
| 0.159 | 0.56 | 0.98 |
| 0.252 | 0.65 | 1.25 |
| 0.399 | 0.97 | 0.89 |
| 0.632 | 1.06 | 0.93 |
| 1.002 | 1.26 | 1.27 |
| 1.589 | 1.16 | 1.22 |

**In the masses of the cells.** Here the cells drift to 0.03 and 69 times the mean mass. In AREPO they stay between 0.13 and 3.3 without being joined or split.
In this program the heavy cells sit in the dense gas: at 1 000 times the mean density they have several times the mean mass. The
rule that steers the sites is one cause. This program steers a site when it is far from the centre of its cell. Vogelsberger et al. (2012, MNRAS 425, 3024) found that this
moves the mesh out of dense regions, and AREPO steers only cells with a face that is seen under a large angle. In trials at 32³ that rule made the mean mass of the cells almost the same at all
densities. It needs a registration of its own.

**At 32³ the gas of AREPO is not resolved.** Its largest halo keeps half of its gas at 32³ and 88% at 64³. This program has about 91% at both.

Neither result is the truth. This program's own [128³ box](../README.md) has a mean temperature of 2.68 million K, closer to AREPO at 64³ than to itself.

## AREPO with cells joined and split

`arepo-refined-64` finished after this verdict. It has no partner here, because the refined box of this program was withdrawn. Its mean temperature is 2.61 million K, and its largest halo has 1.26e14 Msun/h
at 18.4 million K, with 166 halos. That is what AREPO finds without joining and splitting. Its cells keep 0.22 to 2.2 times the mean mass.

## A new mesh motion

Since 30 December this program steers its cells by the [same kind of rule](../angle/README.md) as AREPO. The mean temperature then differs by 2.3%. The mass and temperature of the largest halo still miss their limits.

## Run time

On one node with 48 cores of the same kind AREPO took 170 s for 32³ and 1 697 s for 64³. This program took 458 s and 5 077 s, about three times as long. AREPO gives each cell its own
time step, and this program moves all of them with the shortest.

## Reading the snapshots

AREPO shifts the box by a random vector while it runs. It takes the shift out of the stored sites, but not out of `CenterOfMass`. The first reading of `arepo-32` therefore put the gas in the wrong
place. `compare.py` removes the shift, which it finds from the sites. The limits and the measures did not change.
