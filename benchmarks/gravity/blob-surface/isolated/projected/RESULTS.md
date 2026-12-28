# The impulse needed to balance gravity work

28 December 2026 · [#492](../../../ISSUE_492.md) · [First two grids](PROTOCOL.md) · [Fine grid](FINE.md)

The projected kick satisfies the energy constraint by changing
momentum. Each cell receives the kinetic energy change associated
with its new impulse. The ordinary opening kick, direct acceleration
calculation and MHD fluxes are unchanged. During the closing kick a
single multiplier λ is applied to every acceleration. It is determined
from the actual mass transfers and endpoint potentials. It does not
use pressure, entropy or the desired collapse amplitude as input.

**This is an experimental control.** The force change is substantial.
On 16³ at 64 steps the multiplier ranges from 0.7214 to 0.8390. This
changes the measured gain in specific spin from 9.491% with
[unmodified kinetic kicks](../torque/RESULTS.md) to 8.186%. Balancing
energy this way also changes the dynamics. No default was changed.

![Peak density and the measured closing multiplier through t = 1/8 for three grids](cloud.png)

## What is measured

The gas is on fixed cubic Voronoi cells in a periodic unit cube.
Gravity is isolated, including the ambient gas, with the spline
softening ε = 1/16. G and μ₀ are one. The gas is adiabatic with
γ = 5/3 and initial pressure 0.1. There is no cooling, pressure
floor, refinement or star formation. The
[initial profile and rotation law](../PROTOCOL.md) give the gas a
smooth central density excess and differential rotation. The guide
has Bz = 1/8, and each magnetic run has a zero-field partner. Both
senses of rotation use identical clocks. All quantities use binary64
and the dimensionless units of the original cloud.

The [common 64-step table](../../../ISSUE_492.md) tracks peak density
over the entire box, divided by the mean at the same time. Core
quantities use the same fixed central cube [3/8,5/8)³, distinct from
the spherical mass printed by the solver. Specific spin is signed
Lz/M. The core magnetic energy is the integral of |B|²/2. Polar loss
integrates only outward mass flux through the two z faces of this
cube, with sign reversals resolved between the two Heun stages.
An inward net flux could mask an outward episode. The reported
outward column avoids that cancellation.

D is the sum of magnitudes of the impulse corrections divided by the
sum of magnitudes of both unmodified half kicks on the **same**
states. Changes between trajectories are reported separately.

## Energy and entropy

The [limits](PROTOCOL.md) preceded the runs. Each step and the
cumulative change in gas energy plus isolated pair potential energy
must have absolute error below 10⁻¹⁰. Reconstruct the two endpoint
thermal states from the conserved quantities and actual field.
The total entropy proxy is Σ m log(p/ρ^γ)/(γ−1). Every full step
must have ΔS ≥ −10⁻¹⁰. The reader also checks kick heat, kick entropy,
positivity, all cell and volume budgets, and unscaled direct forces.

Positive spin and guide field, through t = 1/8 with 64 steps.
The pressure minimum includes predictor and accepted states.
The final three columns are the endpoint RMS of ∇·B using the trace
of the cell least-squares field fit and the finite-volume flux sum
with arithmetic and limited shared-face fields, respectively.

<!-- replay: python3 tables.py budgets -->

| Grid | Min p | Max absolute energy error | Smallest ΔS | Cell LS | Face mean | Face limited |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8³ | 0.07899 | 1.042e-13 | +6.458e-06 | 3.859e-04 | 3.859e-04 | 1.819e-03 |
| 16³ | 0.06335 | 5.470e-12 | +1.059e-06 | 8.787e-04 | 8.787e-04 | 1.289e-03 |
| 32³ | 0.04089 | 4.955e-12 | +3.043e-07 | 8.463e-04 | 8.463e-04 | 9.200e-04 |

All 20 projected histories passed, including both field choices
and rotation senses. Across 1,024 accepted steps, the smallest
entropy increase was 2.91 × 10⁻⁷ and the largest absolute departure
from the initial gas plus potential energy was below 5.58 × 10⁻¹².
The largest absolute accumulated kick heat or kick entropy change
was below 1.61 × 10⁻¹⁷ in its respective units. The largest relative
mass drift in the independent reductions was 2.09 × 10⁻¹⁶ or less.

At 32³ the positive guide case first crossed 3.3 on step 54.
Its core gained 30.71% in Lz and 19.91% in mass. The gain in j
was 9.007%, compared with 9.204% without the field. The closing
multiplier ranged from 0.864 to 0.950. The impulse change D fell
from 25.79% to 12.30% to 4.65%, while the peak density and spin
gain were still rising with refinement. No outward polar mass was
measured in any of these histories. There is no converged reference
for this rotating test.

## Sensitivity to the timestep

Only 8³ and 16³ have both clocks. The table uses the guide field
and positive rotation. Changes in j use the signed initial value.
The last column is the difference from the original kinetic control
at the same clock, in percentage points.

| Grid | Steps | Peak / mean | D | Change in j | Difference from kinetic |
| --- | ---: | ---: | ---: | ---: | ---: |
| 8³ | 32 | 2.57269 | 25.09% | +4.01055% | −2.01016 |
| 8³ | 64 | 2.56644 | 25.79% | +3.88868% | −2.13052 |
| 16³ | 32 | 3.31601 | 11.93% | +8.25911% | −1.23151 |
| 16³ | 64 | 3.30972 | 12.30% | +8.18584% | −1.30494 |

The correction grows slightly when the timestep is halved. On the
original face-work states, the [work decomposition](BOUNDARY.md)
locates most of the excess at the periodic seam in the force stencil.
The arithmetic boundary comparison is diagnostic. Even a separate
adjustment for every opposing face pair at the closing stage lacks
capacity on 204 of 256 steps. Coupling the opening kick to the mass
transport remains a candidate for a different experiment.

## Reproduction and limits

The [32-step](steps-32/provenance.json) and
[64-step](steps-64/provenance.json) histories use the build at
`d2adaec331` after [24 Rust tests](rust-controls/provenance.json)
and [six reader controls](controls/provenance.json). The fine build
at `5dd47c48b0` adds 32³ and 32 fixed summation lanes in the fully
opened pair walk. It passed [25 driver tests](fine-controls/provenance.json)
including the lane comparison. All four 32³ histories first
[failed the CFL check](fine-cfl.json) before the first step at
Δt = 1/256. The [clock amendment](FINE.md) kept the original CFL
guard and executable, using Δt = 1/512. No 32³ kinetic control was
run. The two coarser grids use one summation lane.

The [fine records](fine/provenance.json) bind each reduction to the
actual binary, reader sources and solver, surface and work digests.
Each fine workflow requested eight CPUs, eight Rayon threads and
16 GiB. The receipt shows 16 GiB, uncapped cgroup CPU time and
`nproc` reporting one with `OMP_NUM_THREADS=1`. The actual parallel
speedup was not measured. The [six comparison controls](comparison-controls/provenance.json)
confirmed rejection of altered seed, energy, entropy, force, spin
and polar mass records.
The comparison requires the historical spin inputs in the
[raw output archive](../../../../RAW_OUTPUTS.md). From the root,
restore those four files once if missing, then run

```sh
python3 benchmarks/raw_outputs.py fetch benchmarks/gravity/blob-surface/spin
d=benchmarks/gravity/blob-surface/isolated/projected
python3 -B "$d/report.py" 64 | cmp - "$d/results.json"
python3 -B "$d/ladder.py" | cmp - "$d/ladder.json"
```

The ladder command also verifies the torque controls, both torque
releases, CFL failures, frozen energy split and seam bound. For a
native replay download `solver.txt`, `record.faces` and `work.txt`
from each REANA workflow. Use the Python reader command in its
manifest, run from this directory. The first grids use `audit.py`
and the fine grid uses `fine.py`, which calls the same reducer.
The portable comparisons check saved reductions and receipts. Only
the native replay rechecks each face and every endpoint force.

For fresh histories use the declared releases on REANA. Compile the
locked `cosmology` example `gas-blob` in release mode with LTO off,
16 codegen units and `--features large-geometry-budget` for the
fine build. Each history has its own workflow. Recreate the figures
from this directory with Matplotlib and `python3 -B plot.py cloud`
or `python3 -B plot.py boundary`.
