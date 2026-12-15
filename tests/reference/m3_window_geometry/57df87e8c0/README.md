# Initial generator path and migrating vertex records

The [implementation and two-node report](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/WINDOW_GEOMETRY.md)
compares `57df87e8c0edc8dd6feeaef574a90a1d0e78e425`
against the [ordered stencil build](../../m3_stencil_keys/180852569b/README.md).

The [REANA archive](reana.json.gz) covers 17 runs. The compressed
native images preserve the new serial 4³, 8³ and 16³ endpoints and
a pending 4³ restart. The restart resumed from two to four ranks.
Serial and MPI histories matched. Work was unchanged. For the two
forced migrations the replay checks each extra byte count before
comparing the other diagnostics against the control. The original
records and native restart seals stay intact.

Each row below reports the maximum process high-water mark over
ranks in a single REANA run. Local rollback releases the parent.
Resident rollback can retain the complete initial tessellation.

| Cells | Ranks × workers | Rollback | Previous peak (KiB) | New peak (KiB) | Change |
| --- | ---: | --- | ---: | ---: | ---: |
| 4³ irregular | 3 × 2 | Local | 53,764 | 57,572 | +7.08% |
| 4³ irregular | 8 × 1 | Local | 46,028 | 45,136 | −1.94% |
| 8³ | 4 × 2 | Local | 66,424 | 65,368 | −1.59% |
| 8³ | 8 × 1 | Local | 59,636 | 56,832 | −4.70% |
| 16³ | 4 × 2 | Resident | 387,656 | 387,820 | +0.04% |
| 16³ | 8 × 1 | Resident | 292,356 | 294,212 | +0.64% |
| 16³ | 4 × 2 | Local | 295,280 | 293,844 | −0.49% |
| 16³ | 8 × 1 | Local | 205,252 | 199,132 | −2.98% |

The [two-node 16³ archive](slurm.json.gz) contains both serial
references and six pairs on nnewl2. Median peak memory rose 0.38%
on four ranks and fell 1.69% on eight. The [4³ probe](migration.json.gz)
retains the additional rejected and accepted migrations. The extra
traffic per rank matched REANA. Both 4³ layouts used more bytes.
The current mesh and synchronized state remain replicated.

Replay from the repository root with Python 3.12.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_window_geometry.py -v
```
