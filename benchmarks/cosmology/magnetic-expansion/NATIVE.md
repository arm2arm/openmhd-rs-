# Expansion on the fixed MHD mesh

Register these short source and continuation checks before execution.
The original [equations and open conventions](PROTOCOL.md) apply. The
purpose is to remove the clock and origin reset in the test split and
to check signed work, rollback and restart. Keep the earlier failed
[convergence measurement](RATES.md) and its limits. Do not extend
the time or resolution ladder on the strength of these tests.

## Source and restart

Use `PeriodicMhd3::expand_fixed_mhd(a,b)` at fixed geometry between
ideal-MHD steps. Update the harmonic and periodic fields, material
closure, step limit and conservation budget. Return signed work in
integrated E* units. An expansion does not advance drift time. The
caller owns the scale factor, the split phase and cumulative work.
No source is applied by default. This is an experimental independent
convention for γ = 5/3 with zero reference velocity, total energy
and stationary generators.

Run three independent controls in the mhd-vector-pot integration test
`fixed_expansion` at a = 1/4 and b = 9/16, using a periodic unit cube
of 4³ cubic cells. Use binary64, ρc = 1, P* = 1/8, q_y = 1/32 +
sin(2πx)/64, B*x = 1/4, A*z = 0.01 sin(2πx) and φ* = 0.002 cos(2πx).
Use the same curl, Riemann solver and correction as the strip.

* `rejects_incompatible_sources_atomically` requires unchanged state on
  invalid input, incompatible kinematics and failed closure.
* `nonuniform_field_scalar_and_work` compares each cell and the
  global signed work with an independent sum from Bc. Check inverse
  scaling, including the nonzero scalar. Require absolute errors below
  10⁻¹² and relative pressure error below 10⁻¹⁰.
* `native_restart_preserves_expansion` takes a drift step of 1/1024
  before the source and another after. Require identical native bytes
  on restoration and after continuation, preserved origin, epoch,
  time and gauge offset across the source, and energy residual below
  10⁻¹².

## External clock

If the three controls pass, run `native_homogeneous` and only on
success `native_alfven_8` in the cosmology integration test
`magnetic_expansion`. Retain every original single-case limit, EOS,
field, step size, box and reference for the 8 × 4 × 4 strip with
16 equal log(a) intervals. Keep both halves of each split on one
solver. At the end of interval eight store a and total work as two
little-endian binary64 values in the native metadata. Restore them
and the solver. Check byte identity on restoration and at every
subsequent boundary against the uninterrupted trajectory. Require
the same CFL ratios, solver time equal to accumulated drift time and
the original divergence and work checks. Record each continued
boundary's index, solver time, scale and work per volume.

Use the independent [wave reader](check.py) and compare with the
[previous reconstruction runs](followup). Require differences below
10⁻¹⁰ absolute for each reported budget, clock, CFL and divergence
sample and below 10⁻⁸ of the analytic RMS for each final waveform.
These are reproducibility checks at one resolution. The homogeneous
control also retains its 10⁻¹⁰ relative transverse-field limit.

Build both test targets from one revision in locked release mode
with LTO off and 16 codegen units after formatting and strict Clippy.
Run each named test as its own REANA workflow with one CPU and Rayon
thread, 2 GiB and single-threaded BLAS. Check executable digests.
Use `./solver NAME --exact --nocapture`, retain the logs as
`native/NAME.txt` and record their hashes and job identifiers.
Run `python3 -B native.py native` from this directory.

## First native comparison on 27 December 2026 UTC

All five [REANA jobs](native/provenance.json) completed successfully
on revision `c0fdf4e749`. The external waveform comparison **failed**.
The field differed from the reset trajectory by 1.60250 × 10⁻⁸ of
the analytic RMS, above 10⁻⁸. The velocity change was 6.37815 × 10⁻⁹.
The [replay](native.py) emits the [complete report](native/summary.json)
and exits 1. Both wave errors relative to the analytic solution stayed
below 0.00032. The largest change in the per-step diagnostic rows was
7.84 × 10⁻¹⁴. None of these other checks replaces the failed comparison.

Both native strips restarted at step 8 and exactly reproduced the next
eight checkpoints. The nonuniform source test preserved pressure to
2.23 × 10⁻¹⁶ relative and Bc to 1.12 × 10⁻¹⁶ absolute. Its inverse
returned the signed work to within 10⁻¹⁷ of zero. The short independent
restart budget closed to 1.39 × 10⁻¹⁶. The homogeneous strip retained
zero transverse field and zero on all three divergence diagnostics.
