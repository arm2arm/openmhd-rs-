# Issue #104 original-endpoint clock refinement

The owner authorized this separate Newton experiment on 2026-12-11.
The [original Mixed smooth gate](FREEZE.md) retains its 3/8 result on
`9770fd00`. The [short-endpoint step-halving test](STEP_HALVING_FREEZE.md)
retains its 8/8 result. This registration changes the latter's endpoint to
`t = 1/8` for a new verdict, preserving its numerical selectors and
comparison limits.

## Fixture and clock

Run travelling-8-rigid first. Use the exact regular projected-initial
catalog from the original case with its mesh-rest calculation chart and
four Rayon workers. Set the initial local macro width to `H = 1/2048`.
Use `H`, `H/2` and `H/4` at levels 0, 1 and 2. At every level the owners
whose initial generator satisfies `x < 0.5` have a ceiling of half that
level's macro width. The other half use the full width. The synchronized
Heun reference uses `H/32 = 1/65536` and the same endpoint.

Use the issue #104 diagnostic source fixture
`e233971d215aa1c574a6bcee31d8cbbb6091c3b7` based on `9770fd00`.
Use the verified REANA Linux binary if compatible with Newton, with
SHA-256 `c39ac662015ba178c964da0d0a7cf9bd94617ba47d0e232fc1629a8f8f929ae6`.
If needed, compile the exact fixture on Newton with the pinned Rust
toolchain, locked dependencies and the default release feature set.
Use original `compare-local-steps-v1` selectors `0`, `1`, `2` and
`global`, with `MHD104_LOCAL_DENOM=2048` for the local variants,
`MHD104_GLOBAL_DENOM=65536` for the reference, and `MHD104_TRACE=1`
throughout. Set no other diagnostic controls. Keep the existing accepted
state CFL checks. One shared-memory task per job uses four reserved cores
and binds those cores to Rayon.

## Verdict and extension

The local runs must take exactly 256, 512 and 1,024 macro intervals with
four equispaced aligned midpoint and closing events per macro. Require
the exact two-bin populations `(N³/2, N³/2, 0, 0)` and the same fixed
half-box partition. Since the cell ceilings force the lower half into bin
1, the exact population excludes any extra physical-CFL reassignment.
Require all 8,192 synchronized Heun intervals on the prescribed grid.
Count all retries, including those before the first event. A retry or
off-grid event fails the separate clock check. Preserve all stage
positivity, conservation, projection, divergence and volume checks from
the existing short reducer. Require inter-bin face work.

Use the original persistent-ID, volume-weighted normalized L1 discrepancies
for density, pressure, velocity and magnetic vector. Each must be
`<= 0.005` at every level. The quarter magnetic discrepancy must be at
most the initial one, or both must be at most `1e-7`. Report the actual
accepted clocks, all three discrepancies and observed refinement ratios.

If and only if the travelling-8-rigid clock and all its frozen physical
checks pass, run the seven other original wave families, each with the
same four variants and criteria. Preserve each verdict separately from
the original cap ladder. Use no other mesh or resolution. A failed
control is retained and blocks the extension.
