# Fluxes at synchronization on a Lloyd mesh

The four-rank moving gas test received **1.87% fewer application bytes**
over 16 ticks when only rank zero assembled the final fluxes. The two
paths produced byte-identical native checkpoints. The writer still needs
space for every face. The synchronized field, gas state and geometry
still occupy space on all ranks. M3 remains open.

## Why this works

The next Lloyd window recomputes the mesh velocities and stages the
fluxes again. At the end of the current window the previous fluxes are
needed to reproduce the native restart witness. The optional
[`--lloyd-close` route](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/close.rs)
sends each face once, from its canonical left owner to rank zero.
The writer checks the generation, rank, face order, coverage and
finiteness, forms the usual ordered witness and discards the rows.
Every rank verifies the receipt and agrees on the same witness before
acceptance. The generation binds the clock, owner map and checkpoint
state before inserting flux rows. The conservative updates, solver
stencil, Peano–Hilbert cut and on-disk format are unchanged.

`enable_lloyd_close()` needs partitioned gas and owner rollback.
It selects topological fluid or plane Lloyd motion. Prescribed motion
reuses fluxes, so the call returns false and keeps the original path.
After a compact close, `resident_parent()` returns `None`.
Use `closed_field()` for the common time, geometry and magnetic field.
An explicit restart reconstructs the full parent and checks its witness.

## Verifying delivery against the original fluxes

The writer now compares the received fluxes with the producer copies
before constructing the restart witness. The packet checksum alone
accepts a finite value changed before the checksum is recomputed.
The unit control reproduces that case on a three-rank partition with
one empty rank. The previous decoder accepts the altered block and the
new collective check rejects it. This is a fault-injection control.
No corruption was observed in the earlier unmodified trajectories.

Each rank hashes its original sealed block, including its rank, clock
and ownership generation. The writer subtracts the hashes of all the
blocks it validated, including its own. The collective that decides
whether decoding succeeded now sums 17 signed integers. One counts
errors and sixteen carry the 16-bit words of the SHA-256 differences.
The absolute column sums are bounded by twice the MPI rank count times
65,535 and fit in a signed 64-bit integer. Any nonzero result rejects
the step on all ranks. The check detects accidental disagreement and
assumes trusted participants. It leaves the on-disk format unchanged.

In the [four-rank fault run](../../../../../../tests/reference/m3_flux_delivery/f4fd13b942/)
the writer changed a low mantissa bit in a received flux and recomputed
the seal. Every rank rejected the step, recovered the previous parent
and matched serial after a clean retry. The [archive replay](test_close_flux_delivery.py)
checks all 14 unmodified trajectories against the [previous build](OWNER_CLOSE_TENSORS.md),
including the two-to-four rank restart with 32 pending cells.
The application byte counters are unchanged. They exclude the agreement
and reduction collectives, whose implementations differ.

Run `python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_close_flux_delivery.py -v`
at the repository root. The [case script](../../../../../../tests/reference/m3_flux_delivery/f4fd13b942/tensor_case.py.txt)
records the MPI layouts, thread settings and fault driver arguments.
The writer still assembles the global face list. Distribution of
that list remains part of M3.

## Measured communication

The irregular 4³ gas fixture uses individual timesteps and four
synchronizations at ticks 4, 8, 12 and 16. The four ranks own
142, 69, 148 and 178 of the 537 faces at each synchronization. The
writer receives 395 rows of 72 bytes and three 120-byte envelopes,
or 28,800 bytes per close. The [counter replay](lloyd_rows.py)
includes two length words per peer and one 161-byte framed receipt
per non-writer. The writer computes one extra receipt per close.

| Rank | Previous bytes | New bytes | Difference |
| ---: | ---: | ---: | ---: |
| 0 | 4,758,832 | 4,760,464 | +1,632 |
| 1 | 4,462,796 | 4,328,848 | −133,948 |
| 2 | 4,284,136 | 4,172,940 | −111,196 |
| 3 | 5,008,644 | 4,906,088 | −102,556 |
| All | 18,514,408 | 18,168,340 | −346,068 |

These are received application bytes from the MPI counters. Agreement
collectives and transport overhead are excluded. Both runs enabled
owner rollback. The separate REANA control without owner rollback
received 18,416,008 bytes, so it measures the combined effect of two
changes.

## Timings on nnewl2

Each Open MPI job ran four pairs on fixed cores with four MPI ranks
and two Rayon workers each. The same executable ran the prior path
first in pairs one and four, second in pairs two and three. The table
gives the median of the four slowest-rank times for each path and
the largest rank RSS in KiB over those repeats.

| Job | Nodes | Previous s | New s | Difference | Previous KiB | New KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 5378 | 1 | 12.0038 | 12.0657 | +0.52% | 187912 | 187948 |
| 5379 | 2 | 12.3140 | 12.3993 | +0.69% | 192396 | 193028 |

The median changes are under 2% on this small problem. The worker count stayed fixed. Strong and weak scaling
on the integrated solver require separate measurements.

## Evidence and recovery

The [archive](../../../../../../tests/reference/m3_lloyd_close/a2de5f6873)
uses `a2de5f6873f086120bbe1fcfbbc3e5676265d008` and compares with the
[ordered cell checks](CLIP_REVIEW.md) at
`81faf86739066d9d326e4088c7e736bd5ed3f7e2`. Slurm job 5376 passed
218 vector-potential tests and 166 mesh tests. REANA passed formatting,
Clippy, 1,029 workspace tests and three MPI tests. Ten release-scale
tests were skipped. The 17 MPICH cases reproduced the prior histories,
divergence records and four distinct checkpoint payloads. These include
a two-rank prefix resumed on four ranks, three- and eight-rank rollback
and 8³ and 16³ prescribed-wave controls. Every Open MPI pair also
matched the previous executable on all 11,214 comparable checkpoint
bytes after checking the build fingerprints and seals.

Job 5377 used the additional fault test at
`cbfa5ec5a4bdf0b866e2e5f70987e0f590d50bee`. It changed one delivery
at a time after a successful compact close and migration of pending
work. The six cases covered checksum damage, a missing block, a wrong
owner, a stale generation, a stale receipt and a different witness
with a valid seal. All four ranks rejected each damaged attempt,
restored the exact accepted checkpoint and cleared pending work.
Reloading the pending image and advancing without a fault matched
serial. Job 5380 passed 342 offline tests across 35 suites.

Two earlier attempts are excluded. Job 5353 failed to compile a
test fixture that lacked reductions. Job 5374 exposed a name collision
with an existing diagnostic. The rerun uses `LLOYDFLUX` for face counts.

## Reproduction

From the repository root with Python 3.12 and an MPI-enabled Rust
toolchain, use a fresh output directory and bind two cores per rank
for the timing runs. Use the same binary for both paths.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_lloyd_close.py -v
export CARGO_TARGET_DIR="$PWD/target/m3-lloyd-close"
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked \
    --features large-geometry-budget --example moving-owners-mpi --example moving-face-faults
bin="$CARGO_TARGET_DIR/release/examples"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
run_gas() {
    output=$1
    shift
    mpiexec -n 4 "$bin/moving-owners-mpi" 2 --peers --sync-rows --compact-lloyd \
        --owner-proofs --local-lloyd --local-sweeps --incident-supports --owner-columns \
        --owner-lloyd --split-mean --split-gas --owner-rollback "$@" \
        irregular mixed new end "$output" assembly
}
result=$(mktemp -d)
run_gas "$result/prior.bin"
run_gas "$result/trial.bin" --lloyd-close
cmp "$result/prior.bin" "$result/trial.bin"
mpiexec -n 4 "$bin/moving-face-faults" direct lloyd-close
```
