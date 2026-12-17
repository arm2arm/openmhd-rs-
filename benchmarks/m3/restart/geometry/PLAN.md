# Distributed reconstruction of a synchronized parent

17 December 2026 UTC · [Previous reader and test](../README.md)

Keep the native file, coefficients, flux formulas, ownership of the
pending updates and numerical thresholds fixed. Compare two ways
to rebuild the accepted parent inside the collective reader. The
control clips every cell and solves every face on every rank.
The candidate assigns each irregular clip and each canonical
Riemann problem to a producer using the Peano–Hilbert curve.
Keep the same ordered assembly. The product shortcut has no clips.
The reconstructed metrics and static fits remain replicated.

## Gates

1. Build one executable. Run the existing restart and codec tests.
   Cover resealed edits, incorrect clip identity, missing face,
   successful retry, Cartesian support, pending replay and rollback.
2. Use the [periodic Lloyd fixture](../PLAN.md) and its numerical
   limits. Require all serial diagnostics, all native digests and
   the final bytes at 4³ and 8³. Use a two-rank prefix and a
   four-rank restart as a small control. Include a separate MPICH
   build on REANA. Compare within each build.
3. Before timing a layout, compare its reconstructed parent
   directly with an independent serial rebuild on each rank.
   Check ordered generator IDs and winding, cell measures and
   incidences, surface metrics, polygon coordinates, vertex
   supports, magnetic sample keys and every face interpolation
   coefficient. Verify the derived-state witness. Require one
   clip per irregular generator and one solve per face across
   the ranks. Exercise 96 ranks with 64 cells and a reader
   assigned zero clips. Reject a modified pending record.
4. For 8³ resume from eight ranks on 96, and from 96 on eight.
   Keep the same two-node placement and thread counts as the
   previous experiment. Use the same binary and input in each
   pair. Exclude the extra serial audit from timing. Run three
   pairs for each layout in separate consecutive allocations,
   reversing order for pair two. Use the last, first and middle
   ranks as readers, respectively. Stop on any failed gate.

## Interpretation

Report all wall times and the median per layout. For each run take
the maximum rank time in parent restoration and in the complete
restart separately. Compare the median of these maxima, the peak
rank RSS and application bytes received. A lower parent median alone
cannot establish a speedup for the resumed job. Record any regression
and keep the candidate opt-in. Do not infer strong or weak scaling,
or claim full distribution of synchronized mesh storage.
