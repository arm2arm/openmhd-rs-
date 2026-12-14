# Moving MHD scaling across two Slurm nodes

14 December 2026 UTC · [Plan](PLAN.md) · [Measurements and hashes](../../../../../tests/reference/m3_moving_owners/92d54e5f1a/checks.json) · [Window implementation](../geometry/opening/README.md)

**Four MPI ranks with eight Rayon workers per rank finished the 16³
advance in 12.36 s**, compared with 50.51 s for serial. Including
launch, initialization, checks and output, the same comparison was
19.14 s against 55.15 s. Each of the 36 MPI trials matched its serial
reference through all 16 fine ticks and the final native checkpoint.

![Two-node advance times at fixed problem size and fixed core count, and weak efficiency at equal cells per core](scaling.png)

* **Strong scaling.** With two ranks, going from one to sixteen workers
  each reduced the 16³ advance from 45.07 to 13.04 s, a 3.46× speedup
  for 16× the cores. Geometry fell from 33.54 to 4.91 s while the
  potential phase fell from 7.15 to 6.28 s.
* **At 16 cores** the fastest configuration had two ranks with eight
  workers each. Using 16 single-worker ranks more than doubled advance
  time, raised geometry time from 6.84 to 26.81 s and increased receive
  traffic from 932 to 4,182 MiB. More ranks did reduce the potential
  phase to 2.23 s. Each rank still holds the mesh and parent state.
* **Weak scaling.** Each comparison increases cells and cores eightfold.
  With one worker per rank at 256 cells/core, the 8³ time divided by
  the 16³ time was **14.5%**. Increasing workers per rank at 128
  cells/core gave **23.9%** with two ranks and **36.2%** with four.
  These low efficiencies preclude extrapolating a large-box runtime
  from these small controls.

## Scope and ownership

The [driver](../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
runs the switching [travelling Alfvén wave](../../../../../crates/mhd-vector-pot/src/benchmarks/oblique3.rs)
in a periodic unit cube. The field has a unit guide along (1, 2, 3)
and transverse amplitude 0.1. The gas has γ = 5/3 and pressure 0.1
in code units with unit magnetic permeability. The [moving midpoint
scheme](../../METHOD.md) uses binary64, prescribed mesh velocities,
two timestep bins, four windows and no gravity. Each trajectory ends
at 1/512, a small fraction of a wave period.

The opt-in `--window` driver checks the Peano–Hilbert cut weighted by
scheduled cell updates at ticks 1, 5, 9 and 13. The fast half changes at
tick 9. That is the only post-startup ownership change in every MPI
trial. Peak predicted load must exceed 115% of the mean and improve on
the new cut. The migration penalty is zero here. The table counts the
cells changing owners at tick 9. Shared faces take separate assignments.
These Cartesian product meshes take the existing fast path. The earlier
[irregular Lloyd experiment](../geometry/opening/README.md) measures
predictive clipping and continuous trajectory checks separately.

## Timings and memory

The nodes have Intel Xeon Gold 6252 CPUs at 2.10 GHz. Jobs used
disjoint core masks on nnewl2, sharing bandwidth and network capacity.
Each MPI point has three consecutive trials in one allocation. Take
each rank's sum across the 16 ticks, then the largest sum on any rank,
then the median of those three maxima. Serial controls ran once per grid.
Wall time includes Slurm launch, initialization, validation and output.
Memory is the highest rank VmHWM over the trials. The compressed
records include per-rank phases, CPU masks and placement checks with
hostnames replaced by ordinals.

| Job | Grid | Ranks × workers | Wall s | Advance s | Advance range s | Peak MiB/rank | Advance MiB received | Cells moved |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2314 | 8³ | Serial | 6.43 | 5.37 | — | 53.69 | 0.00 | — |
| 2316 | 8³ | 2 × 1 | 7.85 | 4.98 | 4.96–4.98 | 197.20 | 50.93 | 128 |
| 2317 | 8³ | 2 × 2 | 5.97 | 3.12 | 3.08–3.17 | 214.71 | 50.93 | 128 |
| 2318 | 8³ | 4 × 1 | 7.54 | 4.47 | 4.46–4.47 | 199.60 | 128.23 | 320 |
| 2315 | 16³ | Serial | 55.15 | 50.51 | — | 356.71 | 0.00 | — |
| 2319 | 16³ | 2 × 1 | 51.92 | 45.07 | 43.96–45.31 | 481.03 | 931.55 | 1,024 |
| 2320 | 16³ | 2 × 2 | 35.32 | 28.66 | 28.40–29.07 | 578.45 | 931.55 | 1,024 |
| 2321 | 16³ | 2 × 4 | 27.06 | 20.45 | 19.97–20.46 | 577.48 | 931.55 | 1,024 |
| 2323 | 16³ | 2 × 8 | 21.90 | 15.30 | 15.23–15.44 | 576.62 | 931.55 | 1,024 |
| 2324 | 16³ | 4 × 4 | 23.25 | 16.49 | 16.39–16.99 | 565.76 | 1903.24 | 2,560 |
| 2325 | 16³ | 8 × 2 | 28.31 | 21.41 | 21.37–21.67 | 566.67 | 3017.29 | 3,328 |
| 2322 | 16³ | 16 × 1 | 41.58 | 34.34 | 34.17–34.36 | 476.15 | 4182.19 | 3,712 |
| 2326 | 16³ | 2 × 16 | 19.69 | 13.04 | 13.03–13.13 | 579.21 | 931.55 | 1,024 |
| 2327 | 16³ | 4 × 8 | 19.14 | 12.36 | 12.35–12.39 | 571.98 | 1903.24 | 2,560 |

Phase maxima may occur on different ranks. Geometry includes moving
tessellation, operators and swept measures. Flux spans reconstruction
through shared-face scatter. Potential adds the cell induction, gauge,
timestep and defect work to the intermediate correction solve. Exchange
measures the gather and halo calls inside advance, including waiting.
It overlaps the numerical phases. The payload counts nonlocal received
bytes across ranks. Neither counter includes all MPI protocol and
agreement costs. Checkpoint preparation includes collecting rows on
the designated writer at every tick. The last column times creating
and writing the final file on rank zero without forcing a disk flush.
The serial control does not use MPI phase timers.

| Job | Geometry s | Flux s | Potential s | Exchange s | Checkpoint s | Diagnostics s | Write ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2316 | 4.276 | 0.102 | 0.398 | 0.130 | 0.310 | 0.050 | 1.57 |
| 2317 | 2.453 | 0.094 | 0.385 | 0.129 | 0.306 | 0.049 | 1.69 |
| 2318 | 3.828 | 0.090 | 0.320 | 0.212 | 0.307 | 0.051 | 1.32 |
| 2319 | 33.541 | 0.890 | 7.149 | 1.805 | 1.099 | 0.425 | 3.37 |
| 2320 | 18.792 | 0.773 | 7.078 | 1.636 | 1.078 | 0.398 | 2.97 |
| 2321 | 10.869 | 0.739 | 7.252 | 1.746 | 1.057 | 0.396 | 2.32 |
| 2323 | 6.843 | 0.711 | 6.444 | 1.572 | 1.041 | 0.395 | 2.35 |
| 2324 | 9.722 | 0.657 | 4.442 | 2.114 | 1.034 | 0.399 | 2.65 |
| 2325 | 15.384 | 0.615 | 2.750 | 1.682 | 1.025 | 0.402 | 2.38 |
| 2322 | 26.811 | 0.632 | 2.229 | 1.692 | 1.038 | 0.424 | 2.36 |
| 2326 | 4.908 | 0.681 | 6.277 | 1.517 | 1.031 | 0.387 | 3.46 |
| 2327 | 6.088 | 0.628 | 4.338 | 2.060 | 1.021 | 0.392 | 2.43 |

## Conservation and independent divergence

On every rank, the clocks, cells closed, face counts, Riemann solves,
physical diagnostics and native checkpoint digests must match serial.
The [runner](run.py) also compares each final file byte for byte.
Density stayed above 0.999 and pressure above 0.089. The largest
geometric conservation error was below 3.406e-13, the largest absolute
budget component below 1.279e-14 and the largest projection residual
below 9.986e-12. The limits were 1e-12, 1e-10 and 1e-9 respectively.
There were no rejected timesteps.

The [independent operators](../../../../../crates/mhd-vector-pot/src/operators3.rs)
compute the trace of a separate linear least-squares fit to the magnetic
field, the oriented sum of arithmetic face means divided by volume, and
the analogous sum with limited linear reconstruction. At every
synchronization the [diagnostic](../../../../../apps/openmhd-mpi/examples/moving_owners/scaling.rs)
records a SHA-256 digest of all three ordered binary64 arrays, their
maxima, unweighted cell RMS values and signed volume integrals.

| Endpoint grid | Least squares RMS | Mean face RMS | Limited face RMS |
| --- | ---: | ---: | ---: |
| 8³ | 0.04836 | 0.04836 | 0.08752 |
| 16³ | 0.05975 | 0.05975 | 0.14069 |

The largest absolute signed volume integral across the eight common
states and three operators was below 6.55e-17. Cancellation in that
integral coexists with appreciable local errors. **All three endpoint
RMS values increased on the finer grid.** The [four-grid REANA
comparison](initial/README.md) found the same increase before the first
drift. Both finer initial grids showed decreasing RMS. MPI equality
establishes reproducibility across layouts. Spatial convergence of
the moving solution and general topology changes remain open.

## Reproduce the figure and verify the evidence

Use Python 3.11 or newer from the repository root. Only plotting needs
Matplotlib. The reference used Python 3.12 and Matplotlib 3.11.2. The
[replay](replay_scaling.py) requires all 14 layouts, the registered
number of trials, matching tool hashes, placements, clocks, work,
timing budgets, physical gates and per-rank divergence traces before
the [plotter](plot_scaling.py) can use any point.

```sh
d=benchmarks/m4/moving-bins/owners/scaling
python3 -B "$d/test_scaling.py" -v
python3 -B "$d/replay_scaling.py" > verified.json
python3 -B "$d/plot_scaling.py" verified.png
python3 -B "$d/initial/test_initial.py" -v
```

* Slurm job 2312 used Rust 1.85.1 at `52b8f14c1b` and passed 933
  workspace tests with 10 ignored. Job 2313 used Rust and Cargo
  1.97.1 and Open MPI 5.0.10 at `92d54e5f1a`. Strict Clippy passed
  for the MPI library, tests and two examples, along with 26 MPI,
  179 vector-potential and two certified geometry tests in release mode.
* Job 2328 compared the [native states](../../../../../tests/reference/m3_moving_owners/92d54e5f1a/images.json)
  from 2314 and 2315 to the earlier 8³ and 16³ controls in 2292
  and 2260. Only the build identity and enclosing checksums were
  excluded across builds. Within a build every byte had to match.
* Job 2330 passed 52 archive tests, read all 38 original native files
  and regenerated the results and figure independently from the Slurm
  outputs. The PNG matched byte for byte with SHA-256
  `8937e19652c9127314387457e979341e1141c44e6770c257695af01ba5982e8d`.
  The four separate time-zero tests passed on REANA.

## Run another matrix on Slurm

Use a shared filesystem, two nodes with spare capacity, Linux core
binding, PMIx v4, a local MPI environment script and cached locked
dependencies. The script named by `MPI_ENV` sets up the runtime when
sourced from the campaign's parent directory. Set `CAMPAIGN` to a
new absolute directory and `NODE_A`, `NODE_B` to two distinct nodes.
Keep the raw Slurm and binding logs private. Start from the repository
root with the registered revision available. Use a build allocation
with 16 cores. Run the tests before submitting the dependent jobs.

```sh
set -eu
umask 077
root=$PWD
d=$root/benchmarks/m4/moving-bins/owners/scaling
rev=92d54e5f1a337f042aeb681260e6aee6bf17b114
mkdir "$CAMPAIGN"
git archive --format=tar.gz --prefix=source/ "$rev" Cargo.toml Cargo.lock \
  rust-toolchain.toml crates apps docs/galaxy/fixtures > "$CAMPAIGN/source.tar.gz"
cp "$root/benchmarks/cosmology/planar-gas/slurm/affinity.py" "$CAMPAIGN/"
cp "$d/run.py" "$d/submit.py" "$d/slurm.sh" "$CAMPAIGN/"
cp "$MPI_ENV" "$CAMPAIGN/ohpc.sh"
cd "$CAMPAIGN/.."
. "$CAMPAIGN/ohpc.sh"
cd "$CAMPAIGN"
printf '%s\n' "$rev" > revision
tar -xzf source.tar.gz
sha256sum revision source.tar.gz ohpc.sh affinity.py > inputs.sha256
sha256sum run.py submit.py slurm.sh > scaling.sha256
{ rustc --version; cargo --version; mpirun --version | head -1; } > toolchain
export CARGO_TARGET_DIR="$PWD/target" RUST_TEST_THREADS=16 RAYON_NUM_THREADS=1
export CARGO_BUILD_JOBS=16 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
pkg=source/apps/openmhd-mpi/Cargo.toml
cargo test --manifest-path source/Cargo.toml --locked --offline --workspace
cargo test --manifest-path "$pkg" --release --locked --offline --all-targets --all-features
cargo clippy --manifest-path "$pkg" --release --locked --offline --lib --tests \
  --example moving-owners-mpi --example moving-face-faults --no-deps -- -D warnings
cargo build --manifest-path "$pkg" --locked --release --offline \
  --example moving-owners-mpi --example moving-face-faults
strip -o driver target/release/examples/moving-owners-mpi
sha256sum driver > binary.sha256
python3 -B submit.py "$NODE_A" "$NODE_B"
```

The [submitter](submit.py) creates two serial references, three
8³ controls and nine 16³ layouts with `afterok` dependencies. Allow
16 available cores per node for this matrix. Each [job](slurm.sh)
checks its staged inputs, selects one CPU per worker and records
the Slurm core assignments. After all jobs succeed, run the
[collector](collect.py) against the original directory. It checks
completion markers and native file hashes, replays all cases and
creates a fresh archive. Run from the repository root with a new
output directory.

```sh
d=benchmarks/m4/moving-bins/owners/scaling
python3 -B "$d/collect.py" "$CAMPAIGN" rerun
python3 -B "$d/plot_scaling.py" --data rerun rerun.png
```
