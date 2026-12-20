# Distributed binding energy for volume CIC

20 December 2026 UTC · [Slab long force](../../../cosmology/treepm/SLABS.md) · [Particle placement](INTERLACE.md)

The adaptive example still evaluates the periodic potential on a
complete replicated grid after distributing the kicks. Test the scalar
energy calculation separately. The two full complex arrays used by
the serial diagnostic each contain N³ entries, even on an empty rank.
For this test keep the existing periodic volume weights, zero-mode
removal, density compensation, particle self term and gas self binding.
Use binary64 and the existing comoving code convention for G and box
length. This diagnostic does not supply the short-range tree term.

## Protocol before measuring

1. Compare both energy terms separately and bit for bit with serial on
   grids of side 3, 4, 5, 8 and 11. Use translated weights, particles
   across periodic boundaries and gas alone. Reuse the independent
   signed-mode controls for the interlaced rule. Reject invalid masses
   and gravity. Keep the existing serial force and energy tests.
2. On two nodes check 5³ and 8³ with plain volume CIC, the compensated
   band, interlacing and gas alone. Use 1, 3, 4 and 9 ranks with at
   least one multi-worker layout. Include ranks with no owned cells,
   particles or grid planes. Check both energies, all grid counts and
   the finite lag table. Require a collective rejection and exact retry
   after a change to the shared mass map and each damaged peer phase.
3. Preserve the deposited and point terms separately in the receipts.
   Report resident grid sizes, elapsed time and payload, including
   overhead of the two-scalar ordering pass. A pass establishes a
   diagnostic on this mesh and law. It cannot establish physical
   convergence of the force, conservation through collapse or M3
   completion.
