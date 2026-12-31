# Can an MPI source run append to these histories?

The divided `stars-zero-uv` driver checks the output folder before opening
any file for append. A source step can finish writing its rows before the
driver publishes `restart.bin`. Continuing such a folder without checking it
would duplicate rows. A failed preflight reports `invalid MPI source history`
and leaves the files in place. Restore the complete matching set of histories
and checkpoint from the same boundary before continuing.

## Results on 30 December 2026

**All 19 final REANA workflows passed** on `00dab74a5`. The two-rank
wind and thermal joint-clock seeds each had 4,096 stars at a = 0.0101.
The three-rank continuations each reached 8,192 stars at a = 0.010101.
The shared-clock test continued the separate 4³ thermal fixture.

| Controls | Checks | Result |
| --- | ---: | --- |
| Wind and thermal joint clocks, 2 → 3 ranks, and thermal shared clock, 2 → 1 | 3 | Checkpoints, epoch snapshots, birth shards and all enabled per-step tables match the original continuations byte for byte. Box history retains its prefix and sample count. |
| Sparse box history, 2 → 1, and all old shards, 3 → 1 | 2 | Restarting at the saved endpoint retained every file. |
| Extra source, hole, wind or box step, altered same-step wind reserve, missing sink table or damaged header | 7 | Every solver exited 1 with a history diagnostic and unchanged files. |
| Missing shard, stale retired shard, truncated birth, cross-shard duplicate or changed parent | 5 | Every solver exited 1 with unchanged files. Rank 1 reported the changed parent and the truncated row. |
| Unexpected serial births or old histories without a checkpoint | 2 | Both refused before append and retained all files. |

The binary SHA-256 was
`5cd4a41a0e9f68054e5528378ecba1c0df039610ec9ac36cb96897370833a543`.
The two interrupted input uploads for `duplicate3` and `balance3` resumed
on their original workflow IDs. Each final receipt records the requested
rank count in CPUs, one worker per rank and 4 GiB. With the threaded
libraries limited to one worker, the shell reported `nproc = 1` and
`cpu.max = max 100000`. The successful multi-rank runs reported distinct
process IDs for all ranks. These checks do not measure scaling.

## What is checked

- New divided runs reject existing source histories, box histories and birth
  shards. On restart, rank zero checks the expected global files, headers,
  consecutive step numbers, increasing scale factors and alignment of source,
  wind and sink epochs. It reconstructs the last rows with the same writer
  and restored budgets. Gas mass and metals use the same ordered owner sum
  as a normal step. Every enabled table must end exactly at the checkpoint.
- `history.tsv` contains sparse samples of the box with the scale factor
  rounded to six places. The initial row and increasing sample steps are
  required. A timed stop can save a checkpoint after the last sample.
- Every earlier `births-rank-NNNNNN.tsv` is read once, including shards from
  retired ranks. Each reader handles a disjoint subset. In batches of up to
  1,024 rows per reader it sends the stable ordinal, parent, step, birth epoch
  and time, mass, metals and thermal transfer to the current stellar owner.
  That owner compares the immutable fields with its restored stars. One bit
  per local star detects duplicate and missing entries. No process assembles
  the global catalogue. Input lines are capped at 16 KiB.

This preflight assumes a shared directory and one job writing it. It cannot
reconstruct all intermediate source values, birth phase coordinates after
orbital evolution, or old box diagnostics. It checks their numerical fields
for finite values. Earlier empty tail shards leave no birth records to
reconcile. Histories and checkpoints still publish independently. This
change does not alter the checkpoint formats or the undivided driver.

## First attempt

Eighteen of the 19 REANA workflows passed on `ef006c8c5`.
In `om26-ra30ef006c8c5w3-parent3.1`, the solver exited 1 after a change
to the parent of a star on rank 1. All seven files retained their original
SHA-256 digests. The captured output ended during the MPI profiling report
without the required diagnostic, so the control failed. The
[first receipts](first-attempt.json) retain the original output digest
and a second digest for the failed log with private paths removed.
The interrupted upload for `stale1` resumed on its original workflow ID.

At `00dab74a5` the ranks choose one failing rank to report the cause.
All ranks wait for it before returning to the profiler. The follow-up
used all 19 original fixtures, including the same changed-parent case.

## Replay

The [protocol](PROTOCOL.md) was committed at `97fdf3711` before the runs.
The final driver and [case launcher](case.py) are at `00dab74a5`. For a read-only
comparison of [receipts](receipts.json) with the archived input and reference
files, run from the repository root

```sh
python3 -B benchmarks/cosmology/resume-audit/verify.py
```

If the wind archives are in a different checkout, pass
`--wind /path/to/benchmarks/cosmology/wind-mpi/evidence`.

For each independent case stage `case.py`, the Linux `cosmic-box-mpi`
executable as `solver`, the MPI runtime archive as `mpi.tar`, and the two
archives selected by `case.fixture(key)` as `initial.xz` and `reference.xz`.
Paths returned by that function are relative to `benchmarks/cosmology`.
The [wind](../wind-mpi/), [joint-clock](../particle-blocks/driver/evidence)
and [shared-clock](../source-driver-mpi/evidence) archives contain restart
files and all tables. The launcher alters only its private input copies.
Use one REANA job per case, one CPU per MPI rank, 4 GiB per job and set
`RAYON_NUM_THREADS`, `OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS` and
`MKL_NUM_THREADS` to 1. The invocation in each job is

```sh
timeout 420 python3 -B case.py "$key"
```

The Linux build used Rust 1.101.0, x86-64 GNU/Linux and MPICH 5.0.3.
The locked Cargo command with the cross-linker configured was

```sh
CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 \
cargo build --release --locked --offline --target x86_64-unknown-linux-gnu \
  --manifest-path apps/openmhd-mpi/Cargo.toml --example cosmic-box-mpi
```
