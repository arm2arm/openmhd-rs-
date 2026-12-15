# Integer bounds on 3D clipping predicates

15 December 2026 UTC. [Registered protocol](../../../benchmarks/m2/alfven/INTEGER_BOUNDS.md).
Compare `313704144556e3a55f8068c5b3e630fa7da1906f` with
`1b0d2733ec5b81f881d4d03d7c879a5015585cd0` using Rust 1.85.1,
release mode and the rounded unit chart. This experiment used
separate binaries and copies of the original W43 states. The live
B01 solver, reference tolerances and original checkpoints were unchanged.

## Measurements

| Case | REANA single-step ratio | Native baseline (s) | Native candidate (s) | W44 ratio |
| --- | ---: | ---: | ---: | ---: |
| Standing, boost 0 | 0.8760 | 445.294 | 379.010 | 0.8511 |
| Standing, boost 2 | 0.9049 | 481.830 | 415.895 | 0.8632 |
| Travelling, boost 0 | 0.8465 | 609.128 | 423.580 | 0.6954 |
| Travelling, boost 2 | 0.9120 | 485.323 | 540.203 | 1.1131 |
| Geometric mean | 0.8845 | | | 0.8684 |

Ratios divide candidate wall time by baseline wall time. The 32
[short steps](steps.json) agreed byte for byte within each frame.
All eight [native W44 runs](windows.json) matched the original
accepted stream and the independent predictor digest. For each
of the 1,028 registered intervals per build, the four cases together
therefore reproduce the archived trajectories. Both ends of each
replay were checked independently outside the recorded build identities
and their dependent seals.

Native jobs 3427 and 3428 built and tested the candidate and baseline.
Jobs 3429–3432 checked the sealed inputs, then 3443–3446 ran four
pairs with four CPUs and 8 GiB each. Each window has one observation
per binary, on a shared cluster with other jobs. The high-boost
travelling case was 11.3% slower. An aggregate 13.2% reduction in
these observations provides no guarantee for that frame, the
full period or a different resolution.

## Cross-runtime failures

All four initial W44 attempts on REANA stopped before evolution with
a derived-state mismatch at migration. Both orders were represented.
The reader correctly refused the restart. The two REANA executables
could not run on the older native runtime. Native rebuilds and the
original observer accepted all four states on the source cluster.

On the standing unboosted input the very same native binaries also
failed migration on REANA with one and four Rayon threads. A separate
one-step comparison used the identical baseline executable, catalogue
and command on both systems. The native glibc version was 2.34 and
the REANA version was 2.35. Initial states, endpoint geometry, gas
and magnetic field words agreed. The maximum endpoint differences
were 1.085 × 10⁻¹⁹ in the vector potential and 6.205 × 10⁻²⁵ in
the cleaning scalar. Some face exchanges and stage residuals differed.
This identifies a runtime reproducibility issue. The underlying
operation remains to be isolated. Do not mix runtime families in
a signed trajectory or relax the restart check.

[Failures, one-step differences and workspace commands](verification.json).
REANA formatting and strict Clippy passed, with 958 workspace tests
passed, zero failed, and ten release cases [passed separately](../../m2_prescribed_motion/release-31370414/verification.json).
The four candidate geometry tests increased the release count
from 128 to 132 on both systems.

Recheck the timing reductions, build identities, independently
reconstructed state hashes and original W44 predictor links from the
repository root with Python 3.10+.

```sh
python3 -B benchmarks/m2/alfven/cleaning/verify_integer_bounds.py
```

The compact evidence permits checking linkage and arithmetic.
Regenerating the raw streams requires rerunning the registered commands.
