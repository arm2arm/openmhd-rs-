# Single-hole expanding-box controls

Registered 26 December 2026 before numerical execution. Test the opt-in
[cosmological K08 model](../../../docs/galaxy/COSMIC_BLACK_HOLE.md) in
isolation and on short steps with synthetic data. These tests do not qualify
a galaxy zoom, magnetic fields, a halo catalogue or multi-process runs.

Run every named test below separately on REANA with one CPU, one Rayon and
Rust test thread, and 4 GiB memory per workflow. Use Linux release binaries
from the same locked source snapshot, with LTO disabled. Run the 15 short
`cosmic` and `cosmic_stars` integration cases as regression controls.
Exclude the longer 32³ `zeldovich_wave_collapses` campaign.
Retain failures and record changes to any check before rerunning it.

## Source controls

The [unit tests](../../../crates/galaxy-sim/src/cosmic/stars/k08.rs) use a
uniform, periodic 4³ gas mesh, a = 0.1 and h = 0.678.

- `rates_and_feedback_match_both_physical_limits` compares the density, sound
  speed, both physical rates, actual growth and heat with their analytic
  values at 1 and 50 km/s. Check total mass, momentum, metals, cloud removal
  and gas plus hole energy including heat and mixing. A 30 km/s common boost
  must preserve accretion and lost energy. Relative tolerance 2 × 10⁻¹¹.
- `periodic_host_threshold_latches_without_backdating_heat` checks the gas
  kernel and stellar aperture across a periodic seam. Exclude an outside
  star, freeze at 1.19, latch at 1.2 and accrete only in the following
  interval even if the star has left. The frozen gas must be unchanged.
- `insufficient_gas_limits_all_transfers_and_delays_activation` requires a
  partial seed, a maximum half-cell debit, mass closure and heat proportional
  to the capped mass within 2 × 10⁻¹¹ relative.
- `eddington_growth_converges_at_first_order` restores the uniform bath
  after each update. For 8, 16 and 32 steps over 0.2 Eddington e-folds
  the relative error against exp(0.2) must be positive for the mass deficit
  and fall by factors in [1.9, 2.1).

## Coupled controls

The [integration tests](../../../crates/galaxy-sim/tests/cosmic_holes.rs)
use the driver's 4³ dense fixture and live TreePM gravity.

- `seed_is_gas_funded_then_drifting_and_frozen` compares the first endpoint
  with a matched source-only run. Require the exact seed epoch, catalogue
  position and stellar draws, mass, metals, momentum, scaled energy and
  binding accounting within 10⁻¹¹ relative, followed by collisionless drift
  at constant mass. Compare accelerations and energies exactly against an
  independently rebuilt gravity catalogue.
- `wind_and_active_hole_resume_with_identical_growth_and_forces` requires
  live stellar formation and wind credit, host activation at the prepared
  seed endpoint, positive accretion and feedback on two later steps with
  physical rate and heat within 10⁻¹¹ relative. Require identical forces and
  checkpoint bytes under replay before seeding, at activation and during
  growth.
- `invalid_selections_and_mismatched_restarts_are_rejected` checks setup,
  checksum, mode and parameter rejection, multi-process refusal and exact
  rollback on a failed stellar trial.
- `driver_reports_seed_and_resumes_only_in_the_selected_mode` checks CLI
  argument handling, mode isolation, preserved checkpoint bytes on errors,
  and finite, aligned history rows across restart.

## Additional controls, 26 December 2026

Added after the first eight checks and their 15 regressions passed, before
executing these two checks. All original criteria remain unchanged.

- `seed_chooses_deeper_neighbour_across_the_periodic_boundary` places two
  dark particles of unequal mass 0.1 comoving Mpc/h apart across the box
  boundary. Require the exact position of the lighter particle, which
  samples the deeper potential of its heavier neighbour, and the same
  gravity catalogue check as above.
- `late_time_step_respects_physical_eddington_clock` compares the active
  step limit at a = 0.8 with an independent Einstein–de Sitter time
  integral. Require a fractional Eddington growth in [0.048, 0.05],
  respect an earlier requested end and leave a frozen hole unrestricted.
