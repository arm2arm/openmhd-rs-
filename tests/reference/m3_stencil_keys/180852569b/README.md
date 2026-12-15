# Ordered periodic stencil keys during a mixed moving window

Source `180852569b5b90ea1985ffe2b8202e05152147c9`.
The [previous build](../../m3_opening_support/9c38322f36/README.md)
kept a full opening magnetic operator for stencil checks after the
first drift. This version records the center ID, ring number, ordered
owner ordinals and periodic image of each sample. Repeated owners
with different periodic images are distinct samples. The table
verifies the corresponding real cell IDs against the mesh.

## Numerical contract

The [restricted fit](../../../../crates/mhd-vector-pot/src/operators3/shared_face/local.rs)
still computes fresh coefficients using the current geometry.
A changed ring, owner, or periodic image in a selected fit fails the
check. A restricted operator cannot act as the original full source.
The smooth metric cutoff retains its ring-zero rule. No opening
fit coefficient, covariance or displacement enters a later evaluation.
The weak-reference test checks that the original operator can expire
while the support and keys survive. A second check alters a single
periodic image without changing its owner.

## Measured effects

All [17 REANA cases](reana.json.gz) matched the previous build in
physical values, work, receive bytes, pending transfers and writer
selection. The read-only comparison checks each build's native seals
and executable digest, and compares all remaining bytes. The wave
files agreed on 688,594 bytes at 16³. The pending file with 32 waiting
cells resumed from two ranks to four. A temporary service timeout
cleared on the same workflow. No failed run was substituted.

The following single-run measurements use the same periodic switching
wave as the previous build. Each value is the largest reported process
high-water mark over all ranks. Timings on shared workers are too
variable to establish a performance gain.

| Cells | Ranks × workers | Rollback | Previous peak (KiB) | New peak (KiB) | Change |
| --- | ---: | --- | ---: | ---: | ---: |
| 8³ | 4 × 2 | Local | 66,504 | 66,424 | −0.12% |
| 8³ | 8 × 1 | Local | 60,820 | 59,636 | −1.95% |
| 16³ | 4 × 2 | Resident | 383,984 | 387,656 | +0.96% |
| 16³ | 4 × 2 | Local | 319,256 | 295,280 | −7.51% |
| 16³ | 8 × 1 | Resident | 288,616 | 292,356 | +1.30% |
| 16³ | 8 × 1 | Local | 235,532 | 205,252 | −12.86% |

The resident path still holds its own complete parent. The additional
table can increase its peak. With owner-local rollback the old dense
operators can go away after the opening drift. The mesh support,
ordered stencil keys and synchronized state remain global. The table
still grows with the global cell count. See the
[two-node comparison](../../../../benchmarks/m4/moving-bins/owners/scaling/compact/STENCIL_KEYS.md)
and [raw records](slurm.json.gz) for three pairs per layout on nnewl2.
Median peak process memory fell 4.98% with four ranks and 7.43% with
eight. The four-rank wall time changes had both signs.

Replay from the repository root with Python 3.12.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_stencil_keys.py -v
```
