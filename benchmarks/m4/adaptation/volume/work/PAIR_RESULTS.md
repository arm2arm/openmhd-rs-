# Which particle forces account for the work residual?

14 December 2026 UTC · [Plan](PAIR_PLAN.md) · [Calculation](pair_work.py)
· [Measured intervals](../../../../../tests/reference/m4_face_work/02dcb5ae18/pair.json)
· [Original trajectories](../CONTACT.md)
· [Direct periodic force and energy comparison](force/README.md)

Enforcing equal and opposite particle forces reduced the magnitude
of the particle work residual on both stored trajectories. **It also
reversed the sign in every interval.** With volume assignment, 70.4%
of the absolute particle residual remained. The live solver is unchanged.

## Measurements

These are two intervals of length 1/256 through a changing Voronoi
contact, with 27 gas cells, 64 live particles and an 8³ periodic
particle mesh. We kept the measured paths, gas forces, gas work and
particle kick timing fixed. We removed only the particle diagonal of
the deposited potential energy, as in the earlier [work audit](README.md).
All entries below are sums over both intervals in code energy units.

| Gas deposition | Original particle residual | Reciprocal force on saved paths | Reduction in magnitude | Reduction in sum of absolute particle errors |
| --- | ---: | ---: | ---: | ---: |
| Volume | +4.276259 × 10⁻⁴ | −3.011074 × 10⁻⁴ | 29.6% | 29.6% |
| Centroid | +4.854285 × 10⁻⁴ | −1.899917 × 10⁻⁴ | 60.9% | 59.8% |

Both measures improved separately in both intervals and on both
platforms. The largest change in a component of total impulse was
7.26 × 10⁻¹⁸ or less. The [registered screen](PAIR_PLAN.md) for a
follow-up experiment passed. This does not establish convergence or
the energy error of a new time integration.

## Why a residual remains

Take the directed force on each particle from the path derivative of
the other particle's mean cloud-in-cell potential. Exchange the two
particle labels, subtract and halve to obtain a reciprocal pair.
Keep the original spectral gas–particle force. The work residual is
the sum of four terms. Replacing the particle drift force by the
reciprocal pair removes only the third term.

| Term | Volume | Centroid |
| --- | ---: | ---: |
| Kick work less mean-force drift work | +4.75020 × 10⁻⁷ | +4.21697 × 10⁻⁷ |
| Gas contribution to particle force discrepancy | +6.96914 × 10⁻⁷ | +9.70185 × 10⁻⁵ |
| Spectral particle force less reciprocal pair force, as work | +7.28733 × 10⁻⁴ | +6.75420 × 10⁻⁴ |
| Common displacement relative to the PM grid | −3.02279 × 10⁻⁴ | −2.87432 × 10⁻⁴ |

The last row comes from the part of the directed force that would
accelerate both particles in the same direction. Two equal and
opposite forces do zero work when their particles move together.
But translating the same two masses through a fraction of a grid cell
can change the grid interaction energy even when their separation
is constant. The unequal-mass control measured an energy change of
−0.00920378 with reciprocal work below 9 × 10⁻¹⁹ in magnitude. Reversing
the displacement reversed the energy change.

## What happens if we average over the grid position?

The [next test](PHASE_PLAN.md) translated that pair over a whole grid
spacing, then evaluated a different energy and its own derivative on
the same saved paths. This isolates the particle pairs. The particle
kick timing and the gas terms in the previous table are excluded.
Both change the total energy budget.

For a fixed particle separation, average the CIC pair energy uniformly
over translations of both particles by up to one grid spacing along
each axis. In grid units write the separation as d. In one dimension
the two linear CIC weights overlap with integrated weight B(d − k),
the centred cubic B-spline, at integer offset k. Sum the products of
the three weights times the original periodic Green function and the
two masses. The [calculation](phase.py) evaluates 4³ offsets per pair
and differentiates the weights for the force. Only relative position
enters, so the two forces are equal and opposite.

| PM grid | Largest excursion of raw pair energy | Largest change of averaged energy or force component | Force error against a finite difference |
| --- | ---: | ---: | ---: |
| 4³ | 0.06122 | 5.56 × 10⁻¹⁷ | 9.51 × 10⁻¹³ |
| 8³ | 0.03907 | 2.23 × 10⁻¹⁶ | 2.03 × 10⁻¹² |
| 16³ | 0.01795 | 4.45 × 10⁻¹⁶ | 4.53 × 10⁻¹² |

These are upper bounds rounded outwards for the last two columns.
Direct quadrature of the deposited energy agreed with the averaged
energy within 1.39 × 10⁻¹⁷. The translations sampled each axis and
the diagonal separately.

Each entry below sums the two intervals on the 8³ mesh. Each interval
has 2,016 unordered pairs. For each pair, add the change in interaction
energy to the work of its mean endpoint force along the relative drift.
Use each force with its corresponding potential.

| Saved path | Original pair defect | Averaged pair defect | Sum of absolute pair defects, original → averaged |
| --- | ---: | ---: | ---: |
| Volume | +4.26454 × 10⁻⁴ | +1.19283 × 10⁻¹¹ | 5.88650 × 10⁻⁴ → 7.62035 × 10⁻¹¹ |
| Centroid | +3.87988 × 10⁻⁴ | +1.19343 × 10⁻¹¹ | 5.58068 × 10⁻⁴ → 6.88821 × 10⁻¹¹ |

Both measures fell in each interval. Integrating the force along the
path with five Gauss points between relative grid crossings reproduced
every energy change to 1.42 × 10⁻¹⁷. The second interval crossed 46
relative knots for volume and 15 for centroid.

**This is a work identity on prescribed paths.** The particle RMS
acceleration changed by 0.658 to 0.663 in code units. A more consistent
work budget can still come from a less accurate force. Check the
force against an independent periodic reference over separations,
orientations and resolutions before attempting a live test. The
pairwise calculation costs quadratic time. Gas work, clock convergence
and scalable long-range forces remain separate requirements.

## Reproduce

Jobs 2063 and 2067 on separate nnewl2 nodes used four workers, one BLAS
thread per worker and 4 GiB per allocation. Each job independently
processed both archived REANA and nnewl2 trajectories. The largest
difference between platform records was 1.09 × 10⁻¹⁹ or less. Both jobs
produced identical output bytes. The [verifier](verify_pair.py) checks
the archived SHA-256, source and plan, terms, impulse and all interval
decisions.

The first phase run (2068) stopped at a check that summed a 1D basis
over the entire 3D stencil. After correcting that check to include the
transverse weights, job 2069 at `bb205c996f` produced the
[phase record](../../../../../tests/reference/m4_face_work/bb205c996f/phase.json).
Job 2070 on the other node reproduced both files byte for byte and
rejected four altered records, including a zero substituted for a
small work defect. The same allocation size applied throughout.
Use Python 3.10 or later with NumPy from the repository root.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
work=benchmarks/m4/adaptation/volume/work
out=$(mktemp -d)
python3 -B "$work/pair_work.py" > "$out/pair.json"
python3 -B "$work/phase.py" > "$out/phase.json"
python3 -B "$work/verify_pair.py" "$out/pair.json" "$out/phase.json"
```
