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

## Replay

The [workflow records](rows/provenance.json) preserve the binary
and output digests and the lossless compressed histories.
Run from this directory with Python 3.

    python3 -B rectangular.py rows --through seed
    python3 -B rectangular.py rows --through 16
