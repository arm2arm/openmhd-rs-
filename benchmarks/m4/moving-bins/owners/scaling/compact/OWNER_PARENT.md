# Gas records between synchronized Lloyd windows

The optional `--owner-parent` path keeps the accepted gas and magnetic
evolution records on the ranks that closed the window. In the 4³ gas
control this reduced retained copies of cell state across four MPI ranks from
256 to 64. The largest share was 24 cells. Total receive volume increased
by 0.45% and the timing ranges overlapped. This is a storage result for
one small case. M3 remains open.

## Storage and reopening

At a mixed-clock endpoint the closing owners seal the same native rows
used for rollback. The solver drops the dense conserved and
vector-potential arrays, old velocities, operators, rates and auxiliary
grid. It retains a CFL limit, the geometry with incident polygons, the
magnetic field for diagnostics, the owner map, parameters and a digest
per producer. The caller can inspect `closed_field()` and
`accepted_storage()` or request a checkpoint on one writer.
The storage counters cover sealed records only.

The next opening exchanges the five conserved quantities, three
vector-potential components and cleaning scalar per cell. Hashes
computed at closure bind each ordered payload to its producer and the
native parent. Even ranks with no cells contribute a header. A bad
opening leaves the sealed parent available for retry. Once a mixed
window starts, those records remain on the closing ranks for rollback.
Active clocks can migrate separately. A common Heun step returns to
the dense representation. Defaults and native restart format are
unchanged.

The [fixture](../../../../../../crates/mhd-vector-pot/examples/moving_bins/fixture.rs)
uses a periodic unit cube, binary64 code units, an ideal gas with
γ = 5/3 and a mean field of (0.125, −0.0625, 0.25). The irregular mesh
uses one predictive Lloyd iteration with a correction capped at 0.1
times the sound speed. Four mixed windows give 16 ticks. The measured
path keeps the same 537 faces. The prescribed 8³ and 16³ wave controls
exercise the original path.

## What was measured

Both routes use [periodic plane replay](PLANE_REPLAY.md). The trial adds
only owner storage. Each nnewl2 job ran four pairs with four MPI ranks
and two Rayon workers per rank on eight unshared cores. The trial ran
second, first, first and second. Times are medians of the slowest rank
per run. Peak RSS is the largest rank high-water mark across four runs.

| Nodes | Job | Prior seconds | Owner seconds | Prior peak KiB | Owner peak KiB |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 5484 | 12.476 | 12.410 | 187,824 | 186,448 |
| 2 | 5485 | 12.504 | 12.452 | 192,380 | 189,992 |

Every pair produced byte-identical native checkpoints. All 11,214
comparable bytes of the earlier gas checkpoint matched across builds.
Elapsed differences under 1% on this fixture do not establish a speedup
or large-mesh scaling.

Ranks held 12, 12, 16 and 24 records. A sealed block uses 120 bytes
plus 176 per row. New receives came from three transient openings
(44,100 bytes) and four explicit common-clock writes (38,432 bytes).
The measured total rose from 18,401,812 to 18,484,344 application
bytes. Counts exclude agreement collectives and network overhead.
The current solver still assembles the global gas state temporarily
at closure and reopening. The common geometry catalogue, face
measurements and diagnostic magnetic field remain replicated.

## Verification

The [archive](../../../../../../tests/reference/m3_owner_parent/7dc8dd4a92) compares
`7dc8dd4a921701c14c805d7e2289d0e93b7f2d8c` with
`6e3477bdedc40d8e65938f968203d60a83e76940`.
Job 5478 passed 221 vector-potential and 167 mesh tests on nnewl2.
On REANA, formatting and lint passed, 1,033 workspace tests and
three MPI tests passed, and 10 release-scale tests were skipped.
The 17 MPICH cases matched physical histories and four distinct
checkpoint payloads, including a two-rank prefix resumed on four ranks.

The first accounting check assumed a single ownership map. In the
three-rank case, the next window opened with 21, 22 and 21 cells
while the preceding window closed with 16, 16 and 32. The eight-rank
case also changed ownership. The [validator](owner_parent.py) checks
both maps, the rollback blocks, the actual migration counts and
the extra native output after each forced migration. The initial
archive replay in job 5536 omitted the post-migration output from
the total. Including the three changed writer deliveries accounted
for 2,640 and 1,056 bytes respectively on rank zero. The same
receipts and solver were used for the corrected checks.

Job 5479 transferred 20 cells to new owners. All four ranks rejected a modified state
row, swapped producers, a damaged synchronized packet and a stale
generation. They also recovered from six damaged closing deliveries.
The final checkpoint matched serial after retry.
Job 5537 passed all 384 checks in 38 suites, including the original
plane archive and negative tests for missing transfers and output charges.

## Reproduction

From the repository root with Python 3.12 and an MPI-enabled Rust
toolchain, use a fresh output directory and bind two cores per rank
for the timing runs. Use the same binary for both paths.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_owner_parent.py -v
export CARGO_TARGET_DIR="$PWD/target/m3-owner-parent"
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked \
    --features large-geometry-budget --example moving-owners-mpi --example moving-face-faults
bin="$CARGO_TARGET_DIR/release/examples"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
run_gas() {
    output=$1
    shift
    mpiexec -n 4 "$bin/moving-owners-mpi" 2 --peers --sync-rows --compact-lloyd \
        --owner-proofs --local-lloyd --local-sweeps --incident-supports --owner-columns \
        --owner-lloyd --split-mean --split-gas --owner-rollback --lloyd-close --incident-close "$@" \
        irregular mixed new end "$output" assembly
}
result=$(mktemp -d)
run_gas "$result/prior.bin" --replay-planes
run_gas "$result/trial.bin" --replay-planes --owner-parent
cmp "$result/prior.bin" "$result/trial.bin"
mpiexec -n 4 "$bin/moving-face-faults" direct incident-close
```
