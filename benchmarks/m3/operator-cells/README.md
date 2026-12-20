# Accepted operator cells

20 December 2026 UTC · [Earlier compact incidence comparison](../accepted-rings/README.md)

The moving operator already owns a shared immutable geometry through
its face view. It also collected every cell's ID, winding, centroid
and volume into a separate vector at every construction, including
on ranks retaining just a subset of incident faces.

The shared operator now reads a cell by its existing global ordinal.
The centroid remains the sum of generator position and centroid offset
in that chart. Check every ID, centroid, volume and the total volume
in the original order. Dense and imported operators retain their
arrays. An explicit contiguous slice request on the shared operator
materializes the array once for that instance.

## Checks fixed before the comparison

* Compare direct and ordered cell reads with the complete operator,
  including winding and periodic lifts. Exercise the contiguous slice
  from two threads and check that another clone stays unmaterialized.
  Keep the empty, selected and complete ring tests and the invalid
  neighbour controls. Exercise rollback, pending restart and reopening.
* Compare the parent integration `a1521101` with this change using
  [the irregular periodic fixture](../incident-clocks/PLAN.md) and
  [the previous owner-slope controls](../accepted-rings/README.md).
  Retain binary64, ideal MHD in code units, γ = 5/3, unit permeability,
  one worker per rank and all original thresholds. Run serial 4³ and
  8³ trajectories and two-rank prefixes. Resume on two nodes at four
  and eight ranks respectively, reading on the last rank with mesh
  audit. Require exact native checkpoint identity with serial within
  each build, identical scientific payloads across builds and identical
  tick histories. Keep the four-rank rollback faults.
* Require zero extra slots in the shared operator on every profiled
  drift and reopening. `OPCELLS` and `OPENCELLS` report rank, tick,
  global cell count, resident projected slots, bytes per slot and
  shared flag. Derive the previous array payload from the global count
  and measured Rust row width. Report whole-process RSS and time
  separately. The original supported geometry, face catalogue,
  selection masks, winding keys and degree counts are still global.
  This comparison covers one duplicated array per operator.

## Solver and build checks

The control combines `4122d133` with the compact incidence work at
`6bef8907`. Slurm job 7299 built this control. Job 7319 formatted
the draft and jobs 7331 and 7332 checked the revised solver
`c4748575` on separate nodes using Rust 1.85.1 and Open MPI 5.0.10.
Both workspaces passed formatting and strict release Clippy. The
five focused tests passed, including compatibility slice reuse,
periodic ring orientation and restart with a pending ledger. The
full release workspace passed 1,155 tests with 10 ignored. The
MPI suite passed 37 tests. The four-rank fault run in 7338 checked
rejection, rollback and a clean retry for damaged or missing slopes.

To reproduce the runs, follow the
[owner-slope commands](../accepted-rings/README.md#reproduction)
at each source. The new
[cell view](../../../crates/moving-mesh/src/three_d/operator_mesh/cells.rs)
shares immutable support and introduces no communication.

The control serial and prefix jobs were 7303–7306. The original
control continuations 7307 and 7308 matched serial. Revised serial
and prefix jobs were 7339–7342. In 7343 Open MPI could not bind
a rank to the cores assigned on the second node. The solver could
not start on that rank and the two dependent jobs were canceled.
For a paired comparison, repeat both builds' continuations with
Slurm binding each rank to a core. Preserve the original executable
and prefix, the last-rank reader and all driver arguments. Replace
the continuation launcher with the following. In Bash, set
`ranks=4` and `side_args=()` for 4³, or `ranks=8` and
`side_args=(8)` for 8³.

```bash
srun --exact --mpi=pmix_v4 --distribution=block:block --cpu-bind=cores \
  --kill-on-bad-exit=1 --ntasks="$ranks" --nodes=2 \
  --ntasks-per-node="$((ranks/2))" --cpus-per-task=1 \
  "$driver" 1 "$@" --restart-reader="$((ranks-1))" --audit-restart \
  irregular mixed prefix end resumed assembly "${side_args[@]}"
```

## Paired continuations

| Quantity, control → shared | 4³, four ranks | 8³, eight ranks |
|---|---:|---:|
| Slurm jobs | 7379 → 7380 | 7381 → 7382 |
| Extra projected rows per operator | 64 → 0 | 512 → 0 |
| Derived projected payload (bytes) | 4,608 → 0 | 36,864 → 0 |
| Peak rank RSS (KiB) | 176,576 → 176,660 | 246,432 → 245,800 |
| Slowest rank advance time (s) | 4.597 → 4.570 | 18.626 → 18.531 |
| Total bytes received in each continuation | 18,804,928 | 309,122,356 |
| Matching pending payload (bytes) | 180,598 | 1,371,094 |
| Matching final payload (bytes) | 11,214 | 86,478 |

Every shared view reported a 72-byte Rust row and zero allocated
projected slots. The 212 observations cover two ticks on each prefix
rank plus 14 ticks and three reopenings on each continuation rank.
The control always collected all global rows, so its payload is the
global count times the measured row width. This calculation excludes
fixed struct fields, allocator overhead and shared source geometry.
Process RSS moved in opposite directions. A single pair of runs at
each size cannot establish a memory high-water or timing improvement.

All resumed files matched their respective serial checkpoint byte
for byte. The cross-build [checkpoint comparison](../../m4/moving-bins/owners/scaling/compact/compare_checkpoints.py)
verified the seals and executable digests and compared the payloads
apart from build fingerprints and dependent seals. The 32 and 128
pending cells, all tick histories and owner traffic agreed. Positivity
and the geometric conservation, budget and projection limits of
10⁻¹², 10⁻¹⁰ and 10⁻⁹ passed. This fixture has no independent
magnetic divergence measurement.

Run `python3 -B benchmarks/m3/operator-cells/verify.py` from the
repository root. The [archive](../../../tests/reference/m3_operator_cells/c474857581/openmpi.tar.xz)
retains twelve native checkpoints, rank logs and portable job metadata.
The [packer](pack.py) extends the previous numeric record selection.
Its manifest calls the revised build `packed`. Job 7383 replayed the
archive in 0.206 s and separately rejected twelve altered inventories
with missing, reordered or materialized rows.
