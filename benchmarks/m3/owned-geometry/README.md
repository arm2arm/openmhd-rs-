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

## Geometry contract

[The builder](../../../crates/moving-mesh/src/three_d/oracle/indexed/share/owned.rs)
takes only the current rank's sites in increasing persistent ID order.
ID ranges must be disjoint and ordered by rank. Empty ranges are valid.
Use `OwnedGeometry3::build(domain, generation, &local, peers)` from the
communicating thread. Every rank participates. `cells()` and `owners()`
have the same order. `owned_cells()` returns the local slots with complete
fans. Each face endpoint and vertex plane indexes this same table.
`slot(id, image)` preserves the image, and `cell(slot)` checks the epoch.
Images of supporting planes are relative to the wrapped left site. Face
keys and incidence neighbours carry the trajectory image including winding.

Use `drift(next_generation, &owned_velocities, dt, peers)` for a new
endpoint on the same cut. Velocities follow the order of owned cells.
The input mesh remains immutable. Commit by replacing it or discard the
trial and retry with a fresh generation. Rebuild with `build` after
redistributing IDs. The digest covers all ordered owner inputs, boundaries
and generation. Drift checks that ranks start from the same parent.
A process-local epoch also invalidates slots from discarded trial objects.
Compare the keys from `produced_faces()` at two endpoints to detect changes
on a fixed cut. A changed cut needs redistribution of the old keys first.

### Why the halo covers all active planes

1. Each rank shares one compact record with its ID endpoints, count, input
   digest and three occupied coordinate intervals. The largest gap selects
   the seam on each axis. Even a poor gap choice still contains every
   local site. No global per-cell directory or moment summaries are needed.
2. Start with R = 0.9 max(width) / N^(1/3) for N sites. Each source sends
   the sites in the requesting rank's intervals expanded by 2R, including
   periodic copies, ties and outward rounding. The axial test is a superset
   of the Euclidean ball. Exchange counts first. Reject collectively before
   sending coordinates if any receiver would hold all N real sites.
3. Build the local dyadic bin index. Include each bisector within R and
   the six axial self-image planes. These planes confine the clip to half
   a box on each axis. Any more distant image beyond the ±1 inventory
   is strictly farther than a nearer copy of that site. The original
   clipper validates vertices against the included planes and tests each
   exact homogeneous vertex against R². If this last test fails anywhere,
   throw away the entire round, multiply R by 1.25 and repeat. Stop with
   an error at the resource limits or after 32 trials.
4. A convex cell whose vertices pass lies inside that ball. A site farther
   than 2R from the owner is strictly farther than the owner anywhere in
   the cell by the triangle inequality. This proves exclusion even for
   vertex-only contacts. At a shared vertex any two incident generators
   are at most 2R apart. Both ranks therefore have every support needed
   for that polygon, including all eight generators at lattice corners.
5. The higher-ID owner sends its exact side to the lower-ID owner. The
   latter checks the common polygon in reverse order and the original
   reciprocal metric limits, then returns one canonical face with its
   fan, covariance and supports. The receiver checks the requested keys.
   Only owned cells undergo shared closure. Carry the compensated sum and
   the incomplete tile cost across ranks in ID order. Exchange final
   measures on the certified site routes. A stale packet, missing support,
   invalid owner, failed closure or exhausted budget rejects the trial.

This differs from the earlier [paired clipping experiment](../../m4/moving-bins/owners/scaling/compact/PAIRED_SITES.md).
There each incident rank replayed the other side using a 4R import and
global summaries. Its 8³ static and 16³ moving comparisons could retain
all sites. Those records remain historical controls.

### Storage and limits

Every trial indexes only the sites admitted by the count check. Site
and measure arrays use precisely those local slots or a subset. The
coordinates are never broadcast. A receiver can still approach N−1 for a
poor cut. A thin or highly scattered partition may be rejected outright.
One rank, walls, interleaved ID ranges, a cut requiring all sites, higher
fit rings, ghost incidence fans and continuous contact detection are
outside this API. A ghost supplies position, winding and measures.
Additional stencils need separate certificates. The legacy moving MHD
path still retains full metrics and state, including the complete-polygon
paths for cubic and one-sided corner rates. This work does not connect
the sweep, projected field update or checkpoint writer.

Each `GEOMETRY` row reports per-build maxima and totals from `stats()`.
Use the maximum over ranks for each layout. Sent and received site bytes
count sealed packets, including retries. The combined message counts also
include sides, faces and measures. They omit the small bounds, counts,
agreement reductions and MPI framing. For the regular two-rank fixture,
each process should keep 256 owned and 128 ghost cells, with one sealed
packet in each direction (136 header bytes + 128 × 72 bytes = 9,352).
This is an analytic expectation.

Retained bytes count the object and allocated cell, index, incidence,
tensor, polygon, fan and support capacities. Temporary bytes sum component
maxima for the index, sealed exchanges, cell and face staging and estimated
raw clip payload, plus local drift inputs. The clip estimate charges the
largest observed side to buffered sides, up to two owner batches at the
largest observed owner size and the largest decoded remote batch.
This is a storage model. It excludes allocator overhead, maps, transport
copies and worker arithmetic scratch. A live parent has its own retained
cost. Use the separate Linux process high-water mark to capture those
costs. The threaded tests share a process and also hold oracle data.

## Pending runs and resource budget

After authorization, preflight a locked release build with the common
#553 settings. Keep the source, compiler, host, flags, executable hashes
and raw rank logs. Use one job per independent case after its dependencies
pass. Stop on failure. Do not use the test harness to measure process RSS.

```sh
cargo test --locked --release -p moving-mesh --features large-geometry-budget \
  --test owned_geometry -- --include-ignored --nocapture
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked \
  --features large-geometry-budget --example owned-geometry
exe=apps/openmhd-mpi/target/release/examples/owned-geometry
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
mpiexec -n 1 "$exe" c02.rows
sha256sum c02.rows
mpiexec -n 2 "$exe" c02.rows
mpiexec -n 3 "$exe" c02.rows
```

The example fixes two Rayon workers. The one-rank run creates a fresh
262,144-byte file with two digests per ID. The two independent readers
generate only their local jitter sites, seek one record at a time and
check every metric, plus each owned fan in order with periodic images,
orientation, chart translation, polygon and support IDs. Require zero
exit, one row per distributed rank, equal sent and received totals,
4,096 owners, matching producer count and zero fallbacks. Capture
`VmHWM` on Linux. No solver state is advanced.

Planning caps after the build are 4 cores, 8 GiB and 10 minutes for the
threaded geometry checks, then 3 cores and 4 GiB per MPI rank for up to
10 minutes per layout (1+2+3 ranks). This budgets 3.67 core-hours total.
The later integrated #553 parity step needs one A/B pair per layout
(3 cores/rank, allow 10 minutes per launch, 6 core-hours). These are
allocation estimates. The paired 64³/128³ campaign is shared with #553,
not an additional request. At the [archived eight-step durations](../../m2/shared-solve/README.md),
one warmup and three measured pairs per grid and layout would consume
8 × [192 × (123.0 + 1,180.3) + 384 × (90.4 + 769.6)] / 3,600 ≈ 1,290
core-hours before build, launch and output overhead. Retain the old AVX2
whole-file discrepancy and launcher failure. No performance result follows
from this estimate.
