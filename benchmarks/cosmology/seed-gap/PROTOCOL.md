# Seed aperture ordering on the two recorded clocks

Registered 30 December 2026 after the different seed positions were
observed in the [active sink fixture](../active-k08-clocks/PROTOCOL.md).
This is a post hoc diagnostic of that observation, with no change to
the selection rule, thresholds or integrator.

Use source `3b82cb88c1fc29a8b950a43761cd403c3e493454` and the existing
active serial driver with one process and one Rayon worker. Submit the
shared and mixed cases separately and concurrently to REANA using the
same instrumented executable. In a private build copy only, observe the
ordinary TreePM potential array passed to the existing K08 minimum
selector at a = 0.0101 before any stellar or sink insertion. The solver
must choose the recorded locations. Keep the ordinary driver controls.

For each trajectory report all eligible samples in ascending potential
order, breaking exact ties by the existing catalogue order. Record the
runner-up gap, both sites' ranks, positions, PM, short and total specific
potentials, signed differences and distances from the anchor. Check
whether the translation by (8, 4, −4) lattice spacings maps the entire
periodic matter state to itself at initialization and at seeding. Quantify
the effect on aperture membership and the potential spread among the
gas samples in the same x phase. Distinguish the periodic initial data
from the finite aperture, discretized gravity and the later stochastic
source. No test of a new seeding algorithm or astrophysical equivalence
is intended.
