# Shock observers with the upstream damping interface

Merge `a41e5d6fca2ab3829f8b13f4fcfe5b0a42c00f6a` combines the observer
branch `b49640b38` with `82fb392c0` from #539. It keeps the upstream
stability watch, damping increments, face stresses, restart versions
and production defaults. The width-dependent collision helper now also
supplies the standard width-six shock to the upstream `shock(n, mode)`
tests. The heat test helpers keep the visibility required by the damping
tests. The stage and frozen observers are compiled only in tests.

## Short controls on the merged source

**Ten independent REANA controls passed.** At N = 96 the signed biases
in the inner 60% of the shocked gas at t = 0.6 were as follows. Each is
the error of a volume average relative to the exact downstream state.

| Variant | Density | Gas pressure | Bz |
|---|---:|---:|---:|
| [Force only](rows/heated.txt) | −2.88% | −4.73% | −1.83% |
| [Heat](rows/heated.txt) | −3.00% | −4.26% | −2.01% |
| [Damping with heat](rows/damped.txt) | −2.90% | −4.02% | −2.10% |

Heat and damping both pass the original 5% single-resolution checks.
Relative to heat alone, damping reduces the pressure bias magnitude by
0.24 percentage points and increases the field bias magnitude by 0.09.
One resolution cannot determine convergence.

The [heated sheet](rows/energy.txt) changed total gas plus deferred and
field energy by 2.44 × 10⁻¹⁵. In the [damped restart](rows/restart.txt)
the count of splits reached 189, with energy change 1.69 × 10⁻¹⁴.
After 566 mergers the change was 4.00 × 10⁻¹⁵. The resumed gas bytes
and field state matched the uninterrupted run. Both passive tracer
checkpoint pairs preserved gas and magnetic restart bytes on this build.
The observer, stationary curl and perpendicular jump checks passed.

In the 12³ [resting gas](rows/rest.txt) with magnetic-to-gas pressure
ratio 0.5, after 40 cell sound crossings the RMS speed in sound-speed
units was 0.0023 with damping and 0.1000 with heat alone. The field
error went from 0.1240 initially to 0.1420 and 0.2278, respectively.
The [stability watch](rows/watch.txt) also stopped the prescribed
unstable cases. The short unguarded shock and rest fixtures deliberately
isolate the force. The separate watch test re-enables its stop rule.

## Original measurements

All four reports describe runs **without the new damping**. The checks
below read the archived data and verify the corresponding executable,
command and output hashes. Rebuilding the merged revision cannot be
used to certify an old executable or its restart bytes. In particular,
forced and heated restarts can now include growth and damping flags.

| Archived study | Measured source | Receipts | Evidence retained |
|---|---|---:|---|
| [Convergence](../REPRODUCE.md) | `9cbae8879` | 18 | Six of 18 comparisons to rounded historical values still miss ±0.00005. |
| [Stages](../stages/REPRODUCE.md) | `1202c2bb6` | 15 | The 18 shared means agree exactly. |
| [Frozen](../frozen/REPRODUCE.md) | `35afeae3e`, then `c2fc201c9` | 26 | The first two sheet failures remain recorded. In the corrected set 136 moments agree within 5.56 × 10⁻¹⁶. |
| [Crossed curls](../split/REPRODUCE.md) | `69a55f9b5` | 11 | The 15,361 cell comparisons retain a maximum closure error below 4.45 × 10⁻¹⁶. |

The old archive check intentionally exits 1. The [offline replay](replay.py)
checks that exact verdict, prints its six discrepancies and independently
checks the other archives and the new receipts. It also reproduces all
twelve marked tables from [heat](../../HEAT.md), [the strong-field
study](../../SHOCK.md) and [damping](../../DAMPING.md) directly from
their upstream logs. It gives no convergence
verdict for [damping](../../DAMPING.md).

## Reproduction

From the repository root, `python3 -B benchmarks/galaxy/stellar-winds/magnetic/shock/integration/replay.py`
reads the 70 original and ten integration receipts. No new evolution runs.
Use the [original build recipe](../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at merge `a41e5d6fc` to compile the release tests with Rust 1.101.0 for
x86-64 Linux musl, LTO disabled and 16 codegen units. The measured
executable SHA-256 is `54cebe953f3b9ebc2ab0924af2a97ef3411ee1e4bcba2e0df30b4eb64233a9be`.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/integration
python3 -B "$d/cases.py" controls results/shock-solver results/merged-controls
```

With the measured binary this reproduces the 30 input files byte for
byte. Use the [registered resources and assertions](PROTOCOL.md) and
submit the ten prepared folders as separate concurrent REANA workflows
with fresh names and cache disabled. Workspace formatting, Clippy on
all targets and features, strict Clippy for galaxy-sim and release
test compilation passed. The full workspace test suite was not run.
