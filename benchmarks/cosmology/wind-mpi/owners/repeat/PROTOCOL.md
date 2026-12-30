# Repeat the larger distributed wind case and change owners mid-run

30 December 2026 UTC, after the [single observations](../results.json).
These are additional controls. The original cases and limits stand.

Use exactly the original build `6d7d74ae` (executable SHA-256
`5c4bc3cc38617d678f2ba036a7d48cc4ba9968ad7eb796a8e762f8983f07868f`),
MPICH, settings, material and comparison rules of the
[parent protocol](../PROTOCOL.md). Use one independent REANA workflow
per job with 12 GiB, one worker per rank and 900 seconds. Submit the
four ready repeats and the first-step checkpoint job concurrently.
Submit the continuation only after verifying the checkpoint job.

1. Repeat the two 32³ direct jobs twice more each. Require byte-for-byte
   agreement within each layout for the restart, snapshots and every
   history except elapsed wall time. Compare all opening bins and
   message payloads at fixed rank count. Report all three observations
   including the original, using the median of each run's slowest rank
   in `source step` and `wind pairs`. Ranks can share nodes with other jobs.
   Do not assume a speedup or use times to decide correctness.
2. Run on four ranks to a = 0.0101, then on eight to a = 0.010101.
   Require all 32,768 initial stellar records, every history prefix
   and the first step's clock on restart. Compare all final materials,
   balances, birth, hole, wind and source histories with the original
   eight-rank uninterrupted job. Apply exactly the 10⁻¹¹ source
   tolerance from the original run. Check the four opening bins of
   the final interval and all kick counts. Preserve failures.
