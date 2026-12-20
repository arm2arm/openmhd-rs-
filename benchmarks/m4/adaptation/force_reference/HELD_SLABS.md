# Held gravity kicks on distributed PM slabs

20 December 2026 UTC · [Force tests](../../../cosmology/treepm/SLABS.md) · [Gravity schedule](INTERLACE.md)

## Protocol before the MPI comparisons

Keep the existing volume weights, particle rules, binary64 periodic
unit box, ideal MHD gas, fixed scale factor and three dyadic levels.
Compare only where the long force and the held force history reside.
Use the serial schedule to select disjoint source masks on every
rank. Both species still serve as targets even when their own source
mass is zero in a particular mask. Return the final weighted fields
to the existing common gas and particle integrator once per boundary.
The accepted geometry, weights and energy checks remain replicated.

1. Run the existing small PM suite with `--held`. Require the 5³
   and 8³ interlaced gas and particle kicks to reproduce every serial
   component bit for bit at all five boundaries. Check the sequence of
   13 masked solves, including an idle rank and two local workers.
2. On multiple ranks, change one rank's bins and a particle mass in
   separate trials. Corrupt the second solve of the middle boundary
   after two previous kicks. Reject each error on all ranks and reuse
   the same history on retry. No rank may store more than two slow
   force vectors per local target.
3. After the small suite passes, run the adaptive `live8-pair3`
   benchmark with mixed and fine gravity clocks, once with serial
   forces and once with two ranks using `owner-density-slabs-`.
   Compare the first block including its mesh edit and particle
   update. Require exact trace and native checkpoint bytes for the
   same executable, law and clock. Record the two communication
   counters separately for solving the field and gathering the kick.
4. Resume the mixed block-one boundary on four ranks, advance to
   block four and compare with uninterrupted serial evolution. Check
   that a changed sampling law is rejected at restart. Keep the
   original limits for positivity, momentum, mechanical work, GCL,
   magnetic projection and all three divergence diagnostics.

These controls measure correctness and storage. The full adaptive
trajectory, particle-mesh energy distribution, physical convergence
and scaling remain separate gates.
