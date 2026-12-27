# Inclined tube over one period at N = 16

Registered 27 December 2026 UTC, after the [short control](RESULTS.md)
and before the first full period. The independent prerequisites for the
fixed and rigid grids are the six [Drift recovery checks](../../../tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json)
and all three short-window trajectories, including the seed and boost
checks. Retain the C03 failures in other profiles. The initial magnetic
energy deficit of 15.05% is part of the evidence. No change to initial
projection, step, EOS or motion is allowed.

Use the same [physical and numerical conventions](PROTOCOL.md), cases,
contracts and limits. In particular retain all predictor and corrector
tests, volume, budget, mean field, seed, translation and boost checks.
Extend the same N = 16 calculation to t = 1 with 1,024 equal steps.
Inspect every stage and retain complete cell data every 64 steps
including 0 and 1,024, for 17 frames. The first nonzero sample is
the previous control endpoint. At the final epoch the fluid on the
fixed and boosted charts has moved 16, 16 and 32 cell widths relative
to the generators. Hence the translated reference curl at each owner
is the initial curl at the same owner for all three cases. Compare
fixed to joint boost at this endpoint after undoing the boost in the
conserved integrals. Require the same scaled field difference ≤ 10⁻³.
Keep energy ratio, axial leakage, divergence and the error against
cyclic translation as measurements. The published plot supplies no
machine-readable values here. No paper agreement or order of accuracy
can be inferred from this one resolution.

## Execution

Follow the locked Linux build and REANA resource settings in
[the original protocol](PROTOCOL.md#execution). Run both exact Rust
tests and all six Python methods independently. Require a successful
replay of the archived short measurements with the updated reader.
Repeat the seed on the new binary and require the same raw stream as
the original seed. After those controls pass, submit one independent
REANA workflow for each of the following three commands, concurrently.
Use four CPU threads, 8 GiB and single-threaded BLAS and OpenMP per
case. Preserve binary and stream digests, timings and failures.

```sh
"$DRIVER" fixed 4 --crossing > fixed.txt
"$DRIVER" comoving 4 --crossing > comoving.txt
"$DRIVER" boost 4 --crossing > boost.txt
```

With the four saved streams in the working directory, reduce them with
`python3 -B check.py --crossing seed.txt fixed.txt comoving.txt boost.txt`.
For a byte-for-byte replay of the archived `crossing/summary.json`, use
the [compressed inputs](RESULTS.md#one-full-crossing) instead. The
report hashes the supplied files including any compression headers.

The Python command is a separate single-threaded reduction on saved
streams. It accepts gzip input. Stop on any failed prerequisite. No
larger grid, jitter, topology change or subsequent period is part of
this comparison.
