# Moving Voronoi support checks with a tighter search

17 December 2026 UTC · [Plan and bound](PLAN.md) · [Evidence](../../../tests/reference/m3_swept_cover/f01c45d557/) · [M3](../../../docs/M3_PARALLEL_RESULTS.md)

Across three 8³ reopenings the tighter search reduced candidate visits from 158,382 to 52,860. Median proof time fell 52.9% at four ranks and 44.2% at eight ranks on REANA. All six resumed trajectories matched the serial native
checkpoint and its registered physical diagnostics at every tick.

## What the proof examines

For each cell, the [periodic motion index](../../../crates/moving-mesh/src/three_d/oracle/indexed/motion.rs)
looks up bins around its initial generator. The broad mode retains
any site that could be close under an upper bound on the squared
distance. With `--tight-path`, a second comparison uses the exact
swept distance from the same cover and velocity bounds. This can
remove distant generators before constructing their kinetic planes.
It does not change the bin search, the image budget, or the test
for a changing vertex support. Equality counts as a possible contact.
The other images of a site remain eligible after one image fails
the distance check.

The [MPI opening](../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/opening.rs)
keeps the existing Peano–Hilbert assignment and earliest-event order.
The generation digest binds the chosen proof mode. Counts include
the owner. Every real generator is counted at most once per owner
and opening, even if several of its images pass. The local counters
are summed after the run. The rank summaries used in the solver
keep their existing sizes.

## Counts during the 14 resumed ticks

Each run reopened at absolute ticks 5, 9 and 13. Times below come
from individual REANA workflows. The proof time is the maximum over
ranks of the sum of the per-tick path timers. It is included in
the advance time. Arrows run from broad to tight. The independent
checks also cover the two-rank prefix, including its initial opening.

<!-- replay: python3 verify_cover.py -->

| Cells | MPI × workers | Proofs | Broad sites | Tight sites | Reduction | Proof (s) | Advance (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 4 × 2 | 192 | 11,988 | 6,234 | 48.0% | 1.329 → 0.726 | 2.498 → 2.001 |
| 8³ | 4 × 2 | 1,536 | 158,382 | 52,860 | 66.6% | 17.318 → 10.572 | 25.582 → 31.916 |
| 8³ | 8 × 1 | 1,536 | 158,382 | 52,860 | 66.6% | 19.123 → 5.462 | 31.719 → 13.071 |

## Back-to-back timings at 8³

The [same pair driver](../owner-slopes/pair.py) ran both modes in
one allocation. The initial mode was reversed on pairs 2 and 3.
Each member used the same reader and executable. Each layout had
eight CPU slots, 8 GiB and four independent allocations. Percentages
use the broad time as the denominator. The last table compares
median proof times.

| MPI × threads | First mode | Broad (s) | Tight (s) | Tight time change |
| --- | --- | ---: | ---: | ---: |
| 4 × 2 | broad | 66.547 | 53.315 | -19.9% |
| 4 × 2 | tight | 47.571 | 59.141 | +24.3% |
| 4 × 2 | tight | 110.929 | 80.704 | -27.2% |
| 4 × 2 | broad | 68.477 | 41.056 | -40.0% |
| 4 × 2 | median | 67.512 | 56.228 | -16.7% |
| 8 × 1 | broad | 69.387 | 38.770 | -44.1% |
| 8 × 1 | tight | 70.871 | 195.630 | +176.0% |
| 8 × 1 | tight | 43.174 | 181.005 | +319.2% |
| 8 × 1 | broad | 188.210 | 79.882 | -57.6% |
| 8 × 1 | median | 70.129 | 130.444 | +86.0% |

| MPI × workers | Broad proof (s) | Tight proof (s) | Change |
| --- | ---: | ---: | ---: |
| 4 × 2 | 33.093 | 15.593 | -52.9% |
| 8 × 1 | 32.431 | 18.083 | -44.2% |

Median advance time fell 16.7% at four ranks and rose 86.0% at eight. On eight ranks the second run won every pair regardless of mode. The measurements do not establish an overall speedup. This change leaves the input catalogue, generator velocities,
accepted mesh and static parent replicated. The per-owner test still
needs the full spatial index. Common-clock and inter-node qualification
remain open.

## Reproduce the checks

Solver `f01c45d557db11c39c3a166859cabc05b67c3e47` ran under MPICH 4.3.2 on REANA.
Use the [previous 8³ commands](../owner-slopes/README.md)
with `--owner-slopes` on both continuations. Add `--tight-path`
immediately after it for the prefix and the tight continuation only.
The [runner](case.py) records the exact argument order. The previous
search is the default.

The archive contains both serial files, two pending prefixes, six
continuations and the four-rank rollback receipts. The latter repeat
the existing owner-slope fault checks. The moving-mesh unit tests
independently probe exact boundary ties and adjacent dyadics, periodic
images, collisions and a wrapping trajectory. The opening unit test
checks the first failing cell and insufficient budget against serial.
The replay also compares the serial and prefix files against the
[previous build](../owner-slopes/README.md), allowing only the
executable identifier and dependent seal to change.

Run from the repository root with Python 3.11 or later.

```sh
python3 -B benchmarks/m3/swept-cover/verify_cover.py
python3 -B benchmarks/m3/swept-cover/test_cover.py -v
```
