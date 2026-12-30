# Does the Local treatment transfer to N = 32?

Register one prediction for [#9](https://github.com/arm2arm/openmhd-rs-/issues/9)
on 30 December 2026 UTC at `94d1484e5`. Local reduced both
discrepancies from the Figure 15 estimates at [N = 16](../README.md)
and had greater translation error than Drift. Repeat it once on
32 × 32 × 64 cells through t = 1/16. The three earlier paired
N = 32 jobs took 1113–1136 seconds each. Allow 3600 seconds for
this short diagnostic, including the independent Fourier check.
No new long runs or production changes.

Use the [N = 16 protocol](../PROTOCOL.md) unchanged apart from
grid size, 128 fixed steps of 1/2048, the Local case only and
16 GiB at four CPUs and Rayon threads. Keep the 14 samples,
threshold and two-pass solve fixed. The new trajectory advances
its own potential, scalar and field with the paired Drift gas
history. Retain all pressure, positivity, conservation, divergence,
exchange, geometry, translation, solver and frozen-target checks.
Use the same relative spectral cutoff and tolerances.

Require exact Drift hashes and measured frames against the
[existing N = 32 controls](../../magnetic-traces/short-32.json)
and the [prior Drift record](../../weights/report.json). Compare
Local with both Drift and Jump, keeping earlier failures visible.
Report the absolute gaps to both printed estimates, stroke
membership, and whether both gaps shrink relative to each control
separately. Report translation ratios against both controls and
the signs and sizes of the changes in normalized translation
error. Report all three RMS divergence operators and the signed
energy and axial budgets using the same denominators as N = 16.
Verify both frozen solves and closure for each observable. Compare
the ordering at N = 16 and N = 32. Two early points do not establish
a convergence rate or validate general transport.

On REANA, repeat the seven [Rust controls](../runs.json) concurrently
on the new test executable before launching the paired trajectory.
Run the reader controls and comparison on REANA, one CPU and 3 GiB
per control or reduction. Submit independent ready cases concurrently.
Use one harness thread and one thread per ancillary library.
Preserve any failures. No changes to defaults or acceptance limits.
