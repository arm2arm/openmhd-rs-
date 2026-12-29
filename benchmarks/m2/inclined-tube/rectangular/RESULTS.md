# The first grid doubling for the inclined tube

## Capacity and seed identity

The [initial build](capacity/provenance.json) passed 19 controls.
The [fine seed](capacity/seed-32.txt) exceeded its geometry capacity
before initialization. No trajectory used that build. The second
build at `2dc7156a0e` enabled the [registered larger
capacity](PROTOCOL.md#geometry-capacity-correction-before-the-second-build)
and added an explicit preflight. All seven library workflows,
six example checks and seven Python checks passed. The two
[seeds](through-seed.json) passed before the trajectories.
The N = 16 seed matched the original output byte for byte.

| Transverse N | Cells | Initial ⟨B²⟩ in code units | Energy / continuum |
| ---: | ---: | ---: | ---: |
| 16 | 8,192 | 2.6854810 × 10⁻⁷ | 0.849522 |
| 32 | 65,536 | 2.9584011 × 10⁻⁷ | 0.935857 |

The potential is sampled at cell centres. Its discrete curl already
loses 15.05% and 6.41% respectively against the continuum energy.
The transport ratios below divide by each discrete initial value.

## Solver check at N = 16

All three [64-step histories](through-16.json) passed. Every one
of 384 predictor and corrector stages had a nontrivial right-hand
side and needed no conjugate-gradient iterations. The peak reported
projection residual was 4.92 × 10⁻¹⁴. The 27 saved frames agreed
with the [original iterative runs](../RESULTS.md#short-transport-control).
The largest absolute changes were 4.09 × 10⁻¹⁴ in any conserved
integral per volume and 1.25 × 10⁻¹⁴ in pressure. The peak vector
changes divided by 10⁻³ were 7.00 × 10⁻¹³ for potential and
5.45 × 10⁻¹³ for field. These comparisons test the linear solve
on this grid. They measure neither speed nor absolute physical accuracy.

At t = 1/16, the fixed-grid energy ratio was 0.999783 and the
axial ratio was 0.0005104. Both are outside the corresponding
[Figure 15 reading ranges](../FIGURE15.md). Changing the solver
alone leaves the discrepancy intact. The boost translates the fixed
problem to another frame. The comoving run uses rigid translation,
so it does not test a deforming mesh. The paper omits moving-mesh
axial curves.

## At t = 1/16 on 32 × 32 × 64 cells

All three [128-step runs](through-32.json) passed the registered
engineering checks. Each of the 768 stages had an active right-hand
side, with no iterative fallback. The largest projection residual
was 7.67 × 10⁻¹⁴. After unboosting, the final field differed from the
fixed case by 1.65 × 10⁻¹⁵ in volume-weighted vector L₁ divided by
10⁻³. The largest conserved-density component L₁ difference was
1.25 × 10⁻¹⁴. Translation in the last column uses the original
discrete field displaced by exactly (2, 2, 4) cell widths in the
fixed frame, or zero relative to comoving owners.

| Motion | N | Energy / initial | Mean absolute axial field / initial RMS | Translated field vector L₁ / 10⁻³ |
| --- | ---: | ---: | ---: | ---: |
| Fixed | 16 | 0.99978295 | 0.000510385 | 0.00517066 |
| Fixed | 32 | 0.99985975 | 0.000517633 | 0.00409706 |
| Boost | 32 | 0.99985975 | 0.000517633 | 0.00409706 |
| Comoving | 16 | 0.999999740 | 4.5510 × 10⁻⁷ | 7.5208 × 10⁻⁷ |
| Comoving | 32 | 0.999999753 | 3.9606 × 10⁻⁷ | 6.5669 × 10⁻⁷ |

The fixed-grid translation error fell by 20.76%. Its axial ratio
**increased** by 7.25 × 10⁻⁶. The three raw RMS divergences also
increased, by 3.66 × 10⁻⁵, 3.66 × 10⁻⁵ and 5.19 × 10⁻⁵ respectively
in field per unit length. The initial field has a discontinuity
at the tube boundary. These two samples do not establish an order
of convergence.

| N and motion | Least-squares trace | Arithmetic faces | Limited faces |
| --- | ---: | ---: | ---: |
| 16 fixed | 9.9445 × 10⁻⁵ | 9.9445 × 10⁻⁵ | 1.7576 × 10⁻⁴ |
| 32 fixed or boost | 1.3606 × 10⁻⁴ | 1.3606 × 10⁻⁴ | 2.2762 × 10⁻⁴ |
| 32 comoving | 1.3847 × 10⁻⁴ | 1.3847 × 10⁻⁴ | 2.7744 × 10⁻⁴ |

The [published N = 32 fixed-grid readings](../figure-15/readings.csv)
are 0.983916 [0.983231, 0.984622] and 0.00111697
[0.00107366, 0.00114802]. OpenMHD's signed differences are
+0.015944 in energy ratio and −0.00059933 in axial ratio.
Both exceed the sensitivity to line width. The paper's native
initial data and timing are unavailable. The comparison cannot
identify the source of the discrepancy.

[The comparison plot](grid-comparison.pdf) shows the two resolutions
against both panels. Recreate it with Matplotlib using
`python3 -B compare_grids.py grid-comparison.pdf`. The [registered
full crossing](full/PROTOCOL.md) extends these three short histories
and keeps their initial segments for a byte-for-byte comparison.

## Replay

The [workflow records](rows/provenance.json) preserve the binary
and output digests and the lossless compressed histories.
Run from this directory with Python 3.

    python3 -B rectangular.py rows --through seed
    python3 -B rectangular.py rows --through 16
    python3 -B rectangular.py rows --through 32
