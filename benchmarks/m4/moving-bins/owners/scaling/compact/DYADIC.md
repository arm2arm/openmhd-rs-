# Distributed swept volumes on mixed clocks

The 64-cell Lloyd gas flow and the 8³ switching Alfvén wave each
matched serial for all 16 ticks. The pending file from two ranks
resumed on four with the same 32 outstanding cell updates and finished
with the same bytes. Retaining incident sweeps reduced face records
on the busiest rank. Both full advances were slightly slower in these
single comparisons. Keep the new path opt-in.

## Calculation

`MovingSteps3::distribute_local_sweeps` uses the peer halo and
[local Lloyd path](LOCAL.md). Within a mixed window, prepare the
accepted geometry and check the same face keys and oriented endpoints
as the serial clock. Each rank borrows the faces incident on its
Peano–Hilbert cell cut from those two epochs. The fingerprint includes
the sites, windings, volumes, velocity digest and owners. Process-local
epoch identifiers can differ between ranks.

Use the [finite-time volume correction](SWEEPS.md) with the future
motion at the start and the past motion at the end. Each canonical
left owner produces one correction. Check the original two face
ordinals and the global maximum corrected relative volume defect
against 1e−12. Accumulate the resulting volumes in local clock order.
The oriented area integral, Riemann fluxes, induction and conservative
registers use the existing scheme. All communication runs on the MPI
thread. A failed geometry preparation stops the ranks before the solve.
The clock rebuilds the view after load balancing or restart.

This distributes the volume solve on mixed ticks. The complete input
epochs, site list, synchronized state, rollback parent and common Heun
fallback remain available on every rank. A change of incidence within
the mixed window still fails the original check. Support for topology
changes in the isolated sweep operator does not relax that check.

## Two-node comparison

Both variants used four MPI ranks with two workers each, two ranks
per node, one BLAS thread, the same cuts and the same predictive mesh.
The [fixtures](../../geometry/opening/COMPACT.md#tests) use periodic
binary64 code units, γ = 5/3 and unit permeability. The irregular case
uses fluid motion with one sound-speed-limited Lloyd correction and
a uniform initial magnetic field. The travelling wave uses prescribed
mesh motion. Both have four fine ticks per common window.

| Measurement | Irregular gas | Travelling wave |
| --- | ---: | ---: |
| Shared sweep entries per rank over 16 ticks | 8,592 | 24,576 |
| Largest rank sum of incident sweep entries | 4,512 | 8,064 |
| Reduction on that rank | 47.49% | 67.19% |
| Upper bound on corrected volume defect | 2.562e−15 | 3.773e−15 |
| Upper bound on reported conservation error | 4.441e−16 | 6.224e−15 |
| Shared advance, slowest rank | 19.130 s | 2.747 s |
| Incident advance, slowest rank | 19.141 s | 2.805 s |
| Incident sweep time, largest rank sum | 28.47 ms | 100.43 ms |
| Shared receive counter, all ranks | 13,540,964 B | 140,154,612 B |
| Incident receive counter, all ranks | 13,689,316 B | 146,174,196 B |

The entries are face records accumulated over time. Total process
memory includes many other arrays. The counters cover the instrumented
payloads and omit protocol overhead and some collectives. These short
pairs establish no speed advantage. Repeat at larger sizes after the
accepted geometry and synchronization are distributed.

At each common wave close the full serial and distributed divergence
vectors had identical digests. The largest absolute values over the
four snapshots were 0.0686253 for the linear least-squares cell
divergence, 0.0686123 for face means and 0.160440 for limited face
reconstruction (upper bounds). These are independent raw operators.
Agreement across ranks leaves the M2 accuracy and convergence gates open.

## Evidence and replay

Slurm build 4412 used Rust 1.97.1 and Open MPI 5.0.10 on source
`5eab34d728b72641e19dcdc281216a27bcf7d9e6`.
The [submission script](submit_dyadic.py) at `38a1382fd149b4c42bd5cdc218be6c6c4d605a53`
submitted two serial references (4413–4414), both pairs (4415–4416),
and a pending prefix and continuation (4417–4418). Job 4422 used
[the raw log verifier](review_dyadic.py) at
`25d8ff3b45e48a9a0bc950368e2bc059d80176ca` to reread the native
files and all rank traces. The [anonymized traces](../../../../../../tests/reference/m3_dyadic_sweeps/5eab34d728/runs.json.gz)
and [summary](../../../../../../tests/reference/m3_dyadic_sweeps/5eab34d728/summary.json)
retain the solver and binary identities. Job 4433 passed all 60
archive checks, including eight for this comparison.

From the repository root, replay the evidence with

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_dyadic.py -v
```

The standalone comparison below needs eight CPUs and an MPI launcher.
Use an empty output directory on a shared filesystem. The executable
creates new checkpoint files and will refuse to overwrite existing ones.

```sh
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked \
  --features large-geometry-budget --example moving-owners-mpi
driver=apps/openmhd-mpi/target/release/examples/moving-owners-mpi
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1
"$driver" serial irregular mixed new end gas.reference forced
mpiexec -n 4 "$driver" 2 --peers --sync-rows --compact-lloyd --owner-proofs \
  --local-lloyd --local-sweeps irregular mixed new end gas.incident assembly
cmp gas.reference gas.incident
```

With a custom Cargo target directory, adjust the executable path.
For a fresh campaign use the [Slurm runner](dyadic.sh) in a private
staging directory with the release `moving-owners-mpi` example as
`driver`, the verified build manifests, runtime setup and affinity wrapper.
Use `submit_dyadic.py BUILD_JOB_ID` after staging the Python imports
beside the runner. The common MPI options are
`--peers --sync-rows --compact-lloyd --owner-proofs --local-lloyd`.
Append `--local-sweeps` for the incident path. The launch order reverses
between fixtures. Recheck the raw output with
`review_dyadic.py STAGING_DIRECTORY NEW_OUTPUT_DIRECTORY`.
