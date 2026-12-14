# Gas-driven gravity on a periodic wave

14 December 2026 UTC · [Plan and two stopped release checks](PLAN.md) · [Measurements](../../../../../../../../tests/reference/m4_face_work/643fc64d52/measurements.csv) · [Run record](../../../../../../../../tests/reference/m4_face_work/643fc64d52/checks.json)

The gas moved the Voronoi generators and changed cell widths in all
12 plane runs. All 12 translating controls also passed. Two independent
launches produced identical raw traces and reports for every case.
All 24 cases reproduced the joint checkpoint continuation exactly and
the archive replay recovered all 72 gravity intervals. Each pair of
launches counts as one measurement.

The gas work residual persisted when the gas chose the plane speeds.
At 8³ gas cells and the finer timestep, its magnitude changed by 1.1%
to 2.1% compared with translation. At 16³ force nodes, increasing
the particle sample from 8³ to 16³ reversed its sign in both arms.
The smallest absolute residual therefore gives a poor basis for
selecting the force law.

## What moved

This is a nonexpanding, periodic 3D ideal MHD wave with variation
along x. Each axis uses one normal velocity per coordinate plane.
The gas first receives a gravity half-kick. Each of the two hydro
windows recomputes the plane means and applies one predictive Lloyd
correction with the [existing cap](PLAN.md). For each interval,
the replay predicts the first plane velocity from the kicked gas,
then checks the intermediate positions implied by the recorded
endpoint and last velocity. The second velocity differs from the
first in every interval. It is measured from the solver and is not
a second independent hydrodynamic solution.

At 8³ gas cells, 16³ force nodes and 8³ particles the largest
final width exceeded the initial width by 0.169% at H and 0.130%
at H/2. Halving the gravity interval doubles the number of Lloyd
corrections over the same physical time. The mesh paths also differ.
The wrapper now permits the shared restart format on an unedited
product grid. Splits, merges and a restart claiming a previous
single-site edit remain rejected for plane motion.

## Work and total energy

All energy columns below use 10⁻⁶ box energy units and retain signs.
Gas work means the gas kick work from particles plus the change in
particle potential sampled by moving gas mass. Total change includes
both cross terms, both self terms and the diagonal correction for
particle self energy. The three grid columns give counts per axis.

| Gas | PM | DM | Gas work at H, fluid | Gas work at H/2, fluid | Gas work at H/2, drift | Total change at H/2, fluid |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 8 | 8 | 34.623 | 34.617 | 34.619 | 33.870 |
| 4 | 16 | 8 | 36.024 | 36.016 | 36.016 | 33.234 |
| 8 | 8 | 8 | 0.36142 | 0.37116 | 0.37907 | −0.66872 |
| 8 | 16 | 8 | 0.39477 | 0.40067 | 0.39269 | −2.7011 |
| 8 | 8 | 16 | 0.34884 | 0.35823 | 0.36582 | 0.70973 |
| 8 | 16 | 16 | −0.76127 | −0.75124 | −0.74276 | −1.2387 |

At 8³ gas cells, 16³ force nodes and 8³ particles, the H/2 gas
residual of +0.401 combines terms of approximately +9.075 from force,
−12.345 from flux and +3.671 from motion, plus a small temporal
term. The particle self residual is −3.362. Retain the spectral
reference and both particle resolutions in subsequent comparisons.

## Independent calculation

Use the [registered initial state and units](../../PLAN.md), binary64,
G = a = μ₀ = 1, γ = 5/3, a constant longitudinal field (1/4, 0, 0)
and a unit periodic cube. Gas and particles each have unit total mass.
The independent calculation integrates cloud-in-cell weights over
each x interval bounded by periodic Voronoi midplanes and uses the
unchanged transverse integrals. It solves the two Fourier fields,
checks reciprocity, removes each particle's own CIC energy, replays
both kicks and scatters every signed mass and conserved transfer.

For a fixed mean particle potential, let I be its integral over
a cell of volume V and ψ = I/V. Over an interval the exact product
identity gives

```text
mean(V) Δψ = ΔI − mean(ψ) ΔV
```

Recover ΔI from signed front and back slabs using midpoint quadrature
on each trilinear piece. Use the ratio of mean mass to mean volume
in the motion term. Omitting the ΔV term fails the independent
nonuniform test. The additional transverse postings of the plane
control canceled cell by cell to 2.80e−17.

| Diagnostic | Upper bound on absolute difference |
| --- | ---: |
| Mass, momentum and energy after subtracting applied work | 1.83e−13 |
| Independent first Lloyd speed | 1.44e−13 |
| Gas and particle acceleration reconstruction | 2.12e−15 |
| Cell least-squares, face-mean and limited-face magnetic divergence | 1.28e−16 |
| Direct slab and motion identities | 1.31e−17 |
| Four source budgets versus total energy change | 1.71e−17 |

These upper bounds measure agreement with the discrete calculation.
The signed energy changes are in the first table. No interval lost
mass-weighted mean log(P/ρ^γ). The minimum increase was 2.06e−6.

## Reproduce the comparison

Use the repository root. The standard library check verifies archive
digests, frame counts, summaries and all twelve earlier drift
controls. Full replay also reads the gas, particle, generator and face
histories. The recorded runtime used Python 3.10.20 and NumPy 1.26.4.

```sh
d=benchmarks/m4/adaptation/volume/work/flux/refine/fluid
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B "$d/test_moving.py" -v
python3 -B "$d/review.py"
python3 -B "$d/review.py" --replay
```

Build the physical driver from `643fc64d52b16e081565f96c172ff1a9d4d8c427`.
The release used Rust 1.97.1 and a stripped executable. The locked
release passed 38 cosmology, 17 driver and six adaptation tests and
strict Clippy. Jobs 2791–2793 passed 13 independent controls.
Use the published scripts for the two invocations below in order,
in separate four-core, 8 GiB allocations. Substitute the absolute
path and SHA-256 of that build. Use a fresh shared output directory.

```sh
case_name=fluid-spectral-g8p16-sub2
python3 -B "$d/campaign.py" "$out" "$driver" "$digest" "$case_name" 1
python3 -B "$d/campaign.py" "$out" "$driver" "$digest" "$case_name" 2
```

The second command independently rereads its first level before
launch. Use the six [registered grids](PLAN.md) with both motion
prefixes. The initial campaign used a development copy of the
integrator replay. The repeated campaign used the separate plane
module, leaving the frozen earlier scripts unchanged. Jobs 2818–2821
compared original and repeated traces and measurements before
packaging the repeat. Jobs 2822 and 2823 read the four archives,
including full numerical replay in 2823. Timings are local to the
recorded execution and do not enter the identity comparison.

The next comparison should separate the effect of generator motion
from the frequency of Lloyd correction, then test a nonsymmetric
cloud with live gravity. These small, short waves leave changing
topology, expansion, adaptive collapse and multilevel cosmology open.
