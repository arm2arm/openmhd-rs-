# Divided G3 transfer and gravity control

Registered 30 December 2026 on the source-free divided box at `6db8f337c`,
before running this control. This is a deterministic implementation comparison
on a synthetic high-density lattice. No structure-formation, astrophysical
accuracy or scaling claim follows.

## Cases

Use the [dense expanding-box control](../../../crates/galaxy-sim/tests/cosmic_stars.rs)
with 16³ instead of 4³ gas cells and the same number of dark particles. This
puts at least one 1024-cell ownership block on every rank. Construct only local
input rows in divided runs. Use a periodic comoving cube of side 1 Mpc/h, a
moving Voronoi mesh, binary64, γ = 5/3, and Einstein–de Sitter expansion with
H(1) = 100 and G = 43.0187083681447 in the box units. Start at a = 0.01.
Gas and dark sites have offsets 0.25 and 0.75 lattice spacings respectively,
with a +0.02 Mpc/h offset in x for dark particles in every fourth column,
starting in column one (zero based). Gas has 16% of the mean mass, 60% cloud
fraction and 0.1% metals. Use the existing dense control's thermal energy
and initial [7, −3, 2] km/s peculiar velocity for both species.

Use the existing physical G3 rates, zero UV, evolving CMB, h = 0.678, seed
[17; 32] and target stellar mass 2 × 10⁻⁷ times the initial mass of one gas
cell, in units of 10¹⁰ solar masses/h. Use globally synchronized gravity with
the dense control's accuracy, 32³ PM and comoving softening 0.01 Mpc/h.
Take three successive steps of Δa = 10⁻⁷. No wind, sinks, magnetic field,
adaptation or local clocks. Use the same executable for the standard
undivided source path and divided MPI at 1, 2 and 4 ranks. Give each
independent case its own concurrent REANA workflow with one Rayon thread
per rank and one thread in each numerical library.

## Checks fixed in advance

* Require at least one birth and one missed draw per step, positive cooling,
  smooth formation and supernova energy, and subsequent stellar drift.
* At every endpoint compare the identities, parent cells, birth steps and
  epochs, gas, dark and stellar records, per-cell expectations and current
  forces by rank-independent bitwise fingerprints. Report any difference.
  Include all four gas tracers and the full stellar kinematics and transfers.
* Compare the global source budgets, expected locked SFR and energy against
  the undivided control at relative tolerance 10⁻¹¹. For a scaled binding
  difference use the larger magnitude of the two bounding scaled potential
  energies as the reference scale. Zero fields must stay zero.
* Check conservation of gas plus stellar mass and of metals after smooth
  enrichment to 10⁻¹¹ relative across the three steps. At the first step
  compare with an otherwise identical unsourced run. Require mass, all
  momentum components, thermal energy after the recorded scaled source and
  kinetic energy to close to 10⁻¹¹ of their nonzero unsourced magnitudes.
* In a separate four-rank failure case require collective rejection of
  mismatched seeds, mismatched endpoints and one bad metal fraction.
  Verify unchanged live state after rejection, repair the cell, and require
  the same first accepted endpoint as in the clean case. Refuse the ordinary
  stellar checkpoint for a divided run.

The [single-process source tests](../../../crates/galaxy-sim/tests/cosmic_stars.rs)
remain independent regressions. Keep failures visible and record the precise
scope of any reruns.
