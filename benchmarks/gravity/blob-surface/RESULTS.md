# Magnetic cloud budgets through fixed surfaces

The gravity and stationary-control runs passed the [22 original checks](baseline.json)
and the [surface comparison](balances.json) on REANA. Seven checks
of the ledger and reader preceded both runs. The [receipts](rows/provenance.json)
identify the release build and all nine workflows. The initial field was
uniform and vertical. The gas was at rest. The two volumes use fixed
unions of whole cells in the same 8³ magnetized box.

| Gravity on, t = 0.125 | Core | Offset |
| --- | ---: | ---: |
| Fractional mass gain | 0.0640303 | 0.0266393 |
| Inward mass | 0.00242227 | 0.000988642 |
| Outward mass | 0 | 3.79 × 10⁻¹⁹ |
| Final / initial magnetic energy | 1.107984 | 1.052323 |
| Largest normalized angular momentum residual per step | 4.21 × 10⁻¹⁹ | 1.16 × 10⁻¹⁸ |

In the core, the net energy carried across faces was 0.000362715 and
gravity added 0.0000557914. The total agrees with the change in stored
MHD energy. The control had no measurable mass gain or magnetic energy
change. Because the volume is fixed, the field-energy change includes
transport through its surface. The observed mass gain gives no evidence
of an escaping wind. Rotation, extended collapse and a resolved outflow
remain outside this comparison.

See the [protocol](PROTOCOL.md) for units, normalization, torque arms,
and how the two stages resolve changes of direction. Rerun both readers
from this directory with

```sh
python3 -B ../gas-blob/check.py --magnetic rows/gravity.txt rows/control.txt
python3 -B check_surface.py rows/gravity.faces.gz rows/control.faces.gz rows/gravity.txt rows/control.txt
```

## Reversing the initial spin

All four [rotating clouds](SPIN.md) passed their registered budgets
and reversal checks at t = 0.125. The largest difference between the
two senses of rotation across the seven centred comparisons was
2.23 × 10⁻¹⁶ or less. Both signs retained their initial angular
momentum direction. The [full results](spin/summary.json) include
the asymmetric offset region, which has no reversal requirement.

| Centred core, either spin | With gravity | Without gravity |
| --- | ---: | ---: |
| Final / initial mass | 1.059132 | 0.992240 |
| Final / initial signed Lz | 1.056116 | 0.955090 |
| Final / initial Lz per unit mass | 0.997152 | 0.962560 |
| Final / initial magnetic energy | 1.101620 | 0.997142 |
| Gross incoming mass | 0.00242274 | 0.00060806 |
| Gross outgoing mass | 0.00018576 | 0.00090162 |
| Outgoing mass through z faces | 0 | 0.00001859 |

Gravity increased the core's total angular momentum magnitude by
5.61% while its mass increased by 5.91%. The specific angular
momentum magnitude fell by 0.285%. For positive rotation, Lz rose
from 1.24171 × 10⁻⁴ to 1.31139 × 10⁻⁴. The integrated surface,
internal lever-arm and gravity contributions were +9.89856 × 10⁻⁶,
−2.94035 × 10⁻⁶ and +9.79145 × 10⁻⁹. Their signs reversed with
the spin. Ignoring the internal contribution would misstate the
change even on this fixed Cartesian grid.

With gravity, the volume RMS divergence was 2.66321 × 10⁻⁴ for
both the cell least-squares estimator and the arithmetic-face
estimator and 8.30806 × 10⁻⁴ for the limited-face estimator.
The core gained magnetic energy as gas crossed its boundary.
There was outward transport along x and y but none through the
two z sides. Neither the core budget nor the periodic boundary
establishes escape or sustained outflow.

The [receipts](spin/provenance.json) cover five Rust controls, nine
reader controls and four trajectories on REANA at `2f7b40dce3`.
Replay with `python3 -B spin.py spin` from this directory.

## The sign of the specific angular momentum change depends on resolution

With the [same physical cube](SPIN_GRID.md), positive initial spin and
gravity on, the specific axial angular momentum **fell by 0.284% on
8³ and rose by 4.552% on 16³** at the same time and step size.
Halving the step on 8³ changed that measurement by less than 0.001
percentage points. The coarser result does not establish magnetic
braking. Both mass and total axial angular momentum grew on both
meshes. Refinement changed which grew faster.

Each column reports 100 times the final-to-initial ratio minus 100,
for positive spin. The negative spin has reversed angular momenta
and the same ratios to roundoff. No process reached a later epoch
than 1/8.

| Gravity | Grid | Steps | Mass | Axial angular momentum | Specific axial angular momentum | Magnetic energy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| On | 8³ | 16 | +5.9132% | +5.6116% | −0.2848% | +10.1620% |
| On | 8³ | 32 | +5.9152% | +5.6144% | −0.2840% | +10.1634% |
| On | 16³ | 32 | +10.5659% | +15.5989% | +4.5520% | +16.5160% |
| Off | 8³ | 16 | −0.7760% | −4.4910% | −3.7440% | −0.2858% |
| Off | 8³ | 32 | −0.7758% | −4.4901% | −3.7434% | −0.2857% |
| Off | 16³ | 32 | −0.1964% | −0.8082% | −0.6130% | −0.3487% |

In the 16³ gravity case the positive-spin core gained 0.004107
mass units through inward transfers and lost 0.0001084 through
outward ones. The two z sides had no outward mass. The gravity-off
case transported 4.91 × 10⁻⁹ mass units outward across those sides.
At 16³ the gravity-on volume RMS divergence was 2.7972 × 10⁻⁴
for both the cell least-squares trace and the arithmetic-face sum,
and 5.3298 × 10⁻⁴ for the limited-face sum. Only the last of these
three decreased under spatial refinement. Both gas and force meshes
changed and the initial velocity was sampled at different centroids.

All [22 preflights and 12 runs](grid/provenance.json) completed
on REANA. The four original solver streams and uncompressed face
ledgers reproduced byte for byte. Across the new runs the largest
local step residual was below 2.60 × 10⁻¹⁶, the largest normalized
region residual below 6.12 × 10⁻¹⁶ and the largest spin reflection
error below 2.23 × 10⁻¹⁶. These validate the accounting. The change
of sign rules out a resolution-independent interpretation here.

The driver used revision `0df7f1ac13` and the [per-case reader](spin_grid.py)
used `63138040`. Raw ledgers remain in the individual REANA workspaces.
Run `python3 -B compare_grid.py grid` here to check the receipts
and [signed comparison](grid/summary.json) from the reduced records.

## Why the measured rotation changes sign on refinement

**The largest change is in angular momentum crossing the boundary.**
With gravity on and 32 steps, the two grids differ by 4.8361 percentage
points in the change of specific angular momentum. The surface term
adds 7.2733 points and the change in mass subtracts 3.9714. The
cell-centre lever arms add 1.5496 points. The direct gravitational
torque contributes only −0.0154 points. Gravity also affects the
flow through the surface, so its total effect cannot be inferred
from its direct torque.

This post hoc reduction of the original twelve histories uses the
same cube and endpoints. Write j = Lz/M. Divide each signed increment
in Lz by M₁j₀ and subtract the net inward mass divided by M₁. The
result is exactly j₁/j₀ − 1. The mass term includes both directions
of transport. The lever-arm term shifts the momentum applied at each
incident face to the discrete cell centre. It includes internal faces.

| Gravity | Grid | Boundary | Lever arms | Direct torque | Mass | Change in j |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| On | 8³ | +7.5284 | −2.2350 | +0.0075 | −5.5848 | −0.2840% |
| On | 16³ | +14.8017 | −0.6854 | −0.0080 | −9.5562 | +4.5520% |
| Off | 8³ | −3.9083 | −0.6170 | 0 | +0.7819 | −3.7434% |
| Off | 16³ | −0.6834 | −0.1264 | 0 | +0.1967 | −0.6130% |

Entries are percentage-point contributions at 32 steps. The largest
closure error across all histories was 8.27 × 10⁻¹⁶ in fractional
units. The largest difference of any normalized term under spin
reversal was 2.78 × 10⁻¹⁷. The initial j for positive spin is
0.00328234 at 8³ and 0.00360316 at 16³. Sampling the same velocity
profile at different centroids changes the initial discrete moment.
The surface term includes the full numerical momentum flux. It does
not isolate magnetic stress or establish a converged braking rate.

In the [field pairs](field/RESULTS.md) at the same clock, the
zero-field self-gravitating core gained 0.285% on 8³ and 4.777%
on 16³ in specific angular momentum. Adding the field reduced
those changes by 0.569 and 0.225 percentage points. The difference
between the gravity-on and gravity-off field effects changed sign
under refinement.

Run `python3 -B specific.py | cmp - grid/specific.json` in this
directory to reproduce the [signed decomposition](grid/specific.json).
The [reader](specific.py) first verifies the original comparison,
input manifest and output hashes. All [three analytic controls](specific-controls/provenance.json)
passed separately on REANA. They cover mass dilution, cancellation
between moment terms and rejection of incomplete budgets.
