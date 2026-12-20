# Compact inverse indices for moving cell and face ordinals

20 December 2026 UTC · [Preceding MPI cut](../synchronized-cells/PLAN.md)

The local clock ledger, incident face history, gas halo and reconstruction traces previously kept four inverse arrays indexed by global cell or face ordinal. Reuse the [motion index](../motion-indices/README.md) for all four. An empty or full cut needs no heap payload. Otherwise use the smaller of an ordered list of 32-bit ordinals and blocks of 32 membership bits with one 32-bit starting position. A catalogue larger than the 32-bit range uses full-width ordinals. Check ordering, uniqueness and bounds before constructing the inverse. The Lloyd opening also streams the previous face endpoints from the geometry.

The forward ordinals, cell ownership, geometry, schedule endpoints and potential sample slots remain separate. The storage comparison counts only the four inverse lookups before posting, including self faces once and distinct periodic faces separately. On a 64-bit target the previous arrays used 32 bytes per global cell plus eight bytes per global face. For a catalogue of length $N$ with $k$ stored entries in the 32-bit range, the new heap bound in bytes is $\min(4k,8\lceil N/32\rceil)$. No timing or full resident memory improvement follows from this bound.

## Validation plan

- Run formatting, strict Clippy and the workspace and MPI suites on REANA. Compare every inverse against ordered search including invalid IDs, block boundaries, idle ranks, duplicate destinations and a synthetic catalogue wider than 32 bits. Check the streamed incident sets at one, four, 65 and 96 logical ranks.
- After both checks pass, repeat the [twelve workflows](../incident-clocks/PLAN.md) under the existing resources, dependency order and failure stops. Require exact agreement with serial tick histories and final checkpoint bytes within the build. Compare the physical data with f663b08d01 and retain all rollback and migration failures.
- Pair every INVERSE record with its FACECLOCK counts, gas catalogue and owned cells. Check per-rank allocation in bytes against the exact choice of representation, including full cuts. Compare both clock modes at 4³ and 8³. Report the largest simultaneous sum of all four inverse indices per rank and tick and the previous array bytes on the same fixtures. Keep separate the additional storage for magnetic reconstruction and the broader inter-node qualification.
