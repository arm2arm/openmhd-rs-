# Reciprocal gravity on individual clocks

## Scope and controls

Use the periodic unit cube, fixed scale factor one, G = 1, magnetic
permeability one, γ = 5/3 and binary64 arithmetic. This experiment
uses a project discretization of gravity. All gravitational fields
use the same 8³ periodic spectral Poisson grid. Gas uses the
[volume integrals of the CIC hats](../adaptation/volume/README.md)
and 64 live particles use point CIC. Each particle has mass 1/16.
The potential energy diagnostic subtracts the particle diagonal
from deposited energy. Keep the native kinetic work of every kick.

The [driver](../../../crates/cosmology/examples/adaptive_gravity/contacts/blocks.rs)
compares three paths, each with a mixed gravitational schedule and
a uniform fine control. Use one, two and four gravity blocks per
fixed interval and repeat on the other node. Give each case four
Rayon workers, one BLAS thread and 10 GiB. Keep a failed case and
investigate before submitting its finer comparisons.

* **Adaptive** starts with 64 irregular cells, a spatially varying
  potential, nonzero mean field and three-dimensional velocity.
  Use the [existing fixture](../../../crates/mhd-vector-pot/examples/adaptive_mesh/fixture.rs)
  with one Lloyd iteration and a sound-speed fraction of 0.1. At
  the start of each of four intervals of length 2⁻²⁰, apply a single
  mass-selected split or merge, alternating in that order. Record
  the potential change at each edit separately from continuous work.
* **Boost** adds (1/4, −1/8, 1/16) to both species and to the MHD
  reference velocity on the adaptive path. The PM grid remains fixed.
  Compare generator and particle coordinates after removing the
  boost displacement, conserved gas momentum after removing the
  mass times the boost, and particle velocities in the common frame.
* **Contact** uses the [27-cell chain](../topology-clocks/RESULTS.md)
  and its magnetic wave with prescribed motion. The contact is at
  (3/8 + 1/2048) H in the first of two H = 1/256 intervals.
  Independently integrate the face rates and geometric correction
  on all three refinements of the changing-neighbour window.

## Clocks and work

For the mixed comparison assign bin equal to the persistent entity
counter modulo three within each species. This prescription exercises
three rates without tuning the bins to the observed forces. In the
control assign bin two everywhere. A block contains four finest
gravity intervals h. Each interaction uses the shorter of the
two clocks. At the five boundaries, multiply the accelerations of
the active pairs by their strides (4, 2 or 1) before taking half
kicks of duration h/2. Interior boundaries supply both half kicks
from one field. The mixed schedule requires 3, 2, 3, 2 and 3
masked solves. The control requires one solve at each boundary.

The hydro caps in both runs are h and h/2. Each force interval
contains ordinary individual hydro ticks or a reviewed contact.
Reassign gravity bins after edits. Allow a restart only between
blocks. Inject a final force failure to verify rollback of both
species and reject a restart with different clocks.

## Checks and measurements

Require the complete five-boundary schedule, distinct populated
bins in mixed runs, expected edit identities, mixed gas commits,
positive pressure and mass, unit total volume and finite fields.
Check the maximum absolute component of the net weighted force,
gas geometric closure, mass and momentum changes, and mechanical
energy change less both kick works against 10⁻¹⁰ in code units.
Verify that each contact branch has both births and deaths, a
nonzero count of deferred contacts, no pending flux at its end
and a passing refinement review. Require an exact replay of all
reported second-half states and byte-identical final native files
after a midpoint restart. Compare complete output on both nodes.

Report total energy change including potential, remap contributions,
the three independent divergence maxima (cell linear least squares,
arithmetic face and limited face), and changes in gas and particle
solutions under refinement. Compare the schedules at equal hydro
resolution. No threshold on energy convergence, boost invariance
or speed is set by this experiment. Expansion, tree forces,
distributed owner changes and sustained collapse remain separate.
