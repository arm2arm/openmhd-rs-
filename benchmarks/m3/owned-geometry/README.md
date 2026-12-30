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

## Common #553 control

Also retain the full plan at revision
`78750b0f8431c4aa639ab80378713a8ffc7bd491`, path
`benchmarks/m2/shared-solve/profile/PLAN.md`. This is a protocol reference,
with no build dependency. Use `standing 16 jitter sampled reuse 128 3 1 2 state.bin`
at 1, 2 and uneven 3 ranks. The unit-box C02 positions use jitter seed
20261122, ID (73, (i×N+j)×N+k), k fastest. Compare the initial geometry
and then each rebuilt epoch by the original exact rules above. For one
rank use the full oracle only. A single rank owns all N sites by definition
and cannot pass the strict distributed storage check.

After integration require exact STATE, MACRO except timing, MEAN, BUDGET,
checks, iteration counts and accepted endpoints through the eight steps.
Compare native checkpoint bytes within a build. Across builds verify both
seals and exclude only source and binary fingerprints and the two dependent
checksums. Keep GCL ≤ 1e-12, driver true residual ≤ 1e-9, solver target
1e-11, positive density and pressure, and scaled gas drift ≤ 1e-10.
The stand-alone geometry interface can check the initial catalogue.
Only the integrated driver can check all wave endpoints and checkpoints.
