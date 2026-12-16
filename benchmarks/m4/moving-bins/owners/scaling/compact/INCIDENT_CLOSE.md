# Retaining incident polygons at synchronization

On the irregular 4³ Lloyd gas test, the optional `--incident-close` path
kept **809 exact polygon copies across four ranks**, down from 2,148.
All native checkpoints matched. The path received **8.61% more data**
and showed no consistent speedup across the two placements. Keep it
opt-in. M3 remains open.

## Ownership through a window boundary

Use `enable_incident_close()` in the partitioned gas session with local
rollback. This builds on the [single-writer flux path](LLOYD_CLOSE.md).
At the end of each mixed window, a rank retains the exact vertices of
faces incident on at least one of its cells. A face between two ranks
has two copies. All 537 face moments are still available on each rank
for the common field. The global cells, topology and projection remain
replicated. The polygon count alone cannot predict peak memory.

At the next opening, the old owners [differentiate the retained faces](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/opening.rs)
with the new Lloyd velocities. They publish cell rates against the
old partition at tick zero. If the Peano–Hilbert cut changes, the
[opening transfer](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/history.rs)
moves the exact supports and swept-volume history to the new owners
before the next advance. The one-writer witness, global face order,
checkpoint format and serial reference are unchanged. A return to a
common Heun step rebuilds full support with the selected velocities.
Prescribed motion keeps its previous path.

## Four-rank comparison

Both paths use owner rollback and single-writer flux verification.
Each 16-tick trajectory has four closes at ticks 4, 8, 12 and 16 and
three subsequent openings. The rank partition is stable in the timing
case. The comparison uses the same executable for both paths.

| Rank | Prior copies at close | Incident copies | Extra received bytes at closes | Extra received bytes at openings |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 537 | 165 | 318,068 | 47,604 |
| 1 | 537 | 166 | 360,072 | 68,124 |
| 2 | 537 | 196 | 309,820 | 79,656 |
| 3 | 537 | 282 | 288,196 | 93,600 |
| All | 2,148 | 809 | 1,276,156 | 288,984 |

Received application bytes rose from 18,168,340 to 19,733,480. The
[replay](incident_clocks.py) checks the charged bytes against the
per-advance counters. The remaining advances and checkpoint traffic
are unchanged. These counters exclude agreement collectives and transport
overhead. The separate REANA control also changes rollback and flux
collection, so its total is a different baseline.

### Open MPI timings on nnewl2

Each job used four MPI ranks with two Rayon workers per rank on eight
unshared cores. The prior route ran first in pairs 1 and 4, second in
pairs 2 and 3. Times are medians of four slowest-rank measurements.
Peak RSS is the largest rank value in KiB over those repeats.

| Job | Nodes | Prior seconds | Incident seconds | Prior peak RSS | Incident peak RSS |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5396 | 1 | 12.159 | 12.210 | 187,972 | 187,076 |
| 5398 | 2 | 12.198 | 12.196 | 193,172 | 191,520 |

The next communication target is the synchronized exchange, which
accounts for 81.5% of the added bytes. Test sharing the already
verified face measurements there before expanding the timing ladder.
The present runs cannot establish production scaling.

## Validation

The [archive](../../../../../../tests/reference/m3_incident_close/c787ef61ed)
compares `c787ef61ed075c1929426c3642e9ba334d4a3b05` with
`a2de5f6873f086120bbe1fcfbbc3e5676265d008`. Job 5393 passed 219
vector-potential and 166 mesh tests, including the return to a common
clock. REANA passed formatting, Clippy, 1,030 workspace tests and
three MPI tests with 10 release-scale tests skipped. All 17 MPICH
cases reproduced the prior physical histories and four distinct
checkpoint payloads. The prescribed 8³ and 16³ wave controls retained
their divergence records. The irregular run resumed a two-rank pending
image on four ranks. Three and eight ranks transferred 16 and 40 cells
respectively at each later opening. Each matched Open MPI pair also
agreed on all 11,214 comparable checkpoint bytes with the earlier build
after verifying the different build fingerprints and seals.

The separate [MPI fault test](../../../../../../apps/openmhd-mpi/examples/moving-face-faults.rs)
at `596ee91d0eb4d3bbf24858f1be5d02306f6976d7` changed only the test driver.
Job 5394 forced 20 cells to change owners. All four ranks rejected a bad
checksum and a stale generation at the opening. The same compact parent
then reopened successfully. At the close, six injections tested a bad
checksum, missing block, wrong owner, stale generation, stale receipt
and a different witness with a valid seal. All four ranks rejected each
delivery, restored the accepted parent and cleared pending work.
Reloading the pending image and retrying matched serial.
Job 5399 passed 356 offline tests in 36 suites.

Jobs 5391 and 5392 failed to compile earlier revisions. Job 5395
completed one pair before a Python log filter failed. Its repaired
replay matched, and its timing is excluded. Both reported jobs ran
the corrected collector for all four pairs.

## Reproduction

From the repository root with Python 3.12 and an MPI-enabled Rust
toolchain, use a fresh output directory and bind two cores per rank
for the timing runs. Use the same binary for both paths.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_incident_close.py -v
export CARGO_TARGET_DIR="$PWD/target/m3-incident-close"
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked \
    --features large-geometry-budget --example moving-owners-mpi --example moving-face-faults
bin="$CARGO_TARGET_DIR/release/examples"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
run_gas() {
    output=$1
    shift
    mpiexec -n 4 "$bin/moving-owners-mpi" 2 --peers --sync-rows --compact-lloyd \
        --owner-proofs --local-lloyd --local-sweeps --incident-supports --owner-columns \
        --owner-lloyd --split-mean --split-gas --owner-rollback --lloyd-close "$@" \
        irregular mixed new end "$output" assembly
}
result=$(mktemp -d)
run_gas "$result/prior.bin"
run_gas "$result/trial.bin" --incident-close
cmp "$result/prior.bin" "$result/trial.bin"
mpiexec -n 4 "$bin/moving-face-faults" direct incident-close
```
