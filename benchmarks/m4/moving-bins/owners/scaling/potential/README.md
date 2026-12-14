# Moving MHD potential and gauge exchange

[Protocol and reproduction](PLAN.md) · [Raw two-node results](../../../../../../tests/reference/m3_potential_halo/68c99279c2/slurm.json.gz) ·
[Two-node summary](../../../../../../tests/reference/m3_potential_halo/68c99279c2/slurm-summary.json) · [MPICH measurements](../../../../../../tests/reference/m3_potential_halo/68c99279c2/summary.json) ·
[Release and workspace checks](../../../../../../tests/reference/m3_potential_halo/68c99279c2/builds.json)

The optional `--potential` path restricts predicted vector potential and
cleaning scalar values at intermediate ticks. It uses the gas shadow
subscribers, the donor cells and their limiter and curl stencils.
The earlier `--linear` comparison gathers all four values on every
rank. The Peano–Hilbert cuts, field operators and accepted checkpoints
are unchanged. Both paths still replicate geometry, synchronized
operators and rollback parents.

## Two-node results

**Keep the subscribed path optional.** With 16 ranks the largest
field cache fell by 31.0%, from 4,096 to 2,826 rows. Total received
bytes fell by 0.14%. None of the four layouts improved median advance
time. Eight ranks with two workers each were fastest in both modes.
These are single allocations with other simulations on disjoint
cores. They do not establish a general optimum.

The 16³ rows use three pairs of 16-tick runs per allocation, alternating
which mode starts first. Seconds are medians of the slowest rank's
accumulated advance, with the observed range in parentheses. Peak rows
count locally stored predictions out of 4,096. Traffic is the change
in aggregate received bytes over the entire run, including output.

| MPI ranks × workers | Shared fields (s) | Subscribed fields (s) | Peak rows | Change in received bytes |
| --- | ---: | ---: | ---: | ---: |
| 2 × 8 | 17.96 (17.69–18.58) | 18.58 (18.34–18.62) | 4,096 | +721,224 |
| 4 × 4 | 19.87 (19.81–20.16) | 19.92 (19.74–20.48) | 3,856 | +1,114,704 |
| 8 × 2 | 17.41 (17.41–17.42) | 17.60 (17.55–17.61) | 3,378 | -133,344 |
| 16 × 1 | 24.77 (24.48–24.93) | 24.85 (24.32–25.54) | 2,826 | -6,011,712 |

The 8³ wave on four ranks of two workers took 2.58 s and 2.59 s
respectively. Both required all 512 rows on at least one rank. On
the irregular Lloyd mesh, both modes needed all 64 rows and took 33.51 s and 33.62 s. The 2 → 4 rank restart
reproduced the serial trajectory through the remaining 14 ticks.
All four samples of independent divergence on each wave matched the
serial arrays by digest. The two fault controls verified collective
rejection and retry with direct delivery and node relays.

Each subscribed row carries a global ordinal and dyadic tick with
its four values. An exchange that retains more than two thirds of
the remote rows can therefore cost more bytes than sending the four
values alone. The total also includes packet headers and the other
communications in the step. The peak row count is a count of field
samples. It omits indexing tables, temporary buffers and the rest of
the process's memory.

## Independent MPICH comparison

The eleven [REANA cases](../../../../../../tests/reference/m3_potential_halo/68c99279c2/receipts.json.gz) used Rust 1.85.1
and MPICH 4.3.2. Both 8³ and 16³ waves agreed with their own serial
control at every tick and every synchronized divergence check. The
64-cell irregular control and the restart also matched. Direct byte
comparisons used the returned native files. The archive retains
their per-tick digests, diagnostics and driver hashes.

In the 16³ wave on eight ranks, the maximum predicted field count
fell from 4,096 to 3,378. Aggregate received bytes fell by 133,344
out of 3,206,184,444. The two runs took 8.08 and 26.83 seconds of
advance on separate allocations. These single measurements do not
establish a performance benefit. The 8³ and 64-cell controls each
needed all rows on at least one rank.

The workspace passed formatting, Clippy and 948 tests with ten
release-scale geometry controls ignored. The test profile used
optimization level one with overflow checks and debug assertions.
Another workflow passed 188 release library tests. The MPI package
passed formatting, Clippy and 27 release tests. The suites overlap.

## Provenance and replay

The solver is `68c99279c2eea5dc38b988904be72df2f4f527ff`.
Slurm build 2707 used Rust 1.97.1 and Open MPI 5.0.10. Jobs
2732–2744 ran the controls and comparisons. Job 2745 reread all 33 native files, checked
placement and the paired traces, and passed six archive tests.

The first small comparison, job 2712, stopped after its baseline
because the log reader counted other halo stages as potential traffic.
Job 2711 completed the original serial Lloyd control. Three unstarted
dependents were retired, and the 16³ dependents did not run. The
revised reader selects the exact stage and still rejects duplicates.
Job 2731 passed nine archive checks, including the two new controls,
and reproduced the earlier MPICH summary byte for byte. The complete
two-node comparison then used a fresh directory, the same binaries
and unchanged physical limits.

From this directory, run `python3 -B test_potential.py -v` and
`python3 -B test_slurm.py -v` to check the published traces.
To reread all original two-node native files, run
`python3 -B review_slurm.py RUN_DIRECTORY` in a fresh output directory.
Use the same release binary for serial and parallel comparisons
within each runtime.
