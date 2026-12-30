# The carried field pushes the gas

**Registered 29 December 2026 before the first run on a galaxy.** In the [runs without a force](CARRIED.md) the
magnetic pressure reached a tenth of the gas pressure in a few cells of the thermal galaxy after 5 Myr. Here the field acts on
the gas. It is off by default, and without it the gas has the same bytes as before.

## The scheme

[`Carried::force`](../../../../crates/galaxy-sim/src/magnetic/carried/force.rs) switches it on. The momentum that passes through a face of
area S from left to right in a unit of time is

S (½B² n − B (B · n)).

B on the face is the mean of what the quadratic fits of the two cells give at its centre. What one cell gets the other
loses, so the momentum of the gas is conserved. The force changes the momentum and the kinetic energy that belongs to
it, and heat stays. Half of the push comes before a step of the gas and half after it. The length of the step follows from
√(c² + B²/ρ) instead of the speed of sound c.

**This is for weak fields.** The Riemann solver does not know the field. Magnetic shocks have no dissipation of their own,
and the energy that the fits lose does not turn into heat. This is a scheme of this project and not the one of
[Springel, Mayer & Pakmor (2026)](https://arxiv.org/abs/2609.35989).

**The force alone fails in magnetic shocks.** Later [tests](HEAT.md#tests-with-known-answers) found that the gas behind a shock gets energy
from nowhere, up to 18% of its pressure, and more with smaller cells.

## Tests with known answers

They run in CI as `magnetic::carried::force::tests`, in a periodic box with a jittered mesh that follows the gas. Their limits were set
after the first measurement. They guard the scheme against changes and are no independent prediction.

- **Uniform field.** The force is zero to rounding. The forces of any field add up to zero.
- **Strings.** The gas shakes across a field of strength cos(2πx), so every field line swings with its own Alfvén speed. Tension.
- **Sheet.** Magnetic pressure pushes a resting gas. The answer comes from a one-dimensional calculation with 2,000 zones. The
  magnetic pressure starts at up to 0.32 of the gas pressure.
- **Ring.** A closed ring of field, in gas that turns with the Alfvén speed. Tension holds the gas on its way, and nothing changes.

Errors of the velocity, relative to its mean size, or for the strings to the amplitude:

| Test | 12³ | 16³ | 24³ | 36³ | 48³ | No force |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Strings | 20% | 11% | 6.1% | 3.9% | | 83% |
| Sheet | 88% | 49% | 19% | 7.9% | 4.2% | 100% |
| Ring | 88% | 69% | 39% | 20% | 12% | 120% |

The meshes with 36³ and 48³ cells ran once at `a25af7221` ([output](force/unit.txt)). Between the two finest meshes the order is 2.2 for the
sheet, 1.8 for the ring and only 1.1 for the strings, whose exact solution leaves out the pressure of the wave.

The total energy changes by 0.6% of the magnetic energy for the strings at 16³, and by 7% of the work of the field for the sheet.
A run with splits goes on from its two files to the last bit.

## Runs

`forced_thermal` and `forced_kinetic` start from the same refined states and the same field as the runs without a force.

1. The thermal galaxy with cells of 100 pc, as a trial. The program also repeats the trial without a force, which has to end with the bytes of
   `fda675976`.
2. If every check of the trial passes, both galaxies with cells of 48 pc.
3. If every check of those passes, both galaxies with cells of 40 pc.

**The limits are those of the runs without a force**, checked at the start and at every fourth step, except for the last one there: the
gas now has to differ. The growth of the magnetic energy at 5 Myr counts as settled for a galaxy if 48 and 40 pc differ by at
most 0.02, as before.

These are results without a limit: the difference of the growth from the run without a force, the work of the field, and for
the gas within 9 kpc of the axis and 1 kpc of the plane the mass, the mean height, the motions and the heat, each next to the run
without a field.

## Results at 5 Myr

**Both galaxies pass the 48 to 40 pc comparison.** The thermal galaxy remains more sensitive to cell size.
The difference in magnetic energy growth is 1.62 percentage points for the thermal galaxy and 0.06 for the
kinetic galaxy. Both are within the registered limit of two points. Differences use the unrounded growth
values. This check covers the first 5 Myr and does not establish convergence of the peak field.

<!-- replay: python3 force/report.py --sizes -->
| Model | Growth with a force, 48 pc | 40 pc | Difference (points) | At most 2 points |
| --- | ---: | ---: | ---: | --- |
| thermal | +23.02% | +24.65% | +1.62 | yes |
| kinetic | +19.25% | +19.31% | +0.06 | yes |

All five runs used `a25af7221` on 29 December 2026. Every checkpoint passed. The [trial without a force](force/off-100.txt)
still ends with the bytes of `fda675976`. The [reader](force/report.py) recomputes the verdicts from the logged measurements.

- Thermal galaxy at [100 pc](force/thermal-100.txt), [48 pc](force/thermal-48.txt) and [40 pc](force/thermal-40.txt).
- Kinetic galaxy at [48 pc](force/kinetic-48.txt) and [40 pc](force/kinetic-40.txt).

The 40 pc runs used the same executable as the 48 pc runs and the same initial states as the corresponding
[40 pc runs without the force](CARRIED.md#results). The logs omit the compute node names for the two new runs.
At 40 pc the force changes the growth by less than 0.05 percentage points in each galaxy. In the thermal galaxy
the largest measured ratio of magnetic to gas pressure falls from 0.110 to 0.061.

<!-- replay: python3 force/report.py --growth -->
| Model | Size (pc) | Checks passed | Growth without a force | Growth with it | Difference (points) | Peak without / with (μG) | Largest magnetic / gas pressure without / with |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| thermal | 100 | 6 of 6 | +19.66% | +19.66% | +0.00 | 0.27 / 0.24 | 0.008 / 0.012 |
| thermal | 48 | 12 of 12 | +23.05% | +23.02% | -0.02 | 0.64 / 0.69 | 0.042 / 0.032 |
| thermal | 40 | 15 of 15 | +24.61% | +24.65% | +0.04 | 0.81 / 0.83 | 0.110 / 0.061 |
| kinetic | 48 | 12 of 12 | +19.26% | +19.25% | -0.01 | 0.40 / 0.42 | 0.052 / 0.044 |
| kinetic | 40 | 14 of 14 | +19.29% | +19.31% | +0.02 | 0.48 / 0.52 | 0.038 / 0.039 |

**The energy.** At 40 pc the field gains 77% of the work done by the gas in the thermal galaxy and 98% in the kinetic galaxy.

<!-- replay: python3 force/report.py --energy -->
| Model | Size (pc) | Work of the gas (10⁴³ J) | Gain of the field (10⁴³ J) | Gain / work |
| --- | ---: | ---: | ---: | ---: |
| thermal | 100 | 1.376 | 1.229 | 89% |
| thermal | 48 | 1.961 | 1.557 | 79% |
| thermal | 40 | 2.183 | 1.683 | 77% |
| kinetic | 48 | 1.317 | 1.302 | 99% |
| kinetic | 40 | 1.347 | 1.319 | 98% |

The rest is lost in the fits, which smooth the field. In a real gas it would turn into heat. Here it is missing. It is
less than a millionth of the heat of the gas near the field.

**The gas.** Within 9 kpc of the axis and 1 kpc of the plane, every quantity below differs by less than 0.07%
from the run without a field at 5 Myr.

<!-- replay: python3 force/report.py --gas -->
| Model | Size (pc) | Mass | Mean height | Turning | Radial motion | Vertical motion | Heat | Kinetic energy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| thermal | 100 | -0.0009% | +0.0002% | +0.0003% | -0.0031% | -0.0061% | -0.0020% | -0.0007% |
| thermal | 48 | +0.0004% | -0.0020% | -0.0007% | -0.0027% | +0.0246% | +0.0059% | +0.0000% |
| thermal | 40 | +0.0008% | +0.0004% | -0.0000% | -0.0028% | +0.0073% | -0.0006% | +0.0009% |
| kinetic | 48 | -0.0016% | -0.0026% | +0.0004% | -0.0195% | +0.0241% | +0.0161% | -0.0008% |
| kinetic | 40 | +0.0007% | +0.0044% | +0.0001% | -0.0662% | -0.0623% | +0.0113% | -0.0011% |

Such small changes come from the force and from cells that split and merge at other moments. These runs do not tell the two apart.

### Growth over time at 48 pc

The thermal galaxy comes first, followed by the kinetic galaxy. The values without a force are interpolated to
the times of the checks. For the 40 pc histories run `python3 force/report.py --history thermal-40` and
`python3 force/report.py --history kinetic-40` in this directory.

<!-- replay: python3 force/report.py --history thermal-48 -->
| Time (Myr) | Growth without a force | Growth with it | Difference (points) |
| ---: | ---: | ---: | ---: |
| 0.00 | +0.00% | +0.00% | +0.00 |
| 0.88 | +1.60% | +1.60% | -0.00 |
| 1.64 | +3.33% | +3.33% | -0.00 |
| 2.16 | +4.85% | +4.85% | +0.00 |
| 2.61 | +6.47% | +6.47% | +0.00 |
| 3.01 | +8.24% | +8.24% | +0.00 |
| 3.37 | +10.18% | +10.18% | -0.00 |
| 3.70 | +12.31% | +12.31% | -0.01 |
| 4.02 | +14.64% | +14.62% | -0.02 |
| 4.37 | +17.44% | +17.40% | -0.03 |
| 4.70 | +20.32% | +20.27% | -0.05 |
| 5.00 | +23.05% | +23.02% | -0.02 |

<!-- replay: python3 force/report.py --history kinetic-48 -->
| Time (Myr) | Growth without a force | Growth with it | Difference (points) |
| ---: | ---: | ---: | ---: |
| 0.00 | +0.00% | +0.00% | +0.00 |
| 0.57 | +1.75% | +1.75% | +0.00 |
| 1.21 | +3.81% | +3.81% | -0.00 |
| 1.80 | +5.85% | +5.85% | -0.00 |
| 2.35 | +7.88% | +7.88% | -0.00 |
| 2.80 | +9.60% | +9.60% | +0.00 |
| 3.26 | +11.49% | +11.49% | +0.00 |
| 3.72 | +13.43% | +13.43% | -0.00 |
| 4.14 | +15.31% | +15.30% | -0.01 |
| 4.54 | +17.13% | +17.13% | -0.00 |
| 4.94 | +18.99% | +18.99% | -0.00 |
| 5.00 | +19.26% | +19.25% | -0.01 |
