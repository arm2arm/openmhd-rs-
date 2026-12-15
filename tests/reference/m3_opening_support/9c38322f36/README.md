# Opening geometry retained during a moving window

Source `9c38322f369ac3f73cc1a536cb5ff03ce8d4d0b6`.
The [previous comparison](../../m3_window_inputs/d2b75a42fd/README.md)
removed the old gas state, rates and closure from the live trial.
The next change keeps the original cell support, velocities, magnetic
stencils and cutoff rule while letting the rest of the old epoch go
after the first drift. A stationary step still borrows its full epoch.
The path check retains cell order, face keys, periodic images, vertex
support and the original smooth-cutoff rule.

## REANA

The [receipts](reana.json.gz) cover the same 17 cases as the previous
build. All physical histories, work and application traffic agreed.
The four new compressed files preserve the single-rank endpoints for
4³, 8³ and 16³ and the pending 4³ state. Each completed trajectory matched
the native image from its own serial build. The pending file resumed
from two ranks to four. Comparisons validate the separate executable
digests and both file seals. The 16³ file matches in all 688,594
remaining bytes. No file is rewritten to permit a restart.

The table reports the largest process high-water mark over ranks.
Each entry comes from a single MPICH run. The two rows for each
layout at 16³ distinguish holding a complete parent on every rank
from the opt-in owner-local rollback. All figures use the same
periodic switching-wave clock and the same output schedule.

| Cells | Ranks × workers | Rollback | Previous peak (KiB) | New peak (KiB) | Change |
| --- | ---: | --- | ---: | ---: | ---: |
| 8³ | 4 × 2 | Local | 75,212 | 66,504 | −11.58% |
| 8³ | 8 × 1 | Local | 68,600 | 60,820 | −11.34% |
| 16³ | 4 × 2 | Resident | 384,540 | 383,984 | −0.14% |
| 16³ | 4 × 2 | Local | 382,824 | 319,256 | −16.61% |
| 16³ | 8 × 1 | Resident | 288,288 | 288,616 | +0.11% |
| 16³ | 8 × 1 | Local | 286,272 | 235,532 | −17.72% |

The 4³ irregular rejection probe on eight ranks increased from
47,464 to 47,876 KiB. Timings on shared workers varied. These
observations do not establish an inter-node speedup. The complete
accepted geometry, magnetic stencils and synchronized state are
still held on each rank. The [two-node measurements](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/OPENING_SUPPORT.md)
and [raw records](slurm.json.gz) include three pairs per layout on
nnewl2. Local rollback reduced the median peak by 12.29% and 12.64%
with four and eight ranks. Wall time rose 1.57% and 3.21%.

Replay the checks from the repository root with Python 3.12.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_opening_support.py -v
```
