# Two-node Peano–Hilbert comparison on nnewl2

On 12 December 2026 the Newton runs used `nnew001` and `nnew002`,
48 physical cores each, one thread per core, Open MPI 5.0.10 and Rust
1.97.1. The first compute-node probes with the login environment's
MPI failed. A fresh probe with the OpenHPC modules on the compute nodes
returned 4,560 for the sum of ranks 0–95. All runs used Slurm with
PMIx v4 and core binding. The timings are individual observations in
seconds, including launching the step and writing output files.

## Solver comparisons

[Job 1678](../../../../tests/reference/c1_planar_gas/104cc5672f/run-1678.json)
used source `940690b03e`. Every 96-rank calculation had work on every
rank. All scientific output hashes, including available checkpoints,
matched the one-rank references. Ownership tables depend on the layout
and are excluded. Both runs also pass the existing scientific checks.

| Comparison | Reference | 96 × 1 | Received GiB | Max / mean rank work |
| --- | ---: | ---: | ---: | ---: |
| 1,024 isolated particles, four kick–drift–kick steps | 3.32 | 11.44 | 27.154 | 1.125 |
| Jittered 5³ Lloyd geometry | 132.32 | 44.05 | 0.174 | 2.082 |
| 5³ curl and flux operators, weighted bins | 20.44 | 12.19 | 0.337 | 2.436 |
| 64² Alfvén evolution | 4.62 | 7.08 | 4.552 | 1.013 |

The weighted case tests field operators. It does not advance a full
multilevel 3D MHD timestep. The two slowdowns matter for scheduling
small jobs, particularly the high traffic of all-pairs gravity.

## Coupled 64² moving gas and dark matter

[Job 1680](../../../../tests/reference/c1_planar_gas/104cc5672f/gas-1680.json)
ran `104cc5672f` after four release tests on Newton. The
[REANA checks](../../../../tests/reference/c1_planar_gas/104cc5672f/checks.json)
include both Cargo manifests, 831 workspace tests, all ten separately
run moving geometry regressions, a debug restart and four MPI example
tests. The workspace test profile used optimization level one with
debug assertions and overflow checks.

| Layout | Seconds | Speedup over one core | Received GiB | Max / mean rank work |
| --- | ---: | ---: | ---: | ---: |
| 1 core, serial reference | 216.28 | 1.00 | 0 | — |
| 96 ranks × 1 thread | 92.44 | 2.34 | 306.221 | 1.027 |
| 8 ranks × 12 threads | 69.62 | 3.11 | 22.550 | 1.005 |

The complete 73-frame stream (74,101,392 bytes) and 982-step CSV
were identical on Newton for every layout above. The stream also
matches [REANA](../../../../tests/reference/c1_planar_gas/940690b03e/report.json).
Only three normalized momentum diagnostics differ between REANA and
Newton (steps 476, 591 and 693). All differ by one floating-point
spacing or less, at most 1.541 × 10⁻³³. All other columns agree.

MPI distributes periodic polygon clipping for both Lloyd stages
and single-owner HLL solves on gas faces. The mesh is repartitioned
using Peano–Hilbert order. The PM calculation, area corrections,
overlap transfer and assembled state remain replicated. Reported
GiB sum application-level receive counters over ranks, including
intra-node communication. They are not a physical network measurement.
The work ratio counts scheduled items, which can differ in cost.
A nearly even count alone cannot guarantee speedup.

## Scaling on the same initial conditions

[Job 1682](../../../../tests/reference/c1_planar_gas/104cc5672f/gas-1682.json)
used the same binary. The launcher captured the affinity of each process
before executing the solver. All ten layouts had disjoint CPU masks,
and each two-node layout used 48 cores on each host. Slurm warned that
some steps requested more CPUs per task than the original one-thread
allocation. The saved masks verify that the steps were actually placed
on the requested cores. All frames and step ledgers matched job 1680.

![Coupled gas timings and aggregate received bytes](../../../../docs/images/c1_gas_20261212/scaling.png)

Start this particular 64² run with **8 ranks and 12 threads per rank**,
four ranks per node. The two measurements were 69.62 and 69.81 s,
compared with 92.44 and 92.82 s for 96 ranks. The 16 × 6 observation
was close at 70.72 s, while receiving more than twice the aggregate
payload. The one-rank threaded measurements used the distributed
path, including its packing costs. They do not measure the performance
of the separate non-MPI executable. Test larger problems independently.
The next scaling target is reducing replicated work and exchange volume.

## Reproduction

Run `python3 benchmarks/cosmology/planar-gas/slurm/review.py` from the
project root to check the retained receipts, inputs, step data and
reported raw stream digests. The complete streams remain in the
workflow outputs. The verifier compares hashes recorded during
execution. It does not reconstruct missing frames.

For a new Newton run, copy this directory's scripts to a fresh shared
work area. Export the two named source revisions into `source/` and
`gas-source/` respectively. Record their full commits in `revision`
and `gas-revision`. Stage the archived `epochs.txt` and decompress
`initial.csv.gz` to `initial.csv`. The builds used an offline Cargo
registry populated from both lockfiles under `cargo/registry`. Run
the following build commands in a compute allocation with the same
Rust and OpenHPC installations.

```sh
source ohpc.sh
cargo build --manifest-path source/apps/openmhd-mpi/Cargo.toml --release --locked --offline
strip -o openmhd-mpi target/release/openmhd-mpi
sha256sum openmhd-mpi > binary.sha256
manifest=gas-source/apps/openmhd-mpi/Cargo.toml
cargo test --manifest-path "$manifest" --release --example planar-gas-mpi --locked --offline
cargo build --manifest-path "$manifest" --release --example planar-gas-mpi --locked --offline
strip -o planar-gas-mpi target/release/examples/planar-gas-mpi
sha256sum planar-gas-mpi > gas.sha256
```

Submit `sbatch matrix.sh` and `sbatch layouts.sh` from the staging
area. The latter runs one reference and two 96-core calculations.
Copy its completed `gas-JOBID/result.json` into `gas-baseline.json`
before `sbatch layouts.sh --sweep`. The replay combines the baseline
and affinity runs into one script. A one-rank sweep uses the distributed
path to activate the requested Rayon team. The `--reference` path uses
a single core. Job 1681 was stopped before timing analysis because
its one-rank sweep used the serial path. No results from it are counted.
