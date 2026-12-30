# Owned periodic geometry comparison for #554

Frozen before measurement against the full supported indexed periodic build at
`a0bf966983b82d04b23be664dd34d7952eaf9d73`. Preserve the reference, existing
closure checks, resource limits, historical failures and #553 paired protocol.

Use `moving_mesh::three_d::owned_fixture::two_rank_sites(rank)` with two ranks.
Each generates 256 sites in the unit periodic cube. IDs are lossless namespace
and counter pairs. Use f64 in code units. No fluid state, EOS or magnetic field
is evolved in this comparison. The expected 512 cells have volume 1/512,
zero centroid offset and six square faces of area 1/64. Every corner has
seven other supporting generators. Check both cuts, including the z seam.

Compare by ID and oriented trajectory key after translation of local slots.
Require exact equality of neighbor and support sets, birth and retirement
sets, exactly one owner per ID and one producer per key. Require bit equality
of cell measures, face metrics, both copies of a cut polygon, vertices and
chart translations against the same-build full indexed oracle. Test regular
and displaced inputs, motion off a product, winding, uneven and empty ranks,
missing and stale ghost data, collective rejection and retry with fresh
generations. Reject any silent fallback or partial publication.

For each layout record per-rank owned and ghost counts, sent and received
site bytes, retries, fallbacks and maximum retained and temporary storage.
Require strictly fewer than N real sites and N measures per rank throughout
each distributed build. Keep the full oracle outside this accounting.
Report limits separately from the later 16³ parity and 64³/128³ paired
wave runs in #553. Geometry alone cannot qualify MHD or establish speedup.
