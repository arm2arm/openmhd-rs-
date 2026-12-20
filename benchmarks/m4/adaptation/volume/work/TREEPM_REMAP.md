# Matched TreePM gravity across a conservative gas edit

## Registration before running

Use the [adaptive conservation checks](../../GRAVITY.md) on a
zero-duration split and rejoin. The [Gaussian PM](../../force_reference/TREEPM_LONG.md),
[gas–gas](../../force_reference/SHORT_GAS.md), [gas–point](../../force_reference/SHORT_CROSS.md)
and [point pair](../../../../../docs/C1_TREEPM.md) terms must all
use the same instantaneous masses, positions and split. Subtract
only the PM particle diagonal and its mass derivative. Sum the
three short terms once each. Keep the old product-rule errors.

Use the binary64 periodic cube of length 2 at scale factor one,
G = 1.3, 32³ CIC, spline softening 0.01, exact point pairs and base
short quadrature. Initialize eight unit gas cubes at rest, density
and pressure one, γ = 5/3, zero vector potential and cleaning scalar,
and mean B = (1/8, −1/16, 1/4). Use three distinct particles.

| Mass | Position | Specific canonical momentum |
| ---: | --- | --- |
| 0.1 | (1.94, 0.50, 1.80) | (0.25, 0, −0.125) |
| 0.2 | (0.01, 0.47, 1.83) | (0, 0.125, 0.25) |
| 0.3 | (0.61, 1.34, 1.68) | (−0.5, 0.25, 0) |

Use the synchronized `AdaptiveSteps3::adapt_mass_coupled` transaction.
Limit the edit to one insertion with threshold 0.95. At a cubic
vertex the new cell is the octahedron Σ|xᵢ| ≤ 3/4. It has volume
9/16, with 9/128 transferred from each of eight donors. Remove just
that cell with threshold 0.7. Require the exact original inventory
after rejoining and compare the five conserved gas components per
original owner. If the moving MHD stencil cannot represent the eight
cells, stop and retain the failure before considering a separate
geometry-only exercise.

* Preflight the two edits and a failed gravity preparation. Require
  byte-identical gas checkpoint on rejection, including the allocator.
  Reject stale maps, invalid inputs, repeated particle IDs, overflow
  and exhausted limits. Check exact budget and one less. Difference
  the combined energy in a gas and a particle mass to 2e−7 with
  centered steps of 1e−5.
* At every stage require net force and half the mass-weighted
  potential identity within 2e−11. Require unchanged gas deposit
  per PM node, each binding component, particle acceleration and
  potential, and integrated gas reaction within 1e−10. Compare
  particle fields to the point-only Gaussian solve plus the uniform
  gas potential. Use the independent shell integral for the gas
  short binding and cross term. Compare gas fields by owner after
  rejoining. Individual gas accelerations can change on the split.
* Require zero elapsed time, exactly unchanged particles and zero
  kick work. Require positive pressure, mean field within 1e−9 and
  gas mass, momentum and energy conserved within 1e−10. Report
  signed total energy changes separately. No impulse, drift or
  thermal compensation is applied during the edit.
* Bound CIC candidates by 1,000,000 and short work by 500,000,000
  units per state. Run preflight and focused tests before the
  release pilot on nnewl2. Limit the pilot to 15 minutes. Keep
  one active job at a time with ≤5 cores and single-threaded inner
  libraries. Stop on failure. No evolving kick, deformation or
  collapse conclusion follows from this control.
