# A change in the force can move particles without changing halo counts

**All three clock comparisons passed.** Over a = 1 to 1.0048,
halving the comoving softening ε from 0.010 to 0.005 Mpc/h changed
the velocity by 9.700 km/s RMS. The 2,339 particles initially inside
the larger spline support account for 90.38% of the squared velocity
change. The number of haloes in every measured bin stayed fixed.
One particle entered a retained group. The [instantaneous force](../RESULTS.md)
changed by 50.37% RMS at the start of this interval.

## Time resolution at fixed softening

Compare the 62-step shared clock with 123 steps on the same initial
262,144 particles, 512³ gravity mesh and direct short-range solver.
Use the finer velocity at each ε for the relative errors in this table.

| ε (Mpc/h) | Position RMS / ε | Relative velocity RMS | Largest absolute power ratio error | Changed same-group pairs |
| ---: | ---: | ---: | ---: | ---: |
| 0.005 | 2.2293 × 10⁻⁵ | 9.4065 × 10⁻⁶ | 2.1622 × 10⁻¹⁰ | 0 |
| 0.010 | 4.0364 × 10⁻⁶ | 2.3221 × 10⁻⁶ | 2.0498 × 10⁻¹⁰ | 0 |
| 0.020 | 8.1724 × 10⁻⁷ | 7.0820 × 10⁻⁷ | 1.9679 × 10⁻¹⁰ | 0 |

All twelve shell comparisons passed. The largest relative canonical
momentum drift was 1.65 × 10⁻¹⁸. The earlier 31-interval endpoint at
ε = 0.010 differs from 123 steps by 2.0205 × 10⁻⁵ in position RMS / ε
and 1.1609 × 10⁻⁵ in relative velocity RMS. This diagnostic leaves
the [earlier coarse failures](../../LATE.md) unchanged.

## Changing the force at a common clock

Subtract the larger-ε endpoint from the smaller-ε endpoint, matching
IDs and using minimum-image displacements. The following measurements
use 123 steps. Positions are comoving Mpc/h. Velocities are peculiar
km/s. The reference velocity RMS at ε = 0.010 is 525.3635 km/s.

| Smaller − larger ε | Position RMS | Velocity RMS | Inside initial support | Outside initial support | Fraction of squared position change inside |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.005 − 0.010 | 0.00023813 | 9.6995 | 97.620 km/s | 3.022 km/s | 96.44% |
| 0.010 − 0.020 | 0.00020982 | 8.4198 | 38.230 km/s | 1.022 km/s | 99.70% |

The initial subsets contain 2,339 particles in 1,197 close pairs
and 12,537 particles in 7,271 close pairs. Each particle counts
once. The velocity changes are 1.846% and 1.603% of the common
reference. For the second pair 98.60% of the summed squared velocity
change is inside its subset. Changes also reach particles outside
the initial subsets during evolution.

Comparing the **vector responses** from 62 and 123 steps gives
discrepancies of 0.0371% and 0.0146% in position, 0.0449% and 0.0120%
in velocity, each relative to its own finer response. These small
differences support resolving the measured short response in time.
No convergence limit was set for varying ε.

## Fourier modes and group membership

Entries are signed power ratios minus one in parts per million at
123 steps, in the four original shells in units of 2π/L.

| Smaller − larger ε | 2–4 | 4–8 | 8–12 | 12–16 | Entered / left | Pairs added / lost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.005 − 0.010 | +0.002096 | +0.012506 | +0.039673 | +0.083519 | 1 / 0 | 67 / 0 |
| 0.010 − 0.020 | +0.010264 | +0.055660 | +0.166048 | +0.359478 | 0 / 7 | 0 / 637 |

Coherence differs from unity by at most 1.04 × 10⁻¹⁴. Both clocks
give the same changes to the group partitions. Every run has 51
groups of 128–255 and 33 of 256–511 particles. The membership
comparison retains groups of 64 or more. This continuation beyond
z = 0 has no matched GADGET-4 endpoint. It inherits the original
history and cannot establish cosmological softening convergence.

## Reproduction

The [two preflights](controls/provenance.json) and [six workflows](rows/provenance.json)
passed on REANA. The release executable is from `1d7e6b3b46`.
The [report](results.json) includes the complete endpoint digests,
velocity and position subsets, clocks, group counts, membership
changes, power and coherence at both step sizes. Cross-softening
power flags are null because those bands are descriptive. Follow
the [native replay instructions](PROTOCOL.md#replay-from-the-native-files)
with the original retained endpoint packets and the earlier
31-step control. A fresh extraction of all six packets and a second
reduction under CPython 3.12.13 reproduced the report byte for byte.
