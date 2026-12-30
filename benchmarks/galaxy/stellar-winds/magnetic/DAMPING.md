# Damping between cells

**Registered 30 December 2026 before the first run on a galaxy.** The magnetic force is [unstable in strong fields](SHOCK.md): neighbouring
cells push each other back and forth, more and more, even in gas at rest. This damps it. It is off by default.

## The scheme

[`Carried::damped`](../../../../crates/galaxy-sim/src/magnetic/carried/damp.rs) switches it on, together with the force and the [heat](HEAT.md). At each face the
fits of the two cells give two values of the velocity and of the potential. The difference is damped with the Alfvén speed s there:

- the momentum ½ ρ s (vₗ − vᵣ) passes through each unit of the face, and
- 0.03 times ½ s (Aₗ − Aᵣ) of the potential.

In a smooth field the two values agree nearly, and little happens. The energy of gas and field stays conserved to rounding.

**A run stops by itself before the force can be unstable.** Without damping it adds up the growth that a disturbance can have at most, 0.75 times
the ratio of magnetic to gas pressure for each crossing of a cell by sound, and stops at one power of e. With damping it stops where
the ratio exceeds 1.

## Choice of the strengths

Gas at rest in a field [that has no force](SHOCK.md#gas-at-rest), with 16³ cells, for 200 crossings of a cell by sound at a ratio of 0.06 and for 100 at 0.5.
Speeds are in units of the speed of sound and should be zero. The last three columns are errors of the
[tests with known answers](FORCE.md) with 24 cells along each side. All runs are with heat, except those three, which are with the force alone.
They are from the prototype `0bf80cc35` ([log](damping/scan.txt)).

<!-- replay: python3 damping/report.py --scan -->
| Damping of motion | of the potential | Speed, ratio 0.06 | Speed, ratio 0.5 | Error of the field, ratio 0.5 | Strings | Ring | Sheet |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 0 | 0.0263 | 0.2166 | 33.6% | 6.1% | 39.4% | 19.3% |
| 0 | 0.03 | 0.0046 | 0.0477 | 18.3% | 6.0% | 39.8% | 19.3% |
| 0 | 0.1 | 0.0007 | 0.0147 | 11.6% | 6.0% | 40.7% | 19.3% |
| 1 | 0 | 0.0010 | 0.0229 | 8.7% | 6.2% | 38.2% | 18.8% |
| 1 | 0.01 | 0.0007 | 0.0063 | 7.6% | 6.2% | 38.4% | 18.8% |
| 1 | 0.03 | 0.0005 | 0.0019 | 8.6% | 6.2% | 38.6% | 18.8% |
| 1 | 0.1 | 0.0005 | 0.0017 | 11.1% | 6.3% | 39.4% | 18.9% |
| 2 | 0 | 0.0006 | 0.0033 | 7.4% | 6.6% | 38.8% | 19.2% |
| 2 | 0.03 | 0.0004 | 0.0016 | 8.5% | 6.6% | 39.1% | 19.2% |
| 2 | 0.1 | 0.0004 | 0.0015 | 11.0% | 6.7% | 39.8% | 19.3% |
| 4 | 0 | 0.0004 | 0.0016 | 7.4% | 7.4% | 42.3% | 20.3% |
| 4 | 0.03 | 0.0004 | 0.0012 | 8.4% | 7.4% | 42.4% | 20.3% |

**1 and 0.03 are the weakest pair that stops the growth** in both fields. With 0 or 0.01 for the potential, motion still grows late in the run. A stronger damping
of the potential wears the field down, and a stronger one of the motion adds errors to the strings, the ring and the sheet.

## Tests

Gas at rest with the final program ([log](damping/unit.txt)). The runs with 12³ cells and those with ratios from 1 are from the prototype with the same strengths.

<!-- replay: python3 damping/report.py --rest -->
| Case | Magnetic / gas pressure | Crossings | Speed at 40 crossings | at the end | with heat, no damping | Error of the field, first / end |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16³ cells | 0.06 | 200 | 0.0006 | 0.0005 | 0.0263 | 7.1% / 8.2% |
| 16³ cells | 0.5 | 100 | 0.0019 | 0.0019 | 0.2166 | 7.1% / 8.6% |
| 24³ cells | 0.5 | 100 | 0.0009 | 0.0009 | 0.2669 | 3.2% / 3.6% |
| nearly regular first mesh | 0.5 | 100 | 0.0018 | 0.0026 | 0.2853 | 7.3% / 8.4% |
| mesh at rest | 0.5 | 100 | 0.0024 | 0.0033 | 0.6149 at 35 | 7.1% / 8.2% |
| 12³ cells | 0.5 | 400 | 0.0023 | 0.0019 | not run | 12.4% / 24.7% |
| 16³ cells | 1 | 100 | 0.0028 | 0.0035 | not run | 7.1% / 9.1% |
| 16³ cells | 2 | 100 | 0.0044 | 0.0084 | not run | 7.1% / 9.8% |
| 16³ cells | 4 | 100 | 0.0083 | 0.0110 | not run | 7.1% / 10.8% |

- **The fast growth is gone.** The speed at the end is at most a fiftieth of that without damping wherever both ran.
- **It is not perfectly calm.** The speed still creeps up on a nearly regular mesh, on a mesh at rest, and for ratios from 1. This is why a run
  stops above 1.
- **The damping slowly smooths the field.** In 400 crossings with 12³ cells its error doubles.

The shock, at the end in the inner 60% of the gas behind it:

<!-- replay: python3 damping/report.py --shock -->
| First mesh | Cells along x | Gas pressure, force alone | with heat | with damping | Motion across, force alone | with heat | with damping |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| uneven | 96 | -4.7% | -4.3% | -4.0% | 0.0194 | 0.0187 | 0.0024 |
| uneven | 192 | -1.2% | -2.3% | -1.9% | 0.0599 | 0.0634 | 0.0012 |
| uneven | 288 | +5.6% | -2.6% | -1.3% | 0.1173 | 0.1298 | 0.0009 |
| uneven | 384 | +18.0% | -3.9% | -1.0% | 0.1738 | 0.1992 | 0.0006 |
| nearly regular | 384 | +119.2% | -19.8% | -1.0% | 0.3945 | 0.4401 | 0.0013 |

**The errors now fall with smaller cells**, also on the nearly regular mesh, where the other two schemes fail.

A [separate comparison](shock/precision/README.md) measures signed and
absolute cell errors with the automatic stop enabled. Changing how the
field reverses far from the shock cuts the N = 192 pressure error from
2.07% to 0.26%. In the core the error in Bz/ρ remains near 1.30%.

## Runs

`damped_thermal` and `damped_kinetic` start from the same states and the same field as the runs without damping.

1. The thermal galaxy with cells of 100 pc, as a trial. The program also repeats the three trials without damping: without a force it has to
   end with the bytes of `fda675976`, with the force alone to print the numbers of `a25af7221`, and with heat those of `75c023ef7`.
2. If every check of the trial passes, both galaxies with cells of 48 pc.

**The limits** are those of the [runs with heat](HEAT.md#runs), and one more: the growth of the magnetic energy at 5 Myr differs by at most 0.02 from
that of the run with heat and without damping.

## Results

All runs are from `3dabe7df0` on 30 December 2026. **Every check passes, and the field grows as without damping.** The three trials without damping
repeat their earlier results: without a force the bytes ([log](damping/off-100.txt)), and with the force alone and with heat the numbers. Logs with
damping: thermal with [100](damping/thermal-100.txt) and [48 pc](damping/thermal-48.txt), kinetic with [48 pc](damping/kinetic-48.txt). The
[reader](damping/report.py) computes each verdict again. The kinetic run needed four steps less than without damping, and so has one check less.

<!-- replay: python3 damping/report.py --growth -->
| Model | Size (pc) | Checks passed | Growth with heat | with damping | Difference (points) | Peak, with heat / with damping (μG) | Largest magnetic / gas pressure |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| thermal | 100 | 6 of 6 | +19.67% | +19.60% | -0.07 | 0.24 / 0.24 | 0.009 / 0.009 |
| thermal | 48 | 12 of 12 | +22.99% | +23.12% | +0.13 | 0.60 / 0.69 | 0.029 / 0.031 |
| kinetic | 48 | 11 of 11 | +19.25% | +19.26% | +0.02 | 0.39 / 0.35 | 0.036 / 0.026 |

**The damping also slows ordinary motion of the gas.** It turns far more of it into heat than the field gains:

<!-- replay: python3 damping/report.py --energy -->
| Model | Size (pc) | Net heat with heat only (10⁴³ J) | with damping | Part of the heat of the gas | Gain of the field (10⁴³ J) | Largest error of the balance |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| thermal | 100 | 0.144 | 112.3 | 0.011% | 1.226 | 2e-08 |
| thermal | 48 | 0.401 | 111.1 | 0.011% | 1.564 | 1e-08 |
| kinetic | 48 | 0.015 | 18.9 | 0.001% | 1.303 | 1e-08 |

This is little next to the heat of the gas, but these runs cannot tell how much magnetic energy turns into heat. The
[runs with heat only](HEAT.md#results) are the ones to read for that.

**The gas** within 9 kpc of the axis and 1 kpc of the plane at 5 Myr, against the run without a field:

<!-- replay: python3 damping/report.py --gas -->
| Model | Size (pc) | Mass | Mean height | Turning | Radial motion | Vertical motion | Heat | Kinetic energy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| thermal | 100 | -0.0004% | +0.0027% | -0.0008% | -0.0050% | +0.0488% | +0.0075% | -0.0006% |
| thermal | 48 | -0.0015% | -0.0013% | -0.0002% | -0.0054% | +0.0139% | +0.0042% | -0.0015% |
| kinetic | 48 | -0.0001% | -0.0009% | +0.0001% | -0.0006% | +0.0457% | +0.0235% | +0.0003% |

**When to use it.** These galaxies do not need the damping within 5 Myr: the stop rule reached 0.0014 in the 100 pc trial
with the force alone ([log](damping/forced-100.txt)), and a run stops at 1. With smaller
cells the [estimate](SHOCK.md#the-galaxies) is a growth of at most 3.9%. The damping is meant for stronger fields and longer runs,
and stays off by default. Open points:

- No run with damping has cells of 40 pc.
- The damping slowly smooths the field, and the galaxies ran for 5 Myr only.
- Fields with more magnetic than gas pressure stop the run.
