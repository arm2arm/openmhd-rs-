# Stellar magnetic output under a time limit

31 December 2026 UTC. The weak-field measurements use the earlier
executable identified in their own receipts. This regression checks
subsequent output changes separately. Do not mix their executables.

Before the change an expired time allowance on the very last step
could leave a restart without the final gas and magnetic samples.
Repeat a small manufactured source case with two outer endpoints
and zero hours per invocation. Force a stop after the first step,
then restore the accepted history on three ranks after a two-rank
write. Require all ranks to report a stop the first time and completion
the second. The last restart must equal the final gas checkpoint.
Require all 64 nonzero field samples, three 26-column history rows,
a single entry for each source interval and an exact match to the
uninterrupted field, source table and final gas checkpoint on three
ranks. Ignore history wall time. Use 4 CPUs and 6 GiB per independent
MPICH job with one worker per rank.

Repeat the [dense cases](MPI.md) against the original physical
measurements and run the changed stellar and divided field suites.
The driver must complete collective field diagnostics before rank zero
can fail to write a history row. The stellar driver must reject
diagnostic holes instead of reporting their zero placeholders as
physical fields. Retain the gas-only reporting convention.

## Result on REANA

The [reduction](output/comparison.json) on
`9182f95d8adf5b3d4158c1ac189105e22e6c2820` found **no change to
any of the 19 physical records** from the original release, including
the rejected configurations. All eleven internal comparisons remained
exact. Both builds passed formatting, Clippy and test compilation.
All 20 stellar and 14 divided-field Rust tests passed. The [receipts](output/controls.json)
include both timed and uninterrupted MPICH controls.

With zero hours, both ranks stopped after the first interval. All
three ranks on resumption reported completion at the final epoch and
saved both samples. The reconstructed magnetic file, complete final
checkpoint, source table and non-timing columns of the three history
rows were identical to the uninterrupted three-rank run. The two
jobs have different wall times. The original measurement script at
`08ec32263` removed the retry counter instead of the elapsed seconds.
The archived evidence includes each original history. The [replay](output.py)
checks that extraction and compares only after restoring the retry
counter and removing column 13. No trajectories were repeated for
this correction.

On output, the driver now derives the magnetic diagnostics and
mass weighting from one set of samples. If the quadratic field
diagnostic supplies a zero placeholder for an unresolved cell, the
stellar driver stops with an error. This prevents a false zero in
the history. The placeholder test supplies a failure count explicitly.
It does not demonstrate a mesh that reaches the fallback. The MPI
write order fix is covered by code inspection and the existing
failed-checkpoint regression. No storage device was filled to force
a physical write failure.

Run `python3 -B output.py` in this directory on REANA for the archive
and transcript replay. The [receipt](output/receipt.json) binds the
comparison to both versions. Preserve the original thermal results
at their recorded executable revision.

## Workspace tests on 1 January 2027

Both default workspace suites passed in separate REANA workflows.
The [receipts](output/workspace.json) bind the build inputs, Rust
version, test settings, workflow IDs and log hashes to the source
used for the output regression, `9182f95d8`. The Rust files, manifests
and lockfiles were unchanged by the subsequent report and upstream
merges. The earlier redshift-four integrations retain their original
solver revision.

| Workspace | Passed | Failed | Ignored | Filtered out |
|---|---:|---:|---:|---:|
| Repository root | 2,102 | 0 | 114 | 0 |
| `apps/openmhd-mpi` | 4 | 0 | 0 | 0 |

Neither Cargo invocation emitted warnings. Ignored studies were
excluded by the default Rust harness. The four MPI workspace tests
exercise local transport and peer logic. The separate MPICH
experiments supply the evidence for changes of rank count.

Use the same locked sources and vendored dependencies, Rust 1.101.0,
four CPUs and 16 GiB on each Linux worker. Run the following in
each workspace, with the MPICH development environment available in
the MPI job.

```sh
export CARGO_BUILD_JOBS=4 CARGO_INCREMENTAL=0
export CARGO_PROFILE_TEST_OPT_LEVEL=1 CARGO_PROFILE_TEST_INCREMENTAL=false
export CARGO_PROFILE_TEST_DEBUG=line-tables-only
export CARGO_PROFILE_TEST_DEBUG_ASSERTIONS=true CARGO_PROFILE_TEST_OVERFLOW_CHECKS=true
export RUST_TEST_THREADS=4 RAYON_NUM_THREADS=1
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cargo test --workspace --locked --offline --no-fail-fast
```
