# A field that the gas carries along

**Registered 29 December 2026 before the first run on a galaxy.** The [settled discs](SETTLED.md)
showed that cells of 48 pc can hold the starting field. Here the field evolves. The gas moves, stretches
and compresses it, and **the field does not act on the gas**. In the settled runs its pressure
stayed below 0.4% of the gas pressure. This is a first step towards the matched magnetic pair of
[#486](https://github.com/arm2arm/openmhd-rs-/issues/486), and it does not replace it.

## The scheme

[`Carried`](../../../../crates/galaxy-sim/src/magnetic/carried.rs) keeps a vector potential A at the centre of
every gas cell. After a gas step the way of the gas is followed back from the new centre x to X(x), with
Heun's rule and the velocities and their gradients before and after the step. With ξ = X − x,

A′ᵢ(x) = Aᵢ(X) − Σ ξₖ ∂ₗAₖ(X) ∂ᵢXₗ.

This is the exact law ∇X · A(X) of ideal induction, less the gradient of ξ · A(X), which leaves B = ∇ × A as it is.
To first order the change is the electric field of ideal MHD. A(X) and its slopes come from the
quadratic fit over two rings of neighbours that also gives B. Where a cell splits or merges, the same fit gives A
at the new centres. A value read between the centres may leave the range of the cell and
its neighbours by 5% of that range. Cells without a field get none below 10⁻⁸ of the largest
A. Cells at a wall hold none, and a run stops if more than 10⁻⁴ of the largest A comes next to them.

This is a scheme of this project. It is not the one of [Springel, Mayer & Pakmor (2026)](https://arxiv.org/abs/2609.35989), it has no
cleaning, and it does not use the periodic magnetic solver of this repository.

## Tests with known answers

They run in CI as `magnetic::carried::tests`. The error is Σ V|B − B exact| / Σ V|B exact|. The last column is the
error when the exact potential is put on the same mesh, so it belongs to the cells and the fit.

| Test | Cells | Followed field | Exact potential |
| --- | ---: | ---: | ---: |
| Vortex that winds the field, sites follow the gas | 16³ / 24³ / 36³ | 75% / 45% / 24% | 65% / 35% / 18% |
| The same, sites at rest | 16³ / 24³ / 36³ | 73% / 41% / 21% | 66% / 36% / 18% |
| Collapse to half of the volume, sites follow the gas | 24³ / 36³ | 41% / 21% | 35% / 17% |
| The same, sites at rest | 24³ / 36³ | 70% / 41% | 53% / 28% |
| Vortex in the gas solver, 539 splits, 125 mergers | 20³ | 42% | 38% |

The fields in these tests are only a few cells wide, which is why the errors are large. They fall with order 1.5 to 1.7 in the
cell size, and they do not depend on the number of steps. The gas is the same to the last bit with and
without the field, and so is a run that goes on from its files.

## Runs

`carried_thermal` and `carried_kinetic` start from the refined states at 100 Myr of the runs at `5626b0726`, put the
starting field of the settled runs on them (R = 9 kpc, H = 0.6 kpc, peak 0.1 μG) and follow it for 5 Myr.

1. A trial of the thermal galaxy with cells of 100 pc. It is too coarse to hold the field and has no limit on it.
   It has to reach 5 Myr with the same gas as before.
2. Then the thermal and the kinetic galaxy with cells of 48 pc.

**Added 29 December 2026, 12:19 UTC, when the 100 pc trial had passed and both 48 pc runs had shown only their start.**

3. If every check of both 48 pc runs passes, both galaxies with cells of 40 pc, from the refined states of the 40 pc
   runs at `5626b0726`, with the same program and limits.

The growth of the magnetic energy is E/E₀ − 1, with the E₀ of the same run at its start. **It counts as settled for a galaxy if the
values at 5 Myr for 48 and 40 pc differ by at most 0.02.** Otherwise it still depends on the cells. The peak is the value of a
single cell and has no such rule.

## Limits, checked at the start and at every fourth step

- Every cell in the field has a quadratic fit for B.
- Σ V h|∇·B| / Σ V|B| is at most 0.1 with a linear fit and with the fluxes through the faces.
- At most 1% of the magnetic energy is in cells where the magnetic pressure exceeds a tenth of the gas pressure. A
  run stops there, because the gas would feel the field.
- The total mass changes by less than 10⁻¹¹.
- **At the end the gas has the same bytes as in the settled run without a field.**

The energy, the peak, the part of the energy around the axis and its spread away from the plane are results and have no
limit. No exact answer is known for them. The runs with 40 pc show how far they depend on the cells.

## Results

All runs are from `fda675976` on 29 December 2026. **Every check of all five passes, and at 5 Myr the gas has the same bytes
as without a field.** Logs: thermal with [100](carried/thermal-100.txt), [48](carried/thermal-48.txt) and
[40 pc](carried/thermal-40.txt), kinetic with [48](carried/kinetic-48.txt) and [40 pc](carried/kinetic-40.txt).
The [reader](carried/report.py) computes each verdict again from the printed
measurements and stops if it differs from the one of the run.

<!-- replay: python3 carried/report.py --growth -->
| Model | Size (pc) | Checks passed | Same gas | Growth at 5 Myr | Peak (μG) | Around the axis | Largest magnetic / gas pressure at any check |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| thermal | 100 | 6 of 6 | yes | +19.66% | 0.2668 | 96.69% | 0.0083 |
| thermal | 48 | 12 of 12 | yes | +23.05% | 0.6435 | 95.38% | 0.0420 |
| thermal | 40 | 15 of 15 | yes | +24.61% | 0.8139 | 94.78% | 0.1100 |
| kinetic | 48 | 12 of 12 | yes | +19.26% | 0.4036 | 98.70% | 0.0520 |
| kinetic | 40 | 14 of 14 | yes | +19.29% | 0.4849 | 98.77% | 0.0384 |

**By the rule set before the runs the growth counts as settled in both galaxies:**

<!-- replay: python3 carried/report.py --sizes -->
| Model | Growth, 48 pc | Growth, 40 pc | Difference (points) | At most 2 points |
| --- | ---: | ---: | ---: | --- |
| thermal | +23.05% | +24.61% | +1.56 | yes |
| kinetic | +19.26% | +19.29% | +0.03 | yes |

- **Kinetic: the growth does not depend on the cells here.** At every check the two sizes differ by at most 0.05 points.
- **Thermal: it passes, but it has not converged.** The difference is below 0.15 points up to 3.7 Myr and then rises to 1.56.
  At that pace it passes 2 points soon after 5 Myr. From 100 to 48 pc the growth rises by 3.4 points and from 48 to 40 pc,
  a much smaller step, by another 1.6. An error that falls with the cell size would shrink faster. The true growth is
  probably larger than 24.6%, and these runs do not say by how much.
- **The peak depends on the cells** in both galaxies. In the thermal one it is 0.27, 0.64 and 0.81 μG with 100, 48 and 40 pc.
- **The field stays in the disc.** At 5 Myr less than 0.002% of the magnetic energy is more than 1 kpc from the plane with 48 and 40 pc.
- **Its force starts to matter in a few cells of the thermal galaxy.** With 40 pc the magnetic pressure reaches 0.11 of the gas
  pressure at 5 Myr. Cells above a tenth hold 0.001% of the magnetic energy, and the limit is 1%. At all other checks of all runs
  no cell is above a tenth. A longer thermal run needs the force of the field on the gas.

Growth against time. The thermal galaxy, with the values for 100 and 40 pc interpolated between their checks:

<!-- replay: python3 carried/report.py --history thermal -->
| Time (Myr) | 100 pc | 48 pc | 40 pc |
| ---: | ---: | ---: | ---: |
| 0.00 | +0.00% | +0.00% | +0.00% |
| 0.88 | +1.60% | +1.60% | +1.68% |
| 1.64 | +3.36% | +3.33% | +3.43% |
| 2.16 | +4.99% | +4.85% | +4.93% |
| 2.61 | +6.54% | +6.47% | +6.53% |
| 3.01 | +8.31% | +8.24% | +8.29% |
| 3.37 | +9.93% | +10.21% | +10.28% |
| 3.70 | +11.69% | +12.32% | +12.46% |
| 4.06 | +13.66% | +14.94% | +15.28% |
| 4.43 | +15.85% | +17.94% | +18.66% |
| 4.77 | +18.10% | +20.87% | +22.09% |
| 5.00 | +19.66% | +23.05% | +24.61% |

The kinetic galaxy, with the values for 40 pc interpolated:

<!-- replay: python3 carried/report.py --history kinetic -->
| Time (Myr) | 48 pc | 40 pc |
| ---: | ---: | ---: |
| 0.00 | +0.00% | +0.00% |
| 0.57 | +1.75% | +1.77% |
| 1.21 | +3.81% | +3.84% |
| 1.80 | +5.85% | +5.88% |
| 2.35 | +7.88% | +7.89% |
| 2.80 | +9.60% | +9.61% |
| 3.27 | +11.53% | +11.55% |
| 3.75 | +13.58% | +13.60% |
| 4.11 | +15.15% | +15.19% |
| 4.46 | +16.74% | +16.79% |
| 4.82 | +18.42% | +18.47% |
| 5.00 | +19.26% | +19.29% |

### All checks

Thermal, 48 pc:

<!-- replay: python3 carried/report.py thermal-48 -->
| Time (Myr) | Cells | Energy (10⁴³ J) | Growth | Peak (μG) | Around the axis | Beyond 0.6 / 1 kpc from the plane | Magnetic / gas pressure | Divergence, fit / faces | Pass |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- | --- |
| 0.00 | 3,308,042 | 6.7632 | +0.00% | 0.0996 | 99.83% | 0.0060% / 0.00000% | 0.0002 | 0.0258 / 0.0271 | yes |
| 0.88 | 3,349,311 | 6.8716 | +1.60% | 0.1024 | 99.77% | 0.0070% / 0.00000% | 0.0015 | 0.0245 / 0.0259 | yes |
| 1.64 | 3,399,778 | 6.9882 | +3.33% | 0.1059 | 99.57% | 0.0144% / 0.00001% | 0.0023 | 0.0252 / 0.0268 | yes |
| 2.16 | 3,449,266 | 7.0915 | +4.85% | 0.1496 | 99.32% | 0.0216% / 0.00004% | 0.0050 | 0.0260 / 0.0276 | yes |
| 2.61 | 3,497,221 | 7.2007 | +6.47% | 0.1831 | 99.02% | 0.0289% / 0.00009% | 0.0077 | 0.0268 / 0.0284 | yes |
| 3.01 | 3,543,193 | 7.3203 | +8.24% | 0.2636 | 98.67% | 0.0378% / 0.00020% | 0.0096 | 0.0275 / 0.0291 | yes |
| 3.37 | 3,587,001 | 7.4537 | +10.21% | 0.3295 | 98.25% | 0.0452% / 0.00031% | 0.0161 | 0.0282 / 0.0299 | yes |
| 3.70 | 3,629,014 | 7.5967 | +12.32% | 0.4300 | 97.79% | 0.0523% / 0.00049% | 0.0271 | 0.0289 / 0.0306 | yes |
| 4.06 | 3,670,743 | 7.7737 | +14.94% | 0.5078 | 97.20% | 0.0602% / 0.00070% | 0.0214 | 0.0297 / 0.0315 | yes |
| 4.43 | 3,713,304 | 7.9764 | +17.94% | 0.4976 | 96.52% | 0.0704% / 0.00096% | 0.0246 | 0.0308 / 0.0325 | yes |
| 4.77 | 3,755,349 | 8.1749 | +20.87% | 0.5405 | 95.86% | 0.0773% / 0.00124% | 0.0284 | 0.0317 / 0.0335 | yes |
| 5.00 | 3,795,397 | 8.3220 | +23.05% | 0.6435 | 95.38% | 0.0798% / 0.00147% | 0.0420 | 0.0324 / 0.0342 | yes |

Thermal, 40 pc:

<!-- replay: python3 carried/report.py thermal-40 -->
| Time (Myr) | Cells | Energy (10⁴³ J) | Growth | Peak (μG) | Around the axis | Beyond 0.6 / 1 kpc from the plane | Magnetic / gas pressure | Divergence, fit / faces | Pass |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- | --- |
| 0.00 | 5,258,723 | 6.8305 | +0.00% | 0.0998 | 99.90% | 0.0017% / 0.00000% | 0.0002 | 0.0192 / 0.0208 | yes |
| 0.71 | 5,317,989 | 6.9209 | +1.32% | 0.1020 | 99.86% | 0.0029% / 0.00000% | 0.0015 | 0.0182 / 0.0198 | yes |
| 1.38 | 5,389,456 | 7.0184 | +2.75% | 0.1048 | 99.74% | 0.0061% / 0.00000% | 0.0019 | 0.0188 / 0.0205 | yes |
| 1.89 | 5,463,502 | 7.1093 | +4.08% | 0.1175 | 99.57% | 0.0103% / 0.00001% | 0.0032 | 0.0195 / 0.0213 | yes |
| 2.29 | 5,535,779 | 7.1948 | +5.33% | 0.1619 | 99.38% | 0.0147% / 0.00002% | 0.0069 | 0.0202 / 0.0221 | yes |
| 2.65 | 5,604,609 | 7.2874 | +6.69% | 0.1995 | 99.13% | 0.0192% / 0.00004% | 0.0122 | 0.0209 / 0.0228 | yes |
| 2.95 | 5,668,555 | 7.3771 | +8.00% | 0.2700 | 98.87% | 0.0234% / 0.00006% | 0.0155 | 0.0214 / 0.0233 | yes |
| 3.24 | 5,729,632 | 7.4798 | +9.51% | 0.3312 | 98.54% | 0.0273% / 0.00010% | 0.0216 | 0.0220 / 0.0239 | yes |
| 3.50 | 5,787,955 | 7.5863 | +11.07% | 0.4178 | 98.18% | 0.0302% / 0.00016% | 0.0262 | 0.0225 / 0.0245 | yes |
| 3.78 | 5,845,944 | 7.7177 | +12.99% | 0.5337 | 97.71% | 0.0339% / 0.00021% | 0.0355 | 0.0231 / 0.0251 | yes |
| 4.05 | 5,904,176 | 7.8653 | +15.15% | 0.5892 | 97.17% | 0.0374% / 0.00028% | 0.0354 | 0.0238 / 0.0259 | yes |
| 4.33 | 5,963,229 | 8.0358 | +17.65% | 0.6212 | 96.55% | 0.0404% / 0.00035% | 0.0403 | 0.0247 / 0.0267 | yes |
| 4.60 | 6,022,834 | 8.2152 | +20.27% | 0.6352 | 95.88% | 0.0425% / 0.00042% | 0.0464 | 0.0254 / 0.0276 | yes |
| 4.87 | 6,082,835 | 8.4167 | +23.22% | 0.7562 | 95.13% | 0.0456% / 0.00055% | 0.0494 | 0.0264 / 0.0285 | yes |
| 5.00 | 6,136,663 | 8.5115 | +24.61% | 0.8139 | 94.78% | 0.0452% / 0.00055% | 0.1100 | 0.0266 / 0.0288 | yes |

Kinetic, 48 pc:

<!-- replay: python3 carried/report.py kinetic-48 -->
| Time (Myr) | Cells | Energy (10⁴³ J) | Growth | Peak (μG) | Around the axis | Beyond 0.6 / 1 kpc from the plane | Magnetic / gas pressure | Divergence, fit / faces | Pass |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- | --- |
| 0.00 | 3,313,934 | 6.7625 | +0.00% | 0.0996 | 99.83% | 0.0061% / 0.00000% | 0.0003 | 0.0258 / 0.0271 | yes |
| 0.57 | 3,343,875 | 6.8806 | +1.75% | 0.1038 | 99.83% | 0.0062% / 0.00000% | 0.0004 | 0.0242 / 0.0256 | yes |
| 1.21 | 3,381,631 | 7.0204 | +3.81% | 0.1102 | 99.79% | 0.0111% / 0.00000% | 0.0005 | 0.0240 / 0.0256 | yes |
| 1.80 | 3,423,427 | 7.1580 | +5.85% | 0.1170 | 99.73% | 0.0186% / 0.00000% | 0.0033 | 0.0240 / 0.0257 | yes |
| 2.35 | 3,467,729 | 7.2953 | +7.88% | 0.1241 | 99.65% | 0.0297% / 0.00001% | 0.0087 | 0.0240 / 0.0259 | yes |
| 2.80 | 3,508,403 | 7.4117 | +9.60% | 0.1711 | 99.56% | 0.0407% / 0.00002% | 0.0115 | 0.0241 / 0.0261 | yes |
| 3.27 | 3,550,139 | 7.5424 | +11.53% | 0.1917 | 99.43% | 0.0551% / 0.00004% | 0.0142 | 0.0242 / 0.0264 | yes |
| 3.75 | 3,591,396 | 7.6806 | +13.58% | 0.2892 | 99.27% | 0.0724% / 0.00008% | 0.0157 | 0.0245 / 0.0268 | yes |
| 4.11 | 3,628,948 | 7.7872 | +15.15% | 0.3428 | 99.13% | 0.0828% / 0.00012% | 0.0172 | 0.0247 / 0.0271 | yes |
| 4.46 | 3,664,914 | 7.8944 | +16.74% | 0.3758 | 98.98% | 0.0916% / 0.00017% | 0.0388 | 0.0249 / 0.0275 | yes |
| 4.82 | 3,701,346 | 8.0083 | +18.42% | 0.4151 | 98.80% | 0.1039% / 0.00022% | 0.0360 | 0.0252 / 0.0278 | yes |
| 5.00 | 3,730,642 | 8.0651 | +19.26% | 0.4036 | 98.70% | 0.1077% / 0.00025% | 0.0520 | 0.0253 / 0.0281 | yes |

Kinetic, 40 pc:

<!-- replay: python3 carried/report.py kinetic-40 -->
| Time (Myr) | Cells | Energy (10⁴³ J) | Growth | Peak (μG) | Around the axis | Beyond 0.6 / 1 kpc from the plane | Magnetic / gas pressure | Divergence, fit / faces | Pass |
| ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- | --- |
| 0.00 | 5,270,567 | 6.8302 | +0.00% | 0.0997 | 99.90% | 0.0018% / 0.00000% | 0.0003 | 0.0192 / 0.0208 | yes |
| 0.44 | 5,311,605 | 6.9235 | +1.37% | 0.1029 | 99.90% | 0.0018% / 0.00000% | 0.0004 | 0.0181 / 0.0197 | yes |
| 1.04 | 5,367,151 | 7.0530 | +3.26% | 0.1087 | 99.87% | 0.0037% / 0.00000% | 0.0005 | 0.0180 / 0.0197 | yes |
| 1.52 | 5,426,796 | 7.1653 | +4.91% | 0.1140 | 99.83% | 0.0064% / 0.00000% | 0.0022 | 0.0180 / 0.0198 | yes |
| 1.98 | 5,488,487 | 7.2749 | +6.51% | 0.1192 | 99.78% | 0.0100% / 0.00000% | 0.0072 | 0.0180 / 0.0200 | yes |
| 2.36 | 5,547,399 | 7.3720 | +7.93% | 0.1246 | 99.73% | 0.0142% / 0.00000% | 0.0130 | 0.0180 / 0.0201 | yes |
| 2.79 | 5,609,143 | 7.4854 | +9.59% | 0.1621 | 99.64% | 0.0201% / 0.00001% | 0.0231 | 0.0182 / 0.0204 | yes |
| 3.20 | 5,670,231 | 7.5981 | +11.24% | 0.2089 | 99.54% | 0.0274% / 0.00002% | 0.0220 | 0.0183 / 0.0206 | yes |
| 3.55 | 5,728,138 | 7.6987 | +12.71% | 0.2493 | 99.43% | 0.0336% / 0.00003% | 0.0205 | 0.0185 / 0.0209 | yes |
| 3.88 | 5,783,561 | 7.7981 | +14.17% | 0.3393 | 99.30% | 0.0396% / 0.00004% | 0.0257 | 0.0186 / 0.0212 | yes |
| 4.22 | 5,838,383 | 7.9031 | +15.71% | 0.4099 | 99.15% | 0.0453% / 0.00006% | 0.0251 | 0.0189 / 0.0215 | yes |
| 4.57 | 5,894,755 | 8.0136 | +17.33% | 0.4660 | 98.98% | 0.0539% / 0.00011% | 0.0326 | 0.0192 / 0.0219 | yes |
| 4.91 | 5,949,832 | 8.1185 | +18.86% | 0.4583 | 98.82% | 0.0608% / 0.00013% | 0.0384 | 0.0194 / 0.0222 | yes |
| 5.00 | 5,989,640 | 8.1478 | +19.29% | 0.4849 | 98.77% | 0.0589% / 0.00012% | 0.0320 | 0.0195 / 0.0223 | yes |
