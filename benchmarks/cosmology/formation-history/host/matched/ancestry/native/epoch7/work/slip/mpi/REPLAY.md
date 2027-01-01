# Replaying the partition and aperture checks

Use [the recorded hashes and workflow versions](evidence/receipts.json).
The first build failed a formatting check. The corrected build passed
formatting, Clippy, all four MPI workspace tests and release linking.
The MPI example is in `apps/openmhd-mpi/examples/transport-work-mpi.rs`.
Use the recorded build revision with Rust 1.101.0 and MPICH 5.0.3.
Keep all builds, executions and reductions on REANA.

1. In the MPI workspace build with
   `cargo build --release --locked --offline --example transport-work-mpi`.
   Use the verified build output or supply a fresh build record with
   the source revision, command statuses, MPICH wheel and both binary
   digests as consumed by [check.py](check.py). Preserve the original
   reports when repeating with a new binary.
2. Stage one job per grid under the [registered resources](PROTOCOL.md).
   Include `check.py`, `reana/m3/mpi_runtime.py` as `mpi_runtime.py`,
   `build.json`, `solver.gz`, the corresponding
   [prior measurement](../evidence/) as `step.json`, and the matching
   original z = 1.5 files `donor/box/restart.bin` and
   `donor/box/restart.bin.ids`. See the [earlier replay](../REPLAY.md)
   for checkpoint provenance. Run `python3 -Bu check.py 32` or
   `python3 -Bu check.py 64`. Keep the job's `result.json`, logs and
   rank files. Require a verified digest and a passing comparison.
3. For each passing grid, stage a separate one-CPU job with NumPy,
   SciPy and one thread per library. Use the same opening restart as
   `state.bin`, the comparison result as `mpi.json`, its
   `ranks-1/work-0.bin` as `work.bin` and the matching
   [radial-native record](../../../evidence/) as `profiles.json`.
   Run `python3 -Bu apertures.py 32` or `python3 -Bu apertures.py 64`.
   Compare the resulting records with the corresponding saved
   [aperture reports](evidence/). Process timings may vary.

The repository keeps the small measurements and hashes. Repeating
the jobs requires the original checkpoints and build artifacts or
regeneration of their inputs.

For the [tail measurement](TAIL.md), reuse each aperture job's
four inputs and `apertures.py`. Include its checked result under
`profile.json` and [tail.py](tail.py). Use a new job per grid
with the same resource limits and run `python3 -Bu tail.py 32`
or `python3 -Bu tail.py 64`. Verify inputs and output against
[the tail receipts](evidence/tail-receipts.json).

## Workspace regression checks

The [1 January 2027 receipts](evidence/workspace.json) cover both
Cargo workspaces on REANA. The root at `5f3448e26` passed 2,104 tests
with zero failures and 114 ignored across 135 harness summaries.
The separate MPI workspace at `9c1006a42` passed four tests with
zero failures and none ignored. Between the two builds the only
Rust or manifest changes were the MPI examples. Both used
`cargo test --workspace --locked --offline --no-fail-fast`. The
root run used test optimization level one with debug assertions
and overflow checks enabled. The [root preflight](../evidence/receipts.json)
and MPI build record the formatting and Clippy invocations separately.
The original serial cooling total comparison is a separate
[scientific result](../../../../../../../../../cooling-tables/coupled/fuel/ROUNDING.md).
