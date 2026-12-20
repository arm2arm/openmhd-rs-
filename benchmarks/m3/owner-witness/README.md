# Owner-held synchronized rows

20 December 2026 UTC · [Parent operator measurement](../operator-cells/README.md)

Control `83db913e` always extends the synchronized magnetic halo to
the witness writer, retaining all B rows there. The same rank collects
all raw vector rates, scalar rates and defects. This is ten binary64
values per global cell plus the incoming messages. Keep the four
arrays on the closing owners for the owner-slope path. Visit the cells
in increasing global ordinal, retaining a bounded witness interval.
Keep all legacy paths, thresholds and the native checkpoint format.

* Test identical native cell and flux witnesses for an interleaved cut
  spanning multiple intervals, including idle owners. Reject missing,
  stale, reordered, wrong-owner and changed finite rows. Exercise
  synchronized rejection, rollback, clean retry and pending restart.
  Require the same ordered magnetic mean and original 1e-9 field gate.
* Reuse the [operator-cell controls](../operator-cells/README.md).
  Run the 4³ and 8³ irregular periodic mixed windows with owner slopes
  and cap clocks in binary64, code units, γ = 5/3 and unit permeability.
  Compare serial, a two-rank prefix and a two-node four- or eight-rank
  continuation. Use one worker per rank and the last-rank restart
  reader with parent audit. Keep the four-rank rollback fault test.
  Use Slurm PMIx core binding for the continuations on both builds.
* Require byte-exact native serial versus resumed files per build
  and matching scientific payloads and physical tick histories
  across builds. Preserve positivity, geometric conservation 1e-12,
  budget 1e-10 and projection 1e-9. Compare maximum writer rows,
  witness payload, received bytes, slowest rank and peak rank RSS.
  Separate derived array bytes from measured process high-water marks.
  This test does not qualify the still-global geometry catalogue.

## What stays on the owners

The synchronized magnetic halo now follows the union of the gas
stencil and the ordered gas review. The same reviewers pass the
running volume and volume-weighted magnetic sum in global cell
order. Only the final reviewer applies the existing mean check.
Each owner retains B, the raw vector rate, the scalar cleaning rate
and the defect until the native witness is complete.

The [cell transfer](../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/close/cells.rs)
uses at most 32 cell records per interval across all ranks. Every
source sends a sealed envelope, including idle owners. The writer
checks the generation, clock, ordinal and source, then appends the
ten original values per cell to the existing digest. Every rank
votes on its delivery before the next interval. The ordered flux
and final receipt checks still precede publication. A failed
interval discards the partial digest.

The solver still needs the primary geometry, owner directory, fit
keys, temporary halos and local rate commitments. One small stencil
can cover the entire mesh. Explicit field collection, common-clock
fallback and the earlier limiting options retain their usual paths.

## Paired continuations

| Quantity, control → owner slopes with intervals | 4³, four ranks | 8³, eight ranks |
|---|---:|---:|
| Slurm jobs | 7407 → 7443 | 7408 → 7444 |
| Writer B and rate rows at each close | 64 → 12 | 512 → 48 |
| Derived writer array payload (bytes) | 5,120 → 960 | 40,960 → 3,840 |
| Temporary B halo rows on writer | 64 → 64 | 512 → 433 |
| New intervals per close | 2 | 16 |
| Peak sealed cell packets on writer (bytes) | 3,328 | 3,840 |
| Received bytes across ranks | 18,804,928 → 18,814,720 | 309,122,356 → 309,256,532 |
| Slowest rank advance time (s) | 4.558 → 4.664 | 18.652 → 18.628 |
| Peak rank RSS (KiB) | 176,692 → 176,472 | 246,680 → 246,376 |

`CLOSEFIELD` and `WRITERRATES` report live row counts. The ten
binary64 values cost 80 bytes per row across four arrays. This
excludes unused capacity, allocator overhead, halos and transient
packets. `CELLBLOCKS` reports rank, tick, rounds, peak records,
peak sealed packet bytes and incoming remote bytes. Each round
includes a 128-byte envelope per producer and 88 bytes per record
including the ordinal. The fixed digest buffer remains separate.
The extra messages cost 9,792 and 134,176 received bytes across
the four closes. One pair per size cannot establish a speed or
process-memory improvement.

## Validation and replay

Use the [same commands and Slurm placement](../operator-cells/README.md#solver-and-build-checks)
on both builds. The control plan above was staged with job 7402
before the 7403–7408 controls. Jobs 7424 and 7425 checked solver
`898dfad6` with Rust 1.85.1 and Open MPI 5.0.10. Both workspaces
passed formatting and strict release Clippy. All seven focused
tests passed, including a comparison against the native dense
witness with signed zero and interleaved owners. The workspace
passed 1,156 tests with 10 ignored and the MPI suite passed 37.

In 7438 a resealed finite B change in the second interval forced
all four ranks to reject and restore the accepted parent. The
clean retry matched serial. Jobs 7439–7444 reproduced all 16
ticks, including the 32 or 128 pending cells, positivity and the
registered numerical limits. Each resumed file matched its own
serial file byte for byte. Across builds the checked scientific
payload matched for 180,598 and 1,371,094 pending bytes and
11,214 and 86,478 final bytes. Only the build fingerprints and
dependent seals are excluded. This fixture has no independent
magnetic divergence record.

Run `python3 -B benchmarks/m3/owner-witness/verify.py` from the
repository root. The [archive](../../../tests/reference/m3_owner_witness/898dfad655/openmpi.tar.xz)
contains twelve native checkpoints, numeric rank logs and portable
job metadata. The [packer](pack.py) retains the earlier manifest
label `packed` for the revised build. Job 7445 replayed the
comparison in 0.210 s and rejected twelve damaged inventories.

The original fault driver wrote its extra receipt to stdout, where
three previous runners require exactly thirteen records. Commit
`e5a8e490` routes that single line to stderr. Job 7457 repeated the
four-rank faults after checking the revised example's formatting,
Clippy and tests. Job 7458 confirmed the original thirteen stdout
lines byte for byte on every rank, verified the extra stderr receipt
and reproduced the archived data and replay result.
