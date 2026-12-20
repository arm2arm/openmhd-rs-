# Engineering progress for M2–M5

[Roadmap](../../ROADMAP.md) · [Baseline and limitations](../VALIDATION_LATENCY.md) · [Workflow times](reviews.csv) · [Verified changes](outcomes.csv)

The owner adopted the engineering goal on 20 December 2026. Preserve
the original acceptance tests and aim to verify two to three times as
many distinct solver improvements per week. Keep M0 and M1 under
regression tests. Prioritize M2 moving magnetic fields and M3 distributed
state in parallel. Advance independent M4 gravity work and collect M5
evidence throughout.

## Measurement

Start the first seven-day interval at 18:23:37 UTC on 20 December 2026.
Use the merge time to assign work to one interval. The opening interval
is partial. Include every merged PR from this development cohort and
exclude drafts and open reviews. Use the same timestamp boundaries
as the original 60 PRs. Take elapsed minutes from opening to merge, from
the first creation to the last update of successful final-head pull
request workflows, and from that final update to merge. Count
overlapping workflows once and exclude additional push builds.

The medians targeted are 30, 15 and 10 minutes respectively. Compare
against both the published baseline and its earlier subset. The large
batch of #290–309 had unusually long waits for integration. A change in
batching can reduce those waits even when CI speed stays the same.

For each integrated solver improvement record one capability, a
specific scope and independently checked evidence. Count one coupled
change once, even if it includes multiple PRs, resolutions, ranks or
negative controls. Record diagnostics, unsuccessful experiments and CI
tuning separately. Count a closed roadmap criterion separately only
after its registered evidence passes. An empty historical count is
unknown. Do not infer validated throughput from merges or elapsed time.

When a reproducible failure starts the work, use its first preserved
timestamp and the first independent passing verification of the same
case. The reporting clock includes failed trials and infrastructure
waits. Omit a time when either timestamp cannot be established.

For repeated status checks, identify the same job, workflow or PR
head queried again without new output, state, intervention or
dependent action. Exclude first observations, failure investigation,
explicit waits and mandatory final checks. Compare repeats per 100
tracked runs with a baseline coded by that same rule. The older
4,179 status-pattern matches among 36,820 calls include useful
observations and cannot establish the 80% reduction target.

## First measurement

The first sample ends at the merge of #328 at 19:34:34 UTC. Times
are medians in minutes. The right columns count distinct verified
solver capabilities and newly closed roadmap criteria.

| UTC sample | Merged | Open to merge | Final CI | After CI | Solver | Criteria |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16–20 Dec, #251–310 | 60 | 63.6 | 25.7 | 31.7 | — | — |
| Earlier subset, #251–289 | 39 | 29.3 | 24.9 | 1.8 | — | — |
| 20 Dec, #322–328 | 7 | 27.2 | 25.3 | 1.9 | 3 | 0 |

Shorter integration waits explain much of the difference from the
full baseline. Final CI still exceeds 15 minutes. This first sample
spans 71 minutes and includes work begun before adoption. It cannot
establish a weekly speedup or a change in polling behaviour.

The [slab solve](../../../benchmarks/cosmology/treepm/SLABS.md),
[bounded checkpoint exchange](../../../benchmarks/m3/flux-witness/README.md)
and [held gravity forces](../../../benchmarks/m4/adaptation/force_reference/HELD_SLABS.md)
each passed a scoped numerical comparison. The wave replay, divergence
analysis, compiler settings and experimental Cartesian curl add evidence
without adding to that count. No paired failure and verification times
were available in this sample.

## Reproduction

Run from the repository root with an exclusive UTC cutoff.

```sh
python3 -B docs/paper/test_engineering.py -v
python3 -B docs/paper/engineering.py --until 2026-12-20T19:34:35Z
```
