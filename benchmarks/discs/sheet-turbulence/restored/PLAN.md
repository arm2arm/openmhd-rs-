# Five restored hydro histories

30 December 2026 UTC, before resubmission. Use the same solver as the
unconditional controls in 27de8df2c, the 1705bdaec fast kernel with only
the original diffusive cleaning timestep limit restored. Keep that
restriction even in field-free gas. The seeded prefixes confirmed the
original counters through 8.25 and 8.5. Use the immutable x86_64 Linux
release binary with SHA-256
`9c4b3557854ab098dce2739bd3a9dbb3b8ed05b0f1f97ae308402f7399218eba`.
The original probe is included as the decision example. On REANA it
accepted dt = 1/16 and rejected dt = 1/8 for zero scalar, and rejected
1/8 for nonzero scalar, without mutating the rejected state
(dct29r1-gr1utest-unconditional.1).

Repeat the five seed 1 gas runs from zero on 512² through Ωt = 600.

| γ | Ωτ | Original history ends |
|---|---|---|
| 2 | 10, 20, 50 | 116.25, 117, 129.75 |
| 5/3 | 20, 50 | 138.25, 128.5 |

The comparison uses 533b933fe histories and the registered criteria
of 52e2d1600 in benchmarks/discs/sheet-turbulence/PROTOCOL.md.
Compare every available original row. Require exact clocks and integer
counters. Disclose all differences in the other common physical columns,
separating the last printed digit of block totals, the roundoff of the
open budget and wall time. Keep all histories separate. Report the
original 256² Q failure and the five failed conditional replays.
These reruns answer the owner's reproducibility question. No magnetic
escalation, changes to thresholds or milestone acceptance.

One REANA preflight per γ through 0.25 at Ωτ = 20 since cooling starts
at 10. Require fresh histories through that row, finite positive gas,
zero magnetic diagnostics, matching 533b933fe clocks and matching
physical values to the verified restored prefixes except wall time.
Check the native seals, counters and trailer. Require both before
launching all five independent REANA workflows concurrently. Each gets
16 CPUs and 16 GiB, with up to 16 Rayon threads (previous effective
affinity was 16), no MPI and one thread for OpenMP and BLAS.
Preflight timeout 900 s. Each production job gets 20 hours of solver
time, then 900 s grace. Retain the quarter-unit rows, 25-unit maps
and checkpoint at a native stop. Resume only a validated checkpoint of
that same case and executable, preserving all prior bytes and driver
words with a zero-step preflight. Never reuse diagnostic or conditional
checkpoints. Validate against the stored history and SHA-256 including
the driver words outside the native seal. Keep all partial results.
