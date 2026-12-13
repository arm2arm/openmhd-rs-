# Fixed 64³ gas and 64³ particle growth control

Registered 13 December 2026 UTC after the [spacing](SPACING.md) and
[softening](SOFTENING.md) reviews. Use the same REANA executable
`b6d8eb52f5` as the softening sweep. Keep every 32³ setting except
the joint sample count, which doubles along each axis for both species.

Use the [cold mode, units, EOS, boundary and diagnostics](README.md).
The unit cube has 262,144 fixed comoving gas sites and 262,144 moving
dark-matter particles. Use the compensated TSC 128³ mesh and a mutual
octree opened to individual pairs (θ = 0). Gravity is reciprocal.
No magnetic field. Run from a = 0.25 to 0.3125 with eight logarithmic
intervals at ε = 1/32 and 1/64. Also run 16 intervals at ε = 1/32.
One REANA workflow per case with eight cores, single-thread BLAS and
24 GiB. Keep the existing midpoint and final checkpoint digests, the
entire scalar history and failures. Allow 4,800 s per evolution.

Require the original finite-state, positivity, full clock, CFL,
component mass, impulse, momentum, potential, conservative face, kick
work and energy accounting checks. Both species must stay within 2%
of the unsmoothed two-fluid growth and 0.02 radians of the original
phase. Require less than 0.1% growth change on time refinement for
each component. Compare all three histories to their corresponding
32³ results and the cold continuum spline predictions. Report either
direction of change. Stop on failure. This does not qualify adaptive
geometry, multilevel gas clocks, shell crossing or matched nonlinear
cosmology.

## Capacity correction

The three original workflows stopped before producing a state.
The CLI allowed side 64 but the default geometry build capped product
grids at 32³. Preserve [those failures](../../../tests/reference/c2_coupled_box/b6d8eb52f5/scale64-rejected.json).
Rebuild the example at `a6582f0b58` with the existing opt-in capacity.

```sh
cargo build --locked --release -p cosmology --features large-geometry-budget --example coupled-box
```

The same feature is exposed on the separate MPI package. The default
limit stays unchanged. On the rebuilt serial example run the release
tests with the feature, then repeat all three corresponding 32³ cases.
Require identical scalar CSV, middle checkpoint and final checkpoint
SHA-256 hashes against the softening sweep, plus all original per-run
physical checks. Only then repeat the 64³ tests. Preserve the thresholds,
cost limits, clock settings and analysis. Record content hashes for the
separate code and campaign revisions.

## Release test correction

The first capacity build failed compiling the
new example test, also present in the first sheet build. It called a string method on a boxed error.
Source `7e65652123` converts the error to text. The release includes the
additional sheet option. Run the capacity checks on this corrected
source, with all three 32³ controls and the original physical gates.
