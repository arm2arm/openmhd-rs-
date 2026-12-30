# Recover the five native hydro runs

30 December 2026 UTC. The restored guard fixed the early rejection split,
but all five accelerated runs subsequently failed the frozen replay
comparison. The physical differences preceded any change in counters.
Keep them as separate failed replays, including all partial results from
the REANA interruption. No edits to a solver checkpoint or the criteria.

## Diagnosis

Compare the SHA-256 verified original 533b933fe Linux executable and the
[restored build](../PLAN.md) on the same REANA image, with the image math
library or only the original libm.so.6 in a private loader path. Record
the resolved hash using ldd. Use the existing driver to stop after one
accepted step (zero wall budget) and separately to reach the first row
at Ωt = 0.25. For each γ use Ωτ = 20 since cooling starts at 10.
Compare raw cell bytes and driver words separately from diagnostic sums
and executable fingerprints. The original source fixes the cleaning
guard unconditionally. A difference at the first step rules out late
cooling and the previously diagnosed guard split as its cause.

## Native restart test and release rule

Use the original executable and its original math library from the
reference installation. Check the SHA-256 of both. Each **original**
512² archive has an atomic periodic checkpoint earlier than its last
history row. Keep the unmodified table and checkpoint separately.
Use an exact prefix of that same history through the state time,
including the row at 134.5 for γ = 5/3 and Ωτ = 20. Require the full
file hash including the driver trailer, the internal seal and identifiers,
correct sheet parameters, plausible counters and guard state, and
byte-identical zero-step restore. No transfer from an accelerated run.

| γ | Ωτ | Checkpoint Ωt | Archived end | Rows to regenerate |
|---|---:|---:|---:|---:|
| 2 | 10 | 112.34060315015424 | 116.25 | 16 |
| 2 | 20 | 113.02160738154791 | 117 | 16 |
| 2 | 50 | 125.49758698334665 | 129.75 | 18 |
| 5/3 | 20 | 134.5 | 138.25 | 15 |
| 5/3 | 50 | 125.89252383313314 | 128.5 | 11 |

On REANA, verify all five restores before evolving. Replay through the
archived ends **without** giving the driver the later rows as inputs.
Require every regenerated non-wall field including the budget to match
exactly, valid states under the original limits and unchanged input
prefixes. Stop on failure. Only once all 76 independent rows pass and
the new native checkpoints pass zero-step preflight, release five
parallel simulations through Ωt = 600. Report the regenerated rows
separately from the inherited prefix. These are native continuations
of the original branch, not passes for the two accelerated attempts.

One independent workflow per case per stage with caching off. Submit
ready cases concurrently, requesting 16 CPUs and 16 GiB each with
16 Rayon threads and one thread for OpenMP and BLAS. Limit probes and
zero-step checks to 900 seconds, replay to 2 hours plus 900 seconds
grace, and subsequent segments to 20 hours plus 900 seconds grace.
Only resume a genuine native time stop with a verified same-binary
zero-step check. Keep the original limits, including 1e-10 on open
budgets, and retain all three 256² Q misses. This work concerns the
requested diagnostic hydrodynamic histories only.
