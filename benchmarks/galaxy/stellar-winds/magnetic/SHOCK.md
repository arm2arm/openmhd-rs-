# The magnetic force is unstable in strong fields

The [shock test](HEAT.md#tests-with-known-answers) gave errors that grow with smaller cells. This is a study of the reason, measured on 29 and
30 December 2026. It changed nothing in the solver. The remedy came after it: [damping between cells](DAMPING.md).

**The shock is not the cause.** Gas at rest starts to move by itself in a field that has no force. A disturbance of the size of the cells
grows, and faster in stronger fields. [Heat](HEAT.md) limits the energy that comes from nowhere, but not the motion.

## Gas at rest

A field of constant strength that turns with x, B (0, sin 2πx, cos 2πx), has no force. Time is counted in crossings of a cell by
sound, and speeds in units of the speed of sound. The table has the fastest growth over 20 crossings.

<!-- replay: python3 shock/report.py --rest -->
| Case | Magnetic / gas pressure | Fastest growth by e takes (crossings) | Speed at the end | Energy from nowhere, force alone | Energy of the gas, with heat |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16³ cells | 0.01 | none | 0.0003 | +0.00% | +0.00% |
| 16³ cells | 0.03 | 87 | 0.0027 | +0.01% | -0.02% |
| 16³ cells | 0.06 | 35 | 0.0261 | +0.88% | +0.35% |
| 16³ cells | 0.1 | 24 | 0.0416 | +4.17% | +1.00% |
| 16³ cells | 0.2 | 15 | 0.0992 | +24.98% | +3.13% |
| 16³ cells | 0.5 | 11 | 0.1960 | +66.30% | +9.62% |
| no force | 0.5 | none | 0.0000 | +0.00% |  |
| a third of the time step | 0.5 | 11 | 0.1950 | +69.23% | +9.27% |
| 24³ cells | 0.5 | 9 | 0.2319 | +106.50% | +5.85% |
| nearly regular first mesh | 0.5 | 9 | 0.2416 | +161.42% | +8.70% |
| mesh at rest | 0.5 | stopped early | 0.5336 | +60.70% | -0.17% |
| mesh at rest | 0.06 | 23 | 0.3046 | +84.93% | -2.54% |

- **There is no safe strength**, only slower growth. At a ratio of 0.01 none shows within 200 crossings.
- **It is not the time step and not the motion of the mesh.** A third of the step changes nothing, and a mesh at rest is worse.
- **Smaller cells do not help.** The growth for each crossing of a cell stays, and smaller cells are crossed faster.

This leaves the way in which the force and the motion of the field are computed from the fits. They do not fit together exactly, and
nothing damps the difference at the size of a cell. That is the likely cause. [Damping that difference](DAMPING.md) stops the fast growth.

## The shock

Errors at the end in the inner 60% of the gas behind the shock. The motion across should be zero.

<!-- replay: python3 shock/report.py --shock -->
| Case | Cells along x | Gas pressure, force alone | with heat | Motion across, force alone | with heat |
| --- | ---: | ---: | ---: | ---: | ---: |
| no field | 192 | -0.0% | -0.0% | 0.003 | 0.003 |
| no field | 384 | -0.0% | -0.0% | 0.002 | 0.002 |
| a quarter of the field | 384 | -0.1% | -0.0% | 0.002 | 0.002 |
| half of the field | 384 | -0.4% | -0.4% | 0.012 | 0.012 |
| full field | 96 | -4.7% | -4.3% | 0.019 | 0.019 |
| full field | 192 | -1.2% | -2.3% | 0.060 | 0.063 |
| full field | 288 | +5.6% | -2.6% | 0.117 | 0.130 |
| full field | 384 | +18.0% | -3.9% | 0.174 | 0.199 |
| half of the time step | 288 | +5.3% | -2.7% | 0.117 | 0.131 |
| half of the time step | 384 | +18.4% | -3.6% | 0.175 | 0.199 |
| nearly regular first mesh | 288 | +46.2% | -20.6% | 0.234 | 0.369 |
| nearly regular first mesh | 384 | +119.2% | -19.8% | 0.395 | 0.440 |
| box twice as long | 768 | +19.9% | -2.7% | 0.174 | 0.196 |
| box twice as thick | 288 | +5.6% | -2.7% | 0.118 | 0.131 |

The disturbance is strongest where the streams first met, which is the gas that is behind the shock for the longest time. The size of the box changes
nothing, so the change of sign of the field far away plays no part.

## The galaxies

In every cell with a field, from the last states at 5 Myr: 0.4 times the ratio times the crossings in 5 Myr. The rate at rest was up to
1.2 times that on a moving mesh and up to 1.8 times on a mesh at rest.

<!-- replay: python3 shock/report.py --galaxies -->
| Run | Mean ratio by energy | Largest ratio | Crossings there | Largest growth |
| --- | ---: | ---: | ---: | ---: |
| thermal-40 pc, force alone | 0.00011 | 0.061 | 1.56 | 3.9% |
| kinetic-40 pc, force alone | 0.00007 | 0.033 | 1.39 | 1.8% |
| thermal-48 pc, force alone | 0.00010 | 0.026 | 1.80 | 1.9% |
| kinetic-48 pc, force alone | 0.00007 | 0.040 | 0.90 | 1.4% |
| thermal-48 pc, with heat | 0.00010 | 0.026 | 1.62 | 1.7% |
| kinetic-48 pc, with heat | 0.00007 | 0.036 | 1.07 | 1.5% |

**The disturbance had no time to grow in the runs of 5 Myr.** At a ratio of 0.06 one growth by e would take about 100 Myr. Longer runs and stronger
fields need a remedy first.
