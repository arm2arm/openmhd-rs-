# Which term exhausts the sheet timestep budget?

Registered 27 December 2026 UTC. This diagnostic replays only the
four [interrupted prefixes](../RESULTS.md). Retain the original
∆t = 1/256, physical model, pressure treatment, 128² grid and
[analytic seeds](../PROTOCOL.md). Use binary64. Each replay ends
at its **first rejected step**. There is no retry or continuation
to 6, 12 or 18. Do not select a replacement timestep in this study.

## Measurements

The unmagnetised sheet has side 8, unit depth, kinematic viscosity
ν = 0.001, thermal conductivity κ = 0.06 and shear S = 1.5 in units
with Ω = 1. The [example](../../../../crates/mhd-vector-pot/examples/sheet_onset/limits.rs)
traces the actual SSPRK evaluations. At stage times (t, t + Δt,
t + Δt/2), record the minimum and maximum trial densities, the
index of the first largest incident signal sum, its value divided
by cell volume, the global transport rate and the face conductance.
Stage 1 includes half-step cooling. A rejected trial is not a
sample of the next accepted state.

Let h = 1/16, r = frac(S t_stage), l and u be the density extrema.
A face contributes area times signal speed to each adjacent owner.
The maximum owner sum divided by h² is F. For this sliding square
lattice the two radial area-to-distance ratios sum to one. The
azimuthal ratio is 1 − r(1−r). Therefore

    C = 2κ [2 − r(1−r)]
    V = 4ν u / (l h²)
    T = (γ − 1) C / (l h²)
    D = V + T

Compare the registered conductance and diffusion rate to C and D
within 10⁻¹¹ times the larger of unity and the absolute reference.
Use each actual trial's density extrema. D is a global upper bound.
Its extrema need not be at the cell where F is largest. The combined
test uses Δt(F + D) ≤ 0.9. Require the measured side of the inequality
to be unambiguous by more than 10⁻¹³. This margin only decides whether
the independent replay can classify a sample. The production limit
is unchanged. Verify positive finite rates, physical density ranges,
all stage indices and times. Check ΔtD separately because a transport
rejection would occur before the face check.

Require the same initial conditions and compare all common records
through the azimuthal variance every 16 accepted steps to the pinned
original captures, within 10⁻¹¹ absolute or relative. The last two
power columns depend on a different diagnostic and are omitted. Use
[the original four failures](../failure.py) to fix the last attempts.

| γ | Added waves | First rejected step |
| --- | --- | ---: |
| 2 | lead | 1083 |
| 2 | phase | 1082 |
| 5/3 | lead | 1158 |
| 5/3 | phase | 1159 |

The original production error must recur. Compare the full native
checkpoint bytes around the rejected call inside the executable.
Preserve both digests. Any other failure, missing row, extra step,
state mutation or changed classification invalidates the diagnostic.
A successful diagnostic reproduces a **failed physical run**. It
provides no transport, turbulence or saturation verdict.

## Execution

First replay the earlier archive with `python3 -B ../failure.py` and
require identity to `../through-6.json`. Use a locked offline Linux
release build with LTO off and 16 codegen units. Require formatting
and strict Clippy. Run all tests in `shearing::contact_tests` and
`shearing::transport::tests` of the mhd-vector-pot library, all tests of the sheet-onset example, and
all methods of `Limits` in `test_limits.py` individually on REANA.
Use the exact test name with `--exact --nocapture` for Rust and
`python3 -B test_limits.py Limits.test_NAME -v` for Python. Stage
the latter with `limits.py` only. Require every control to pass
before releasing the four independent prefix replays together.

Use one CPU, one Rayon thread, one BLAS/OpenMP thread and 2 GiB
per workflow, with 1 GiB for Python. Stage the example as solver.

```sh
timeout 1800 ./solver limits g2 lead
timeout 1800 ./solver limits g2 phase
timeout 1800 ./solver limits g53 lead
timeout 1800 ./solver limits g53 phase
```

Record stdout, inputs, exit status, revision and hashes. Use
`python3 -B limits.py rows` in this directory to reproduce the
comparison. Preserve the observed ratios, including whether either
rate alone would have exceeded the combined cap.
