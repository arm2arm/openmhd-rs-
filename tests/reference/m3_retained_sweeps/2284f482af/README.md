# Retaining only the previous sweep measurements

The [two-node report](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/RETAINED_SWEEPS.md)
compares `2284f482af652273ad3be2f15b66db60154cbe14` with the
[previous moving window](../../m3_window_geometry/57df87e8c0/README.md).

The [REANA archive](reana.json.gz) covers 17 runs with four distinct
native images. These are the serial 4³, 8³ and 16³ endpoints and a
pending 4³ checkpoint. The two-rank checkpoint resumed on four ranks
with 32 pending cells. The 8³ serial reference used an independent
4 GiB submission with identical staged inputs after the first request
stayed pending. The archive identifies the completed submission.
Each original native file retains its executable and integrity seals.

## Maximum process memory

Each measurement is the largest process high-water mark in a single
REANA run. Local rollback keeps the opening state on its owners.
Resident rollback retains a complete parent on each rank.

| Cells | MPI ranks × Rayon workers | Rollback | Previous peak (KiB) | New peak (KiB) | Change |
| --- | ---: | --- | ---: | ---: | ---: |
| 4³ irregular | 3 × 2 | Local | 57,572 | 52,164 | -9.39% |
| 4³ irregular | 8 × 1 | Local | 45,136 | 46,124 | +2.19% |
| 8³ | 4 × 2 | Local | 65,368 | 63,544 | -2.79% |
| 8³ | 8 × 1 | Local | 56,832 | 56,928 | +0.17% |
| 16³ | 4 × 2 | Resident | 387,820 | 348,236 | -10.21% |
| 16³ | 8 × 1 | Resident | 294,212 | 264,272 | -10.18% |
| 16³ | 4 × 2 | Local | 293,844 | 296,880 | +1.03% |
| 16³ | 8 × 1 | Local | 199,132 | 201,588 | +1.23% |

The 16³ reduction with resident rollback did not carry over to local
rollback. On nnewl2 the [six 16³ pairs](slurm.json.gz) with local
rollback had less than 0.4% change in median peak memory in either
layout. The [irregular 4³ runs](migration.json.gz) confirmed the
per-rank extra traffic for the rejected attempt and all four committed
migrations. The current mesh and synchronized parent still span the
domain.

Replay with Python 3.12 from the repository root.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_retained_sweeps.py -v
```
