# Individual clocks and changing owners in a nonlinear gravitational wave

`openmhd-wave-clocks-v1`, registered 24 December 2026 before any 32³ run with
individual clocks. All results at 8³ and 16³ were seen before (see the last
section). It addresses the open M4 item "Qualify repeated nonlinear events,
local gravity kicks and owner migration".

## Problem

The magnetic wave of [jeans-refinement](../jeans-refinement/PROTOCOL.md), with
the same reference, cells, splits and merges. Only the clocks differ. That
program runs all cells with four equal steps in each of 4N intervals. Here
there are 2N intervals, so the shortest step is the same.

## Method

- **Gravity.** Each interval has two kick levels. Cells denser than the mean,
  and particles with more than the mean acceleration, are kicked twice as often
  as the others. A pair acts on both members at the same times, with the held
  forces of [gravity-clocks](../gravity-clocks/held/README.md).
- **Gas.** In each half interval the dense cells take steps of 1/8 interval.
  The others take 1/4 or 1/2, as far as their CFL limit and a factor of two
  between neighbours allow. Fluxes over all faces are evaluated on the finest
  step. A slower cell collects them until its own step ends.
- **Neighbour changes** happen while cells wait with collected fluxes. If two
  cells meet whose clocks differ by more than a factor of two, the half interval
  starts again with that pair in the schedule.
- **Owners.** Each process keeps the collected fluxes of its own cells only. In
  every half interval the cells start with equal counts per process along the
  Peano–Hilbert curve. After an odd step near the middle they are divided again
  by their number of steps, and move with what they have collected.

      jeans-refinement-mpi magnetic through|flow N adaptive 2N 3 THREADS mixed

## Limits

`through` and `flow` at 8³, 16³ and 32³, on two or more processes. The equal-clock runs of
jeans-refinement serve for comparison.

| Check | Limit |
| --- | --- |
| Gas density, velocity and pressure, magnetic field, particle displacement and velocity: L1 difference from the reference over the L1 size of its wave | order ≥ 1.8 (least-squares slope) and ≤ 2% at 32³, each |
| Change of the total energy over the change of the potential energy, at the end | order ≥ 1.8 and ≤ 2% at 32³ |
| Each error above except energy, over that of equal clocks at 32³ | ≤ 1.10 |
| Clocks are used | ≤ 85% of the cell steps of equal clocks at each N |
| Events are repeated, at 16³ and 32³ | in each quarter of the run: faces appear or vanish next to a waiting cell, and cells that hold fluxes change owners |
| `through`: edits are sustained | splits in every quarter |
| Total momentum and mass over the mass, and volume defect | ≤ 1e-12 |
| Solver residual | ≤ 1e-9 |
| Density and pressure | positive |

**Processes.** `through` at 16³ ends in the same state, bit for bit, on one,
two and four processes. The four run on two nodes. In every interval all
processes compare the hashes of their gas and particles.

**Steps.** `through` at 16³ with 4N intervals: each error above changes by at
most 10%.

`summary.py` applies these limits. A failed limit stays failed.

## What a pass would not show

- A saving of time. With a magnetic field the global solve runs on the finest
  step, and individual clocks at best [break even](../moving-bins/COST.md).
- Three or more gravity levels, short-range tree forces, collapse or shocks.
- Distributed memory. Every process still holds the whole state, and edits are
  computed by all of them alike.

## Trials before registration

Revision `d06986c8`, `through`. Two and four processes ended in the same state
at both sizes, and one process too at 8³. The first row has equal clocks. The
limits on errors, budgets and steps are those of jeans-refinement. The limit on
cell steps and the ratio of 1.10 were chosen after these trials.

| Clocks | N | Intervals | Shortest steps in each | Density | Velocity | Pressure | Field | Displacement | Particle velocity | Energy | Cell steps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| equal | 8 | 32 | 4 | 29.309% | 25.840% | 30.742% | 25.319% | 5.987% | 13.793% | 6.118% | 100% |
| own | 8 | 32 | 4 | 29.280% | 25.834% | 30.709% | 25.292% | 5.977% | 13.790% | 6.098% | 75.8% |
| own | 8 | 32 | 8 | 29.278% | 25.823% | 30.709% | 25.290% | 5.977% | 13.790% | 6.101% | 75.2% |
| own | 8 | 16 | 8 | 29.229% | 25.744% | 30.564% | 25.401% | 5.987% | 13.784% | 6.091% | 75.8% |
| equal | 16 | 64 | 4 | 7.068% | 6.601% | 7.538% | 6.138% | 1.606% | 3.873% | 0.830% | 100% |
| own | 16 | 32 | 8 | 7.045% | 6.583% | 7.501% | 6.128% | 1.607% | 3.870% | 0.831% | 75.3% |

`flow` had not run with individual clocks before registration.
