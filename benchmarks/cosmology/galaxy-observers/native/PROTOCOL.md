# Native observer integration control

30 December 2026 UTC, before execution. Use solver sources at 198c1198f,
the [existing observer](../INTERFACE.md), and only the single-process
nonmagnetic [dense G3](../../../../docs/galaxy/COSMIC_STARS.md) driver.
The earlier [archive-only findings](../README.md) remain on record.
No C3 production or zoom evolution, MPI comparison or physics gate.

## Fixed sample

Three independent serial REANA workflows. Each calls the unchanged
cosmic-box driver on 4³ prepared gas cells plus 4³ dark particles in a
periodic 50 comoving Mpc/h cube. Start a = 0.01, h = 0.678, target
mass 1e-12 in 10¹⁰ Msun/h, CLI seed 17 (u64 little-endian followed by
zeros). Resume from the previous checkpoint in the same folder at
each requested endpoint. Do not compare distinct stepping paths.

| Case | Endpoints | K08 seed epoch, anchor, physical kpc/h | Kinetic fraction, loading |
| --- | --- | --- | --- |
| dense | 0.0100001, 0.0100002 | off | off |
| seed | 0.0100001, 0.0100002 | 0.0100001, 0, 1 | 0.1, 2 |
| active | 0.0101, 0.010101, 0.010102 | 0.0101, 0, 245 | 0.1, 2 |

The first two reuse the existing stellar and K08 driver restart cases.
The last follows the short [coupled K08](../../k08/PROTOCOL.md) sequence
through the CLI. Its seed encoding and driver settings differ from the
in-memory test. Do not require agreement between those distinct runs.
Require the seed to remain frozen for seed and to activate at the first
requested epoch for active, with positive subsequent accretion and heat.
No positive wind event count is required.

## Endpoints and checks

* Keep the native TSV histories and initial and requested checkpoints.
  Check restart.bin against each endpoint and require the previous TSV
  contents to remain exact prefixes. Observe both final history and
  overlapping exports through each restart, requiring identical budgets.
  Use the solver's checksummed loader and round-trip each endpoint byte
  for byte before exporting live masses and positions. Gas uses home()
  centroids, stars use current positions. Preserve all namespace-zero
  IDs as 32 hex digits (cells, then dark, then stars). Use the sole
  unlabelled BH as counter 0 in namespace 1. Check parent, step, mass,
  metals, ID, elapsed time and birth epoch against each birth record.
* Build periodic DM FoF at 0.2 mean spacing and the existing 64-member
  floor at each endpoint. Include every live carrier in the coeval
  observer. If no qualifying groups exist, report the empty sample and
  all inventory as field. Never insert an artificial halo. Independently
  sum stellar mass at minimum-image distance ≤ Rphysical/(1000 a)
  from the hole, compare to host_stars. This is a separate aperture.
* Independently integrate proper time using the flat ΛCDM asinh age
  formula with Ωm = 0.308, H₀ = 100 h km/s/Mpc. Check per-step and total
  observer densities in Msun/yr/comoving Mpc³ with 31557600 s/yr.
  Use the driver's locked SFR, return fraction 0.1, summed birth masses
  and independent box/time conversions. No gross inference from the
  change of an aperture. Check gas + stellar + hole mass against the
  initial checkpoint and analytic gas mass (Ωb = 0.0482). Quantify the
  change in gas against births plus BH transfers. Cross-check live
  metals against the initial sum plus yields. Check seed and accreted
  counters, heat = 0.005 ΔMacc c² in box units, and wind credit against
  spent plus pending energy. Keep backflow, escaped mass and actual
  outflow unknown. Gas already contains any kicked mass.
* Require exact categorical, identity, replay and count results. Compare
  numerical identities at 1e-10 relative or 1e-12 absolute in their
  stated units. Normalize inventory differences by initial inventory,
  use direct sums for transfers, and report maxima and signed residuals.
  Retain failures. These are observer checks on a manufactured fixture.
* Locked release build, no LTO, format and clippy preflight. Stage hashes
  and check executable startup plus Python compilation in a separate
  REANA workflow before launching all three cases concurrently. Each
  workflow requests 1 CPU and 4 GiB, with one thread per library. Record
  commands, workflow IDs and input, output and image hashes. Only archived
  outputs may be reduced locally. No new simulation outside REANA.

## Supplement registered before the launch control

The three fixed runs passed. Both kinetic runs retained credit but launched
zero events, as can happen with whole-cell kicks in this short interval.
Keep those observations fixed. Test positive debits with the same 4³ CLI
fixture, h, start, target, seed and two successive endpoints as dense,
no BH, kinetic fraction 0.25 and artificial loading 1e8. These choices
come from the existing forced-kick test in cosmic_stars.rs. That test
uses a different box. This supplemental workflow is solely an observer
stress control, never a physical loading choice. Keep the current
driver and solver. Add only a reader configuration for this checkpoint.

Require at least one event overall, positive spent energy and kicked mass.
Per output check cumulative wind credit = pending + spent, and
spent = kicked kg × credited J / (loading × cumulative expected kg).
Require the measured kicked mass to match the history in solar masses,
including across restart. Keep the same time, census, metals, concurrent
resource, provenance and mass checks and limits. Compare total gas +
retained stellar mass to initial gas before adding any event mass.
Report how much counting kicked mass again would bias the inventory.
No other evolution is registered here.
