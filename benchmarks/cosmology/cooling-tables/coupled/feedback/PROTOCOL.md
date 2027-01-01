# Manufactured metal cooling in ordinary and star-forming gas

Registered 31 December 2026 for #547 before execution. Use the existing
double precision one-zone `Interstellar` source with fixed volume, no
transport, gravity, winds or stochastic sampling. Use its default parameters
and a test density threshold of 2 × 10⁻²⁵ kg/m³. This is a manufactured
solution for the coupling of tables to stellar feedback. It supplies
no atomic metal model or physical radiation history. The [hot and cold
gas domains](../../MODEL.md) stay separate.

## Frozen law

Use the [interpolation fixture](../../../../../crates/galaxy-ism/src/cooling_table/tests.rs)
with the temperature scale in the source terms increased by ten for
the condensation test. In SI units let m = 100 Z for opening metal
mass fraction Z and k = (2 + z) × 10⁻⁶. Set specific energy to 10⁴ T
J/kg, gross cooling to ρ k (1 + m) T / 10⁵ and gross external heating
to ρ k (2 + m/4), both in W/m³. The density ρ is that of the hot
component. Set the electron count to zero so Compton exchange vanishes.
Reuse the fixture's test radiation identity, redshift and abundance axes.
Use density nodes (0.1, 2, 5) × 10⁻²⁵ kg/m³ and temperature nodes
(0.5, 1.25, 2, 5) × 10⁵ K. Evaluate the reference directly at the
accepted hot state, independently of table interpolation or energy inversion.

## Independent cases and acceptance

Run each of the eight combinations of redshift 1 or 3, initial Z of 0
or 0.015 and gas at one of two densities on its own REANA worker.
Use 10³⁰ m³ and initial hot temperature 150,000 K throughout. Ordinary
gas has density 1.5 × 10⁻²⁵ kg/m³ and no cold mass. Dense gas has
density 3 × 10⁻²⁵ kg/m³ and 40% of its mass in cold clouds. Use
2 × 10¹² s with 1, 2, 4 and 8 equal steps at fixed redshift. Bind the
opening abundance for each source interval and carry forward the new
metals. Require no retries, phase changes or negative reservoirs.

* Require each integrated gross channel to agree with the independent
  implicit endpoint formula within 10⁻⁹ relative. At the opening,
  require heating to exceed cooling for the pristine cases and cooling
  to exceed heating for the enriched ones.
* Ordinary gas must form no stars. Compare its energy with the exact
  exponential solution at every refinement. Require a decrease by a
  factor of at least 1.8 on each doubling and final relative error below
  10⁻⁴. The cell must warm at Z = 0 and cool at Z = 0.015.
* Dense gas must form stars, inject supernova energy, return metals
  and evaporate clouds at every step. Only the enriched case must
  condense. Require final relative changes below 1% in cumulative
  formed mass and total thermal energy from four steps to eight.
* Check gas plus locked stellar mass, cold mass, metals including
  yield, and thermal energy including radiation, supernovae and thermal energy locked
  into stars after every step. Require residuals below
  10⁻¹⁰ in units of opening gas mass or thermal energy. Require a
  genuine change in the selected metal fraction on the second
  step of the dense runs.

This is a numerical check of the table and source accounting. The
density threshold, time and heating function are artificial. No claim
about a physical cooling curve, a cosmological star formation history,
black hole growth or general spatial convergence follows.
