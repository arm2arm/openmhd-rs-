# Predicting the moving vector potential on rank-local stencils

## Scope and input

Use solver `68c99279c2eea5dc38b988904be72df2f4f527ff`. The [existing fixtures](../linear/README.md)
supply the periodic 8³ and 16³ switching waves, the irregular 64-cell
Lloyd path and its pending restart. Run the existing `--linear` path and
the optional `--potential` path. Both use the same Peano–Hilbert cuts
and fitted operators. The latter communicates predicted vector potential
and cleaning scalar rows only to their subscribers. Every synchronized
parent remains complete.

For each intermediate tick, send the state to every gas shadow reader.
A magnetic donor is an owned cell or a face neighbour. The smooth
limiter also reads slopes on the donor's other faces. Start with cell
owners, expand by two face rings and include the centre and all the
quadratic fit's original sample owners for each needed slope. Periodic
images can refer to the same prediction. Deduplicate transport while
retaining all samples and oriented face incidences in the arithmetic.
Check row identity, dyadic tick, coverage and finite values collectively.
An empty rank must still enter every collective.

## Controls

Run both MPI drivers with one Rayon team per rank and single-threaded
BLAS. Keep the existing serial order and tolerances. Compare every
accepted tick and endpoint checkpoint to serial for the same binary.
On both waves compare all four synchronized traces of cell least-squares,
face-mean and limited-face magnetic divergence. Each contains the peak,
volume-weighted RMS, signed integral and a hash of the full arrays.
The driver enforces positive density and pressure, zero rejected trials,
a geometric conservation defect at most 1e-12, a normalized budget
residual at most 1e-10 and a projection residual at most 1e-9.

Run the 64-cell prefix on two ranks and restore the pending native state
on four. Verify the concatenated 16-tick history and final image.
With the `moving-face-faults` driver use four ranks and
`direct potential` or `relay potential`. Reject inconsistent modes,
a missing potential or physical field row, and faults in both projection
actions. A retry must reproduce serial.

## Reproduction

Build both examples with the locked MPI manifest.

```sh
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked \
  --example moving-owners-mpi --example moving-face-faults
```

For one-node MPICH use one REANA workflow per case from [the table in
the verifier](verify.py). Each uses one CPU per worker, 8 GiB for the
small controls or 16 GiB for 16³ and a 2,400 s limit. The wrapper
[halo_case.py](halo_case.py) takes the archived case specification in
`case.json`, the built executable compressed with gzip and split into
768 KiB parts named `binary-0`, `binary-1` and so on, and the project's
[MPICH setup](../../../../../../reana/m3/mpi_runtime.py). For the restart
include the verified prefix as `prefix.gz`. Retain the native files for
direct comparison and use the per-rank logs for the portable replay.

For two-node Open MPI, stage the release binaries as `driver` and
`faults` in a fresh shared Slurm directory. Use the same
[environment](../../../../../cosmology/planar-gas/slurm/ohpc.sh) and
[affinity wrapper](../../../../../cosmology/planar-gas/slurm/affinity.py)
as the preceding comparison. Place the solver commit in `revision`,
and Rust, Cargo and MPI versions on three lines in `toolchain`.
Track input files in `inputs.sha256`, both binaries in `binary.sha256`
and the flattened scripts in `potential.sha256`. Include
[run.py](../run.py), [fit_run.py](../fits/fit_run.py),
[linear_run.py](../linear/linear_run.py), [verify.py](verify.py),
[potential_run.py](potential_run.py), [potential.sh](potential.sh)
and [submit_potential.py](submit_potential.py). Run
`python3 -B submit_potential.py NODE1 NODE2 --afterok BUILD_JOB`
with the two distinct node names and the successful prerequisite job ID.

Each 16³ comparison requests 16 cores. Alternate the launch order of
the two modes across three pairs on the same cores. Measure the slowest
rank's accumulated advance time excluding checkpoint writes. Record the
range and median separately for each mode and rank count. Record all
incoming bytes counted by the driver, including startup and output.
Count peak stored field rows per rank and the bytes in the prediction
halo separately. Each halo row includes two 64-bit identity and clock
fields plus the four field values. Preserve regressions in the record.

The checks establish parity for the sampled fixed-incidence windows.
They leave distributed geometry, rollback storage, synchronized
operators and the full physical moving-wave gates open.
