# Coupling the #547 tables to the expanding source step

Freeze these limits before the integrated build. Use the existing
[table contract](../MODEL.md) and its measured restrictions. The six
controls below share a periodic 1 comoving Mpc/h box with 4³ gas cells
and 4³ dark particles. Start at a = 0.25, with h = 0.678, Ωₘ = 0.3,
gas fraction 0.16, zero peculiar velocity and thermal energy from
primordial H/He at 4.5 × 10⁷ K. Use γ = 5/3 and the existing shared
gravity clock. The two metal mass fractions 0.0025 and 0.015 start on
opposite sides of the box. In the unenriched control both are zero.

Use scale factors 0.25001 and 0.25002. The hot, optically thin C-12
continuum is the bounded zero-UV control. It excludes carbon lines,
bound carbon and shielding. The primordial table uses the same
axes with the singleton Z = 0. The active source consumes each cell's
opening Z. The passive control ignores Z in the rates while preserving
its tracer. No reference data depend on private radiation inputs.

After the Linux formatting, Clippy and test compilation preflight,
run each named `cosmic_cooling` test in its own concurrent REANA
workflow. Request one CPU for each serial case and three for each
local-peer case, at least 2 GiB per workflow, and one thread for Rayon,
the Rust test runner and each numerical library. No larger box follows
a failed prerequisite.

- `local_metal_fraction_drives_hot_energy` compares each thermal
  decrement with the backward-Euler endpoint rate computed from the
  source-free gas density, proper volume, local abundance and post-step
  thermal energy. Require ≤ 10⁻⁷ relative per cell and in the integrated
  cooling ledger, no stellar transfers, 32 cells in each half and a
  difference above 10⁻⁴ relative from zero abundance in every enriched
  cell on the high-Z side.
- `primordial_zero_uv_matches_direct` requires zero-UV passive tables
  to reproduce direct H/He on the same step to 10⁻³ relative in
  cumulative cooling and 10⁻⁷ in each final thermal energy. Check
  pristine and mixed gas and preserve the calibrated threshold.
- `failed_lookup_rolls_back_trial` restricts the allowed Z below the
  enriched cells but above the other half. Require rejection with
  unchanged checkpoint, forces, gas, dark matter, time and budget.
  A valid input must still advance after this rejection.
- `serial_restart_requires_original_table` rejects a changed unused
  redshift knot and direct cooling on restart. The correct history
  must reproduce checkpoint bytes before and after the next step.
  Also reject an incompatible UV/table pair at construction.
- `peers_require_identical_table_and_uv` requires unanimous refusal of
  a single dissenting peer's table or UV clock. Require untouched
  matter and no active source, followed by a successful matching setup.
- `divided_restart_requires_all_readers` writes with two local peers
  and reads with three. Require unanimous rejection of one altered
  history without changing the saved bytes. All matching readers must
  restore the same source budget and continue to the second endpoint.

These are coupling and integrity checks at fixed, low density. The local
peer harness exercises distributed code inside one process. Real MPI
execution, phase calibration and volume convergence require separate
evidence.
