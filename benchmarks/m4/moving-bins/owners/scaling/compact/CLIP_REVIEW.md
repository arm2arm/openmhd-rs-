# Ordered checks of distributed moving cells

On one irregular 16³ drift across two nodes, routing cell summaries
reduced aggregate received bytes by **12.2%** against
[face tensor routing](FLUX_MOMENTS.md). At 4³ and 8³ this path
still moved more bytes than complete-coordinate clipping. In the 4³
gas calculation traffic fell **1.5%**. The repeated gas timings showed
no speedup. M3 remains open.

## What moved

The opt-in flux-moment drift handles irregular mixed-clock steps with
the topological stencil and owner columns. Each cell owner still clips
its assigned cells. For each consecutive group of at most 512 cells,
the [review code](../../../../../../crates/moving-mesh/src/three_d/oracle/certified/local/review.rs)
chooses the rank owning the largest number of cells in that group.
Ties rotate from the group index. This choice leaves the Peano–Hilbert
ownership cut and the assignment of flux work unchanged.

The selected rank checks the original 216-byte summaries in global
cell order. Other incident ranks receive two hashes, one for the packet
and one for its summary. The sender checks a digest receipt for each
nonempty delivery. The result passed to all ranks includes the two
words of the compensated volume sum, cumulative counts and retry
state. The next group continues that same sum. Missing receipts or
incorrect routes stop the calculation.

## Geometry on two nodes

The [runner](clip_review.sh) uses the [drift example](../../../../../../apps/openmhd-mpi/examples/drift-sites.rs)
to compare a sheared, wrapped endpoint with complete-coordinate
clipping. In this experiment only, flux jobs cycle over active ranks
so some receivers own neither incident cell. The 4³ test has one idle
rank. All runs used eight bound cores. Job 5276 stopped before launch
because the allocation shared a CPU. Job 5278 passed the placement check.

| Previous / new jobs | Cells | MPI × Rayon | Previous bytes | New bytes | Complete-coordinate bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| 5253 / 5275 | 4³ | 4 × 2 | 472,385 | 444,892 | 286,416 |
| 5254 / 5277 | 8³ | 4 × 2 | 3,231,663 | 3,000,394 | 2,284,584 |
| 5255 / 5278 | 16³ | 8 × 1 | 46,612,267 | 40,914,387 | 42,897,232 |

These counters sum received application bytes across ranks. They exclude
agreement collectives and transport overhead. The 16³ exchange for the
eight groups fell from 6,684,160 to 986,280 bytes. It carried 3,072
remote summaries, 3,095 hash pairs and 152 receipts. The reduction of
5,697,880 bytes accounts for the entire traffic change. Five of eight
ranks checked groups, with three groups on the busiest reviewer.
The peak site count stayed at 1,728 and the peak resident polygon count
at 4,955 across 32,746 faces. Shared surface and cell records remain
replicated. This 16³ result covers a single geometry update.

## Gas, restart and rollback

Job 5279 ran 16 ticks of the irregular 4³ mixed-clock gas fixture.
The physical fields, magnetic divergence records, scheduled exchanges
and all 11,214 bytes of comparable checkpoint payload matched.
The [cost replay](review_rows.py) checks the change from one counted
exchange row per clipped cell to one per reviewed group. It also
accounts for the rejected prefix on rollback.

Jobs 5280 and 5281 each ran four pairs with four MPI ranks and two
Rayon workers per rank. Each pair used the same cores. The earlier
binary ran first on pairs one and four and second on pairs two and
three. Times are medians of the maximum rank time in each run.

| Job | Nodes | Previous seconds | New seconds | Change |
| --- | ---: | ---: | ---: | ---: |
| 5280 | 1 | 11.9510 | 12.0401 | +0.75% |
| 5281 | 2 | 12.0085 | 12.0444 | +0.30% |

Received bytes per trajectory fell from 18,797,668 to 18,514,408
in every pair. The small timing differences give no evidence of a
performance gain. These runs keep the worker count fixed. Strong and
weak scaling still need measurements on the integrated solver.

## Reproduction

The [archive](../../../../../../tests/reference/m3_clip_review/81faf86739)
compares `81faf86739066d9d326e4088c7e736bd5ed3f7e2` with
`218b245c37ce46d954b1187863e8e98fa1bbb4ec`. Job 5273 passed
216 vector-potential and 166 mesh tests. REANA passed formatting,
Clippy, 1,027 workspace tests and three MPI tests. The workspace run
skipped ten release-scale tests. All 17 MPICH cases matched the earlier
physical histories and the four distinct checkpoint payloads. These
include a two-rank prefix resumed on four ranks, three- and eight-rank
rollback cases and 8³ and 16³ product-wave controls.

Job 5282 passed 330 offline tests across 34 suites. Replay this
comparison, including the damaged-record tests, from the repository
root with Python 3.12.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_clip_review.py -v
```
