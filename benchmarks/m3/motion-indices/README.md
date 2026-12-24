# Lookup storage for distributed motion rates

[Comparison plan](PLAN.md) · [Earlier restart tests](../clock-caps/README.md)

A face has one global ordinal. Its normal speed is needed on ranks incident to the face and on the assigned flux producer. Each rank used to retain a 32-bit slot for every face and every cell, including missing entries. The [restricted motion kernel](../../../crates/moving-mesh/src/three_d/motion/owned.rs) now merges the two sorted face lists, checks exact coverage against local incidences and evaluates each retained rate once. Cell rates remain in owner order, followed by imports in increasing global order. The receiver checks the whole halo before appending any row.

The [index](../../../crates/moving-mesh/src/three_d/motion/owned/slots.rs) uses a sorted list of live ordinals for sparse subsets. For denser ones a 32-bit mask marks live rows in each group of 32. A second 32-bit word counts all rows in previous groups. Adding the number of set bits before an ordinal gives its position in the local array. Missing rows, stale handles and out-of-range lookups remain errors. No heap storage is needed for either a complete or an empty range.

## Measurements

<!-- replay: python3 verify_indices.py -->

| Cells | MPI × workers | Previous index bytes | New index bytes | Reduction |
| --- | --- | ---: | ---: | ---: |
| 4³ | 4 × 2 | 2,404 | 168 | 93.01% |
| 8³ | 4 × 2 | 18,292 | 1,272 | 93.05% |
| 8³ | 8 × 1 | 18,292 | 1,272 | 93.05% |

The columns are the maximum heap payload in bytes of the cell and face lookup arrays together on one rank at one tick. The two maxima are taken separately over 14 updates. Neither includes the geometry catalogue, the rate arrays, fixed headers, allocator overhead or transient storage. We checked both timestep settings on all three layouts, the two-rank prefixes and the existing four-rank rollback test. Each continuation must match its serial checkpoint and all physical diagnostics. The comparison also checks the previous geometry, stencils, motion-row counts and clock decisions at every rank and tick.

The index payload is bounded by four bytes per stored row. A dense subset can still use a bit per global ordinal plus block counts. A complete copy of the geometric catalogue and velocity map remains on each rank. The table cannot establish a total-memory or speed advantage.

## Reproduction

The [runner](../../../tests/reference/m3_motion_indices/053a5e750e/case.py.txt) and [REANA archive](../../../tests/reference/m3_motion_indices/053a5e750e/mpich.zip) use the same irregular periodic ideal-MHD fixture and independent-case policy as the [clock comparison](../clock-caps/PLAN.md). Use Python 3.11 or newer from the repository root.

```sh
python3 -B benchmarks/m3/motion-indices/verify_indices.py
python3 -B benchmarks/m3/motion-indices/test_indices.py -v
```
