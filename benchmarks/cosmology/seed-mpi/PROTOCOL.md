# Selecting a central black-hole seed across MPI ranks

Registered on 30 December 2026 UTC on the integration branch after
`1ee6aab51`. Use the [G3 dense box](../stellar-mpi/PROTOCOL.md) with
16³ gas cells and 16³ dark particles, the same periodic volume, units,
precision, thermal source and three accepted endpoints. Query the
specific potential of the gas, dark matter and live stars at those
endpoints for a preselected halo. Keep the evolution unchanged.
This checks site selection separately from swallowing, feedback,
subcycling and halo identification.

1. For the long-range potential check every binary64 value and both
   terms of the scalar binding against serial mesh energy for CIC and
   TSC assignment with one and multiple peer layouts. Include particles
   across the periodic seam, an empty owner and a single particle.
   Recheck that the original force and binding test passes.
2. Check the discrete minimum against prescribed specific potentials
   with a periodic neighbour, equal minima on different ranks, empty
   local candidate lists, and invalid input on one rank. Order finite
   potentials by total order and break ties with the smaller global
   name (gas, dark, then stars in global birth order).
3. After the controls pass, run the ordinary serial solve and the
   divided solve with 1, 2 and 4 MPI ranks, one Rayon thread per rank.
   At each endpoint use a = 0.0100001 or later, the final dark ID as
   anchor, and a 2 physical kpc/h radius. Require identical positions
   in binary64, equality of all existing box diagnostics under the
   linked G3 rules (exact fingerprints and counts, 10⁻¹¹ relative for
   floating sums), and at least one birth in every interval. Also check
   the stricter question of bitwise identity for the sums. Check that a
   rank-dependent anchor and a premature query are rejected collectively.
   Keep the existing guard against enabling distributed K08 evolution.

Run all new tests and evolutions only on REANA. Each independent case
gets one workflow, with ready cases submitted concurrently. Request one
CPU and 3 GiB per control, one CPU per MPI rank and 6 GiB per box.
Use a single test harness thread and keep ancillary libraries single
threaded. Record commands, digests and failed attempts. No change to
the C3 completion conditions or to the default evolution.
