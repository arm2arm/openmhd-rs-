# Extend the projected impulse diagnostic to 32³

28 December 2026 UTC, registered after seeing the 8³ and 16³
32-step results and before any 32³ run. The [first protocol](PROTOCOL.md)
tests the multiplier on two grids. The 16³ magnetic peak exceeded
3.3 times the box mean but the sum of absolute gravitational impulse
corrections was about 12% of the original impulse norm. Does grid
doubling reduce that distortion, and what happens to the core?

## Fixed comparison

Keep the same density quadrature, rotation, gas pressure, ideal gas
EOS, units, softening, endpoints, fixed geometry, two spin directions
and both field choices. Compare **32 steps** at all three resolutions
through t = 1/8. All pressure, energy, entropy, direct-force, impulse,
symmetry, field and budget limits in the first protocol still apply.
The coarser clock comparison remains separate. Report the starting,
maximum and final peak-to-mean density, core mass, signed specific spin,
magnetic energy, gross polar mass loss, divergence and D, including
cases below 3.3. No sign of the spin or of its convergence is required.

The new resolution has no archived kinetic partner. Check the starting
integrals and pressure directly at 10⁻¹⁴ and require the material hashes
to match between the guide and zero field for each spin. Compare D to
the unmodified impulses **on these same states**. Do not extrapolate a
32³ unmodified trajectory. Verify all 536,854,528 unordered pairs per
force, both complete direct endpoint sums and the intermediate probes.

Use 32 deterministic summation lanes on the new grid and eight Rayon
threads. The smaller grids retain their original summation order.
Build with the large geometry budget, offline locked release, LTO
off and 16 codegen units. Require formatting, strict example Clippy,
the gas driver controls including a lane comparison, the existing
reader controls and both earlier clock comparisons. Run all four
ready histories concurrently, one REANA workflow each with eight
CPUs and 16 GiB. Keep BLAS, OpenMP and Rust tests single threaded.
Use one CPU and 2 GiB per Rust control. Allow 3,600 seconds each for
the native solver and the independent reader. Keep all streams on
REANA and retain the receipts and reduced outputs.

The comparison extends the resolution range of one source test.
It cannot establish convergence to an independently validated cloud,
resolve the paper's input inconsistencies, or show escape through
a periodic boundary. Keep the multiplier experimental.

## Clock correction before the second submission

At 15:27 UTC the [four 32³ attempts](fine-cfl.json) rejected the
first step. The solver's old-stage CFL bound was smaller than 1/256.
Zero steps were accepted. Preserve all four failures. Use the same
verified executable and the same controls with **64 steps of 1/512**
through t = 1/8, pairing them with the already measured 8³ and 16³
64-step results. This replaces the failed 32-step comparison for the
new grid only. Retain all other parameters, diagnostics, timeouts,
resources and limits. Do not retry with a relaxed CFL criterion.
