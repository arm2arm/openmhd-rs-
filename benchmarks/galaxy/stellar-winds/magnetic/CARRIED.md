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
limit. No exact answer is known for them. A run at 40 pc would have to show how far they depend on the cells.

## Results with cells of 100 and 48 pc

All runs are from `fda675976` on 29 December 2026. **Every check of all three passes, and at 5 Myr the gas has the same bytes
as without a field.** Logs: [thermal, 100 pc](carried/thermal-100.txt), [thermal, 48 pc](carried/thermal-48.txt),
[kinetic, 48 pc](carried/kinetic-48.txt). The [reader](carried/report.py) computes each verdict again from the printed
measurements and stops if it differs from the one of the run.

<!-- replay: python3 carried/report.py --growth -->
| Model | Size (pc) | Checks passed | Same gas | Growth at 5 Myr | Peak (μG) | Around the axis | Largest magnetic / gas pressure at any check |
| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| thermal | 100 | 6 of 6 | yes | +19.66% | 0.2668 | 96.69% | 0.0083 |
| thermal | 48 | 12 of 12 | yes | +23.05% | 0.6435 | 95.38% | 0.0420 |
| kinetic | 48 | 12 of 12 | yes | +19.26% | 0.4036 | 98.70% | 0.0520 |

- **The two sizes agree at first and then part.** Up to 3.4 Myr the thermal growths differ by at most 0.3 points, and at 5 Myr by 3.4.
  The trial was known to be too coarse, so this does not say how good 48 pc is. The 40 pc runs have to.
- **The peak depends on the cells.** At 5 Myr it is 2.4 times larger with 48 pc than with 100 pc.
- **The field stays in the disc.** At 5 Myr less than 0.002% of the magnetic energy is more than 1 kpc from the plane with 48 pc.
- **Its force could still be left out.** No cell at any check had a magnetic pressure above a tenth of the gas pressure. The largest
  ratio rises, though, to 0.04 and 0.05, so a much longer run could reach the limit.

Growth in the thermal galaxy. The values for 100 pc are interpolated between its checks:

<!-- replay: python3 carried/report.py --history thermal -->
| Time (Myr) | 100 pc | 48 pc |
| ---: | ---: | ---: |
| 0.00 | +0.00% | +0.00% |
| 0.88 | +1.60% | +1.60% |
| 1.64 | +3.36% | +3.33% |
| 2.16 | +4.99% | +4.85% |
| 2.61 | +6.54% | +6.47% |
| 3.01 | +8.31% | +8.24% |
| 3.37 | +9.93% | +10.21% |
| 3.70 | +11.69% | +12.32% |
| 4.06 | +13.66% | +14.94% |
| 4.43 | +15.85% | +17.94% |
| 4.77 | +18.10% | +20.87% |
| 5.00 | +19.66% | +23.05% |

The 48 pc runs in full, thermal:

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

Kinetic:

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

**Both 40 pc runs started on 29 December 2026 at 13:43 UTC.** Until they end, how far the growth depends on the cells is open.
