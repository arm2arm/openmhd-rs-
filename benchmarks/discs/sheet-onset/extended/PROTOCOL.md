# Does nonaxisymmetric transport persist beyond Ωt = 6?

Registered 27 December 2026 UTC as a conditional M6a experiment.
The [cadence study](../cadence/RESULTS.md) must pass all 84 windows
before any extension. Preserve its four failures at the original rate,
the [sixteen earlier energy failures](../dyadic/RESULTS.md) and the
[original timestep failures](../RESULTS.md). No limits change.

## Matched trajectories

Keep the [six seeds and grid](../PROTOCOL.md), [face-trace sensor](../trace/PROTOCOL.md),
[clock and rollback rules](../dyadic/PROTOCOL.md) and [sampling study](../cadence/PROTOCOL.md).
Use the same sliding periodic sheet at 128², side 8, unit depth,
density one, Ω = 1, shear 1.5, G = 0.2 with zero softening, β = 20,
ν = 0.001 and thermal conductivity 0.06. Keep both γ = 2 and 5/3,
zero field and binary64 arithmetic. Use both starts 1/256 and 1/512.
Retain every halving. The two starts can coincide at later times and
cannot then establish independent time convergence.

Use one binary for the whole ladder. Rerun every trajectory from
the seed, first to 6, then to 12, finally to 18. At six require
the same physical history as the previous cadence run, including
all thermal and sampled observations, all trial limits and final
cells. Mask only build-specific executable and checkpoint digests
in the cross-build comparison. Verify every digest against its own
build and check native restart and rollback. For each longer run
require byte identity of the complete shorter history from the
column line through its last checkpoint, including every attempt,
cell, THERM and FINE line and the native checkpoint hashes. Only
the requested end in the header and the shorter completion marker
differ. Validate both captures including their native output hashes.

## Numerical and physical decisions

Keep every stage, sample, source, blend, energy, conservation and
direct Fourier reconstruction check. Record the initial state plus
one thermal row per accepted step, 64 full stress intervals per unit
and the 16-interval history. Reconstruct the analytic seed and
every six-unit boundary, including the complete lab-frame integrals.
For each successive unit, each disjoint six-unit segment, and every
prefix to a multiple of six, apply the [cadence criteria](../cadence/PROTOCOL.md#decision).
Require pressure discrepancy < 0.001 and absolute normalized energy
residual < 0.1 at both 32 and 64 intervals per unit. Require the same
pressure limit over all accepted steps. Keep the two 0.0005 pressure
and the 0.025 energy refinement bounds. Retain the 16-interval
results separately, including every failed window.

After all twelve trajectories at a given length pass the numerical
and archive checks, allow the next length. A process, archive or
numerical failure holds the entire next group. Retain partial
records. The [transport screen](../PROTOCOL.md#decision-and-execution)
is diagnostic at 12 and scored at 18. For each leading perturbation,
gas and starting step, in both [6,12] and [12,18] at each of the
two finer sampling rates, require all four conditions.

* The mean gravitational stress is positive.
* The mean Reynolds plus gravitational stress exceeds the mean
  viscous stress.
* That sum also exceeds the same sum in the matched radial control.
* The integrated azimuthal fraction of density variance exceeds 0.10
  and has a positive denominator.

Both windows and all peers are needed for a positive screen. This
covers 0.9 cooling times at most. Saturation requires longer independent
windows and separate storage, drift, resolution and width checks.

## Execution

Use one locked offline Linux release with LTO off and 16 codegen
units. Require formatting, strict Clippy and the unchanged sheet
library. Run every Rust sheet-onset example test and every Extended
method independently on REANA. Stage extended.py, test_extended.py,
cadence.py, compare.py, dyadic.py, onset.py, limits.py and check.py
together. After all controls pass submit ready peers concurrently,
one CPU and thread per case including BLAS, OpenMP and Rayon.
Use 1 GiB for Python and 2 GiB for Rust. Keep hashes, commands,
receipts and all failures. Use NAME in g2, g53, MODE in axis, lead,
phase, CAP in 256, 512 and END in 6, 12, 18.

```sh
./solver TEST --exact --nocapture
python3 -B test_extended.py Extended.test_NAME -v
timeout 5400 ./solver cadence NAME MODE CAP END
python3 -B extended.py rows --through END
```
