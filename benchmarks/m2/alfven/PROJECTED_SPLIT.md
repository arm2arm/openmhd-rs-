# Split-translation projected initial field

Register on 15 December 2026 UTC before measuring this profile.
The original B01 8³ trajectories begin with normalized field L1
0.6925674753606357. Their unchanged checkpoints remain the reference
for gauge, conservation and boost tests. Test one change to the
separately named opening state. Keep the resolved-limiters periodic
metric curl, linear upwind transport, ordinary screened induction
correction, prescribed site deformation and uniform translation.
Retain all gas integrals, including total energy. Use two screened
residual corrections to A toward the analytic magnetic cell averages
as in the [projected initializer](README.md#projected-magnetic-initialization).
Recover B from the discrete curl plus the harmonic field and reject
nonpositive states. No filter or post-step reset.

## Matched pilot

Use the original six W1 catalogue and frame combinations, first with
the original centroid potential and then the projected initial field.
Each native case has its own job, four threads, 16 GiB and a 20-minute
limit. Build with locked dependencies, Rust 1.85.1, the rounded unit
chart and portable wave arithmetic in both arms. Use the same binary,
8³ sites, T/128 cap, level 8 guarded clock, ideal gas γ = 5/3,
permeability one, binary64 and the periodic unit cube. Keep the
reference velocity, both k = (1, 2, 3) waves, pressure 0.1 and
perturbation amplitude 0.1. Use the rest frame and boosts (2, −1, 0.5)
and (10, 7, −3). Use distinct headers. This step profile must never
produce a continuation of an existing checkpoint.

Run the unit controls and locked build before the native cases.
Require unchanged gas, centroid offsets, site identities, volumes,
motion and analytic fields at time zero across arms. Require matching
first interval, clock and endpoint geometry. Recompute the analytic
cell-mean field of every regular opening cube independently, the
magnetic L1 from exported cell values at both times, gas and field
budgets and all three raw RMS divergence diagnostics. Keep the
original positivity, 1e−10 gas budget and 1e−9 normalized mean limits.
The original opening magnetic error must reproduce the archived
value to 2e−11. Require a smaller magnetic L1 in each matched
projected opening and after the first interval. Compare the boosted
fields to rest in each arm to 1e−8 of the wave amplitude. Record the
divergences and divergence changes separately. Do not select a new
default from this single time interval.

Stop before longer runs on any failure. A passing result is a short
initialization control. It cannot qualify C02 accuracy, full-period
wave propagation, general topology changes or a restart migration.
