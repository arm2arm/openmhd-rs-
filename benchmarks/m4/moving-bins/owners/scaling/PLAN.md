# Two-node moving MHD scaling protocol

14 December 2026 UTC · [Issue 12](https://github.com/arm2arm/openmhd-rs-/issues/12) · [Window implementation](../geometry/opening/README.md)

Measure the same switching, two-bin travelling wave on nnewl2 in
binary64. Use the existing [periodic unit cube](../../METHOD.md),
unit magnetic permeability, ideal gas with γ = 5/3, prescribed motion,
no gravity and no change of incidence. Advance four synchronized windows
to 1/512 with a change of fast cells after two windows. Use the
`--window` driver with the Peano–Hilbert commit policy, 15% threshold
and zero migration penalty. Apply the same scientific checks to every
configuration. Keep the 3D geometry distribution milestone open.

## Matrix

Give each serial reference and each MPI layout its own Slurm job.
Use equal ranks on two nodes, one bound CPU per worker, one Rayon team
per rank and single-threaded external libraries. Verify Slurm CPU
allocations and thread bindings. Record source and binary digests,
CPU model, compiler and MPI versions. Record any invalid run separately.
Build and test first. Require a serial reference for the corresponding
resolution before timing MPI. Run three consecutive trials per layout
and report the median and range, including slower results.

* Strong scaling at 16³ uses two ranks with 1, 2, 4, 8 and 16 workers
  each. Also compare 4 × 4, 8 × 2 and 16 × 1 at 16 total cores, and
  4 × 8 at 32 cores.
* Weak scaling at 256 cells/core compares 8³ on 2 × 1 with 16³ on
  16 × 1. At 128 cells/core compare 8³ on 2 × 2 with 16³ on 2 × 16,
  and 8³ on 4 × 1 with 16³ on 4 × 8. Report which dimension changes.

## Measurements and rejection rules

Use the slowest rank's summed advance as the principal time. Include
launch, output and independent diagnostics in a separate wall time.
Measure geometry, reconstruction through shared flux scatter, cell
induction and correction, instrumented MPI exchanges within advance,
checkpoint preparation, final file write and diagnostic costs per rank.
Communication overlaps the phase totals. Keep the full set of times
and received bytes. Report peak rank memory and owner decisions.

Require positive density and pressure, zero rejected trials, geometric
conservation error ≤ 1e-12, maximum absolute budget component ≤ 1e-10
and projection residual ≤ 1e-9. Check each rank against all 16 serial
tick records, including the checkpoint digest. Compare the final native
file byte for byte. At all four synchronized states compare the full
ordered independent divergence arrays by digest, along with maxima,
RMS and volume integrals. Use a linear least-squares field gradient
trace, finite-volume arithmetic face mean and finite-volume limited
linear face reconstruction. Fail on any nonfinite value, missing record
or mismatch. These are equality checks against the serial solution.
There is no new tolerance on the physical divergence. No rejected
layout may contribute to a speedup or efficiency curve.
