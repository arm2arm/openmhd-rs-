# Star formation and escaping gas in a live isolated galaxy

Registered 26 December 2026 before running the experiment. Run the existing
[galaxy driver](../../../crates/galaxy-sim/examples/galaxy.rs) at level 1,
alone with seed 1 and no black hole, for 200 Myr. This is the standard
[3D model](../merger-3d/README.md) with live halo, stellar disk, bulge,
8 × 10⁹ solar masses of disk gas, an ambient medium and a closed 500 kpc
cube. Keep gravity, cooling, mesh adaptation and stellar draws enabled.
Use two separate concurrent REANA jobs with the same tested executable,
two MPICH ranks, four Rayon workers per rank, one thread per FFI library
and 8 GiB each.

* **Wind** reserves 25% of the original supernova energy and targets two
  gas masses launched per unit expected stellar mass locked. These are
  illustrative order-unity loading parameters, also used in a
  [published weak-wind prescription](https://arxiv.org/pdf/astro-ph/0510729#page=5).
  Here the [paired model](../../../docs/galaxy/KINETIC_WINDS.md) deducts
  the energy from the thermal source and keeps all gas coupled.
* **Control** uses the original thermal model with no wind. This comparison
  includes the effect of changing the thermal closure and its threshold.
  Keep both cases even if the result is zero.

Restart the driver every 5 Myr to read a complete double-precision state,
including gas velocities absent from the picture files. Verify its checksum
and time. Retain the time series, launch counts, energy budget, history of
mesh edits and source refusals. Measure the mean net star formation rate
from changes in smooth expected locked mass divided by elapsed time.
Report the instantaneous rate and realized stellar particle mass separately.

## Escape diagnostics

Use the centre of mass and velocity of the old stellar disk and bulge.
Estimate the live spherical gravitational potential, zero at infinity,
by summing −G m / max(r, rᵢ) over gas and all particles. Use the gas
generators for positions and conserved momenta divided by masses for
velocities. Treat outward gas with v² > −2Φ as ballistically unbound.
This diagnostic omits thermal energy, pressure work, later encounters
and departures from spherical symmetry.

Measure gross outward and inward flux, and the outward unbound subset,
in shells at 20 kpc (15–25) and 200 kpc (180–220). For each shell sum
m |vᵣ| / Δr over the selected gas. Integrate with the trapezoidal rule
at 5 Myr cadence. Record an independent crossing diagnostic by matching
stable gas IDs from inside to outside each radius and requiring outward
unbound motion at both samples. Count the smaller endpoint mass for such
crossings. Mesh generators are not Lagrangian tracers. Splits, merges,
mass exchange and short crossings can bias this estimate. Also record
the mass currently outward and unbound outside each radius, and flux away
from the midplane in 1–3 kpc slabs within cylindrical radius 15 kpc.

Report shell occupancy and distinguish ambient gas, ordinary circulation,
repeat launches and escaping candidates where the data allow. Closed walls
prevent gas from leaving the domain. No measurement here can establish
permanent escape to infinity, convergence or physical calibration.
