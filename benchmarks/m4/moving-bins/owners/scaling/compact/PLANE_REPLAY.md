# Recovering periodic face planes from the drift path

On the irregular 4³ gas trajectory the optional `--replay-planes` route
reduced received application data by **6.75%** relative to
[incident polygon closure](INCIDENT_CLOSE.md). Both routes produced the
same checkpoints. Neither timing placement shows a clear speedup.
The common cell state, face measurements and projection are still
replicated. This leaves M3 open.

## What changes

Use `enable_plane_replay()` on the partitioned Lloyd path. Each
[plane publisher](../../../../../../crates/moving-mesh/src/three_d/oracle/certified/publish.rs)
omits the unit normal and periodic chart translation, six binary64 words
per face. Ranks reconstruct the same separation from the drifted
generator positions and transmitted periodic image. They use the serial
normalization and translation rules. Incident owners check the exact
bits of the reconstructed planes against their geometry. All ranks
bind the reconstructed planes to the ordered tile digest. Summaries
at synchronization use the same [distributed review](CLIP_REVIEW.md)
as intermediate advances. The previous packet format remains available.

The receiver still needs both generators. The face areas, centroids,
distances and surface tensors are transmitted. No divergence stencil,
flux, timestep or native restart format changes. The prescribed motion
controls keep the previous route.

## Matched timings

The prior route already retains only incident polygon vertices.
The controls use owner rollback, single-writer Lloyd flux verification
and exactly the same executable as the trial. Each job ran four pairs
on eight unshared nnewl2 cores with four MPI ranks and two Rayon workers
per rank. The trial ran second, first, first and second. Times are the
medians of the four slowest-rank times. RSS is the largest rank peak
in KiB across the four runs.

| Slurm job | Nodes | Prior seconds | Replay seconds | Prior RSS | Replay RSS |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5413 | 1 | 12.493 | 12.437 | 187,164 | 187,384 |
| 5458 | 2 | 12.239 | 12.256 | 192,380 | 191,820 |

Each placement received 18,401,812 application bytes with replay,
down from 19,733,480. Of the 1,331,668 bytes saved, 1,237,248 came
from the planes and 94,420 from the four synchronized reviews. The
counters exclude agreement collectives and transport overhead. The
same 537 faces appeared at all 16 advances. Each face has one producer
and three other ranks. The [counter replay](plane_rows.py) checks the
deliveries on every rank and accounts for the deliberate rejected
prefix in the three- and eight-rank runs.

| Rank | Produced per advance | Imported per advance | Plane bytes saved | Review bytes saved | Total saved |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 142 | 395 | 303,360 | 32,428 | 335,788 |
| 1 | 69 | 468 | 359,424 | 32,748 | 392,172 |
| 2 | 148 | 389 | 298,752 | 29,660 | 328,412 |
| 3 | 178 | 359 | 275,712 | −416 | 275,296 |

The overall cost is still 233,472 bytes above the earlier
[flux collector](LLOYD_CLOSE.md) without incident closure.
The next comparison should reduce synchronized state replication
and check the same histories before increasing the rank count.

## Verification

The [archive](../../../../../../tests/reference/m3_plane_replay/6e3477bded) compares
`6e3477bdedc40d8e65938f968203d60a83e76940` against
`c787ef61ed075c1929426c3642e9ba334d4a3b05`. The first build at
`5f038a3404` failed to compile because the thin-triangle integration
still needed the dominant axis. The corrected build passed 219
vector-potential tests and 167 mesh tests on job 5411. The periodic
test covers multiple wraps and self-pairs. The checks reject bit
changes and incompatible packet formats.

REANA passed formatting, lint, 1,031 workspace tests and three MPI
tests with 10 release-scale tests skipped. All 17 MPICH cases matched
the prior physical histories and four distinct checkpoint payloads.
The 16³ eight-rank control was queued at 16 GiB. The verified repeat
used 8 GiB with identical input files. The two-rank prefix resumed on
four ranks. The three- and eight-rank tests moved 16 and 40 cells
respectively. Both Open MPI placements matched all 11,214 comparable
bytes of the previous native gas checkpoint.

Job 5412 stopped in the CPU allocation parser before launching MPI.
Job 5414 used the corrected parser with the same executable and moved
20 cells. All four ranks rejected a bad checksum and stale generation
at the opening, then reopened successfully. At closure they rejected
a bad checksum, missing block, incorrect owner, stale generation,
stale receipt and inconsistent witness. Rollback and retry succeeded.
Job 5460 passed 373 tests across 37 offline suites.

## Reproduction

From the repository root with Python 3.12 and an MPI-enabled Rust
toolchain, use a fresh output directory and bind two cores per rank
for the timing runs. Use the same binary for both paths.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_plane_replay.py -v
export CARGO_TARGET_DIR="$PWD/target/m3-plane-replay"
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
run_gas "$result/prior.bin"
run_gas "$result/trial.bin" --replay-planes
cmp "$result/prior.bin" "$result/trial.bin"
mpiexec -n 4 "$bin/moving-face-faults" direct incident-close
```
