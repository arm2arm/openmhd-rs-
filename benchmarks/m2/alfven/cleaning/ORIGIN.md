# Moving auxiliary grid on the six B01 restart chains

15 December 2026 UTC. Registration before extracting the origin histories.
Extend the [S9 product-grid check](../../../../docs/galaxy/M2C_NONCONSTANT_GAUGE.md#measured-s9-outcome)
to the irregular meshes of the [cleaning replay](CONTINUATION.md).
Start at the six sealed window 36 endpoints and check every subsequent
window through 40. Extend in contiguous batches as the scalar records
become available.

In the periodic unit cube, reconstruct the volume-weighted gas velocity
from actual cell volumes, mass and momentum at the start of each accepted
interval and at its first Heun stage. For the predictor use the new
geometry with the predicted gas integrals. Use both velocities with
weights Δt/2 in the accepted displacement. Keep the actual dyadic clock,
field configuration, boosts, owner order and all binary64 values.

1. Match the raw native and predictor digests to the two-fit scalar
   replay. Require exact identity of the catalog, original and migrated
   states, step counts, times, ticks and checkpoint links.
2. Repeat the ordered binary64 sums, division, translation, wrapping
   and signed winding updates. Require exact endpoint words on all three
   axes and matching integer turns on each sealed checkpoint.
3. Independently divide momenta directly by mass and use compensated
   summation for the signed and absolute volume means. Compare each
   window's predicted displacement with the difference of the *lifted*
   checkpoint positions. For each axis add the original S9 bounds over
   the window, using γ = (512 + 16)u / (1 − (512 + 16)u) and u = 2⁻⁵³.
   Each accepted interval contributes 4γ Δt M + 8u where M is the
   average of the two absolute volume means. Each shift must be
   strictly less than a box width.
4. Quantify whether using only the initial stage or weighting velocity
   by mass instead of volume would be detectable at the same bound.
   Reject a missing winding, a changed endpoint word, wrong order,
   mismatched clock or nonpositive volume or mass in the controls.

Use one CPU and 4 GiB per independent case, single-threaded BLAS and
a 15-minute limit. Test the reader before the 24 archived replays.
No new physical integrations. Stop on the first failure in a chain.
Only window boundaries have observed origins in these traces.
A matching terminal origin cannot prove each intermediate origin or
the full advective vector-potential equation.
