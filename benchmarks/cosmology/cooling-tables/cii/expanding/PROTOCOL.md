# Expanding [C II] comparison for #547

Plan before any new runs, from `ac367512b`. This is a bounded test of
the [atomic model](../MODEL.md) in the live C3 source. Leave existing
UV, direct, passive and opening-Z histories and the G3 threshold intact.
No inference about stars, black holes, enriched gas outside the line
model, spatial convergence on structured flows or acceptance of C3.

## Policy and controls

Select the zero ionizing-UV background only, with the evolving CMB.
Apply direct H/He rates at exactly zero tracer. At every positive tracer
require a carbon-12 fraction ≤0.003, held singly ionized, in optically
thin ordinary atomic gas without clouds, below the calibrated G3
threshold. Require 100–2,000 K and 10⁻²⁶–2×10⁻²² kg/m³ proper. No
temperature switch to another metal species, floor, extrapolation or
inferred shielding. Use redshifts 0–63 throughout. Bind both table and
selection rule to restart and collective agreement. Test the following
independently before the matched box matrix.

* Exact equality to the direct zero-UV gas, clocks, threshold and budgets
  for pristine gas above the carbon temperature range.
* One mixed ordinary box at z = 12 with common opening pressure near
  400 K and Z = 0, 0.0005 and 0.0025. Compare the per-cell energy
  change against transport alone. Pristine change ≤10⁻¹¹ of opening
  thermal energy. For both positive abundances require a loss, larger
  at higher Z, matching the implicit endpoint table rate within 10⁻⁶
  relative. Require the total to close to the same tolerance.
* Reject illuminated histories, unsupported positive abundances,
  hot enriched gas even at trace Z, dense and cloud-bearing enriched
  states. A step crossing the lower temperature boundary must fail
  without changing gas, gravity, clocks or serial checkpoint bytes.
  An invalid state on one owner must fail collectively.
* Match uninterrupted and restored serial checkpoint bytes after the
  next step. Reject direct and different policies even with the same
  raw table. Require agreement of all readers on a two-to-three-peer
  divided restart, preservation of the incoming global budgets and
  successful continued cooling. These in-process peers exercise the
  distributed source and checkpoint code, without an MPI runtime.

## Matched volume matrix

Periodic comoving cube of side 0.005 Mpc/h with equal numbers of gas
and dark elements on two cubic lattices offset by half a spacing.
Evolve gas with the moving Voronoi solver, γ = 5/3, and both species
with TreePM gravity. No peculiar velocities initially. Use h = 0.678,
Ωm = 0.3, ΩΛ = 0.7 and the cosmic mean total matter density with 16%
in gas. Hold Z = 0.002 initially everywhere. Set an initial 400 K at
z = 12 for net cooling and 110 K at z = 48 for net radiative heating.
Expansion can cool the gas even when radiation heats it. Treat each
volume as one optically thin column with photon escape probability one.
Require line-centre optical depth <0.1 across a single box width at
the worst measured density and minimum temperature, using the
all-ground-state upper bound and thermal broadening.

Increase a by 2% in 4, 8 and 16 equal increments at 4³ and in 16
increments at 8³. Require every requested endpoint. Record the signed
physical transfer per kg, elapsed time, temperatures and proper densities
(extrema and means), gas and metal inventories, formed and drawn stellar
mass and expected SFR. Disable black holes and winds. There is no
measurement of black-hole fuelling. Check the following bounds.

* Gas and metal mass drift ≤10⁻¹⁰ relative, zero stars, formation and
  draws, and the expected nonzero sign of net radiation in each run.
  Require closure of the a²-weighted source ledger within 10⁻⁸ of
  initial scaled thermal energy. Relative scatter of T and ρ about
  the mean and final 4³ versus 8³ mean T and ρ differences ≤10⁻⁶.
* Independently integrate in a, using [two populations](../measure.py)
  directly with 90-digit decimals, no table or source stepper. Use
  ρ = ρ₀/a³, H = H₀√(Ωm/a³ + ΩΛ), net radiative loss L per volume,
  du/da = (−2u − L/(ρH))/a, dQ/da = L/(ρHa), dt/da = 1/(aH).
  Require RK4 with 128 and 256 steps to agree within 10⁻¹⁰ relative
  for final u, signed Q and elapsed t. Use 256 as reference.
* Require relative elapsed time and mean density errors ≤10⁻⁹.
  Require temporal order log₂(|u₄−u₈|/|u₈−u₁₆|) ≥0.8 on each 4³
  ladder. At 16 steps require relative errors ≤10⁻³ in mean u and
  T and ≤0.02 in Q at each resolution.

All builds, tests, integrations, compression and reductions on REANA.
Use individual concurrent workflows for ready independent cases after
the release preflight. Preserve failures, stop at failed prerequisites
and leave historical failures, thresholds and calibrations unchanged.
