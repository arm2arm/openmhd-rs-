# Integer bounds for Voronoi signs

15 December 2026 UTC. Performance experiment against
`1b0d2733ec5b81f881d4d03d7c879a5015585cd0`. The running B01 campaigns keep
their existing binary, geometry, checkpoint identities and clocks.

## Hypothesis and checks

Most half-space and projected hull comparisons are well separated.
Try to determine their signs with bounded integer arithmetic. Keep
the original dyadic evaluation for ambiguous results, equality,
large coefficients and unusual exponents. Retain the order and
logical budget of all predicates. Do not change the mesh, flux,
gauge, fitting stencil, root isolation or timestep policy.

1. Exercise both signs, exact contact, near cancellation, signed
   coordinates, shifts across limb boundaries, zero, extreme exponents
   and the dyadic resource limit. Compare every certificate with
   direct dyadic operations. Run the existing moving-mesh controls
   in release mode. Require workspace formatting, strict Clippy and
   the workspace tests.
2. Build the baseline and candidate from clean checkouts using
   Rust 1.85.1, the release profile and `rounded-unit-periodic-chart`.
   Use the registered periodic 8³ B01 catalogue with SHA-256
   `f31243c3888da60ca66d3b401da2bedde8a444bd6b4cab7d0c1cdf1068e4ffc3`.
   Keep the periodic unit cube, γ = 5/3, ideal MHD in code units,
   binary64, guide (1, 2, 3)/√14 and perturbation amplitude 0.1.
3. On REANA run standing and travelling waves at boost indices
   0 and 2, each in its own four-CPU workflow. Use four Rayon threads
   and one BLAS thread. The first paired step must return success
   and identical nonempty native output. Use four alternating pairs
   per case (AB, BA, AB, BA), timing the same command with files on
   the same worker. Preserve every status, duration, output size and
   SHA-256. Stop a case on any disagreement.

```sh
./m2c-alfven metric-event-split-resolved-limiters-step "$wave" catalog.txt 4 128 8 "$boost"
```

Record each ratio of median candidate to median baseline time and
their geometric mean. Treat these short trials as a screening
measurement. Only pursue a longer comparison if the geometric
mean is below one and the scientific output agrees. A later
window must compare the complete stage stream and decoded restart
with the registered build-identity rules. Do not mix the builds
in an ongoing trajectory. Keep failures and timings even if the
optimization is rejected. No physical gate changes with speed.

## Conditional late-window comparison

After the four step checks above pass with geometric mean below one,
test the same four configurations in window 44 on the pre-existing
[deforming trajectories](../../../tests/reference/m2c_oblique_wave/b01-gauge-w44-20261215/README.md).
Use a separate four-CPU workflow per configuration. Run the baseline
first at zero boost and the candidate first at boost 2. Compare one
full window per build on the same worker. Report the two times and
their ratio per case. These are paired observations, with no estimate
of variance within a window.

Reuse the [registered build-identity comparison](cleaning/PLAN.md)
on the sealed checkpoint at window 43 for each binary. Require the
complete native stage stream to agree with the archived stream under
the two-link comparison. Require the predictor digest to agree exactly
with the saved scalar replay. Independently compare every byte of the
endpoint outside the source and binary identities and the trailing
seal, including both length fields. Never use comparison bytes as
a restart. Stop each case at its first discrepancy.

```sh
python3 -B benchmarks/m2/alfven/integer_bounds.py \
    "$BASE" "$CANDIDATE" catalog.txt "$wave" "$boost" step.json
python3 -B benchmarks/m2/alfven/cleaning/integer_window.py \
    "$BASE" "$CANDIDATE" catalog.txt "$wave" "$boost" window.json
```

## Recorded results

[The paired comparison](../../../tests/reference/m2c_oblique_wave/b01-integer-bounds-20261215/README.md) includes all four W44 timings, the slower travelling frame, the earlier migration failures and a compact replay of the original checkpoint hashes.
