# MPI face exchange and one checkpoint writer

14 December 2026 UTC · [Face plan](PLAN.md) · [Output plan](WRITER_PLAN.md) · [Cell placement](../balance/README.md)

A 512-cell magnetic wave on 48 MPI ranks needed at most 68 retained
face samples per rank, down from 1,536. In a check that requested a
checkpoint at every tick, switching to sparse face exchange **and** a
single checkpoint writer reduced measured nonlocal traffic by 54.4%.
The trial took 10.78 seconds, compared with 10.50 seconds for the
original path. Peak resident memory was similar. These small runs
establish reproducibility and communication costs. Throughput and
distributed geometry remain open.

## When does the partition change?

Use a sparse MPI layout with `Curve::PeanoHilbert` and pass
`Some(BalancePolicy3 { imbalance_percent: 15, change_cost: 0 })` to
`MovingSteps3::distribute_routed` to reproduce the experiment. These
are explicit settings in the [driver](../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs).
The other APIs and the main command's Morton default are unchanged.

Each of the four synchronized windows starts with a cell load check.
It counts 2ᵇ scheduled commits for each cell in bin b. The first
window assigns cells. Subsequent windows with the same IDs can reuse
the previous cut without sorting. The policy tries a new cut when peak
work exceeds 115% of the mean and requires a strict reduction after
charging for owner changes. A new session after restart assigns cells
on the new communicator. The policy does not charge for face solves,
checkpoint traffic or gravity.

| Wave switch | First peak | Second peak | Third peak before → after | Cells changing rank | Fourth peak |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16 ranks | 48 | 48 | 96 → 48 | 464 / 512 | 48 |
| 48 ranks | 16 | 16 | 32 → 16 | 496 / 512 | 16 |

Both uninterrupted runs switched the fast and slow halves at the third
window. Each had one automatic change after initial placement. At
synchronization the parent is present everywhere, so this change need
not move pending rows. A separate control forced migration with flux
still pending. No timing measurement enters an ownership decision.

## What travels between ranks

- The [face partition](../../../../../crates/mhd-vector-pot/src/moving3/stage/distributed.rs)
  assigns one producer per face on each sweep. The [routed stage](../../../../../crates/mhd-vector-pot/src/moving3/stage/routing.rs)
  delivers a 19-double result to each distinct incident owner. The
  solver retains both oriented incidences, periodic images and the
  canonical summation order. The left owner counts the solve once.
- Each owner computes the cell rates. Prediction and the magnetic
  projection still need common arrays. The full eight-component flux
  map is gathered at synchronization. Face indices and geometry still
  scale with the global catalogue. Only the incident integrated flux
  and metric samples persist locally between ticks. An explicit
  [migration](../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/history.rs)
  transfers missing history as well as deferred cell updates.
- The collective [checkpoint_on_rank](../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/output.rs)
  returns the native bytes only to a chosen writer. During a pending
  step each cell owner contributes its 22-double rows. The left owner
  supplies each routed face's 38-double record once. At synchronization
  the writer already has the full state. The writer needs space for a
  complete image. The caller handles filesystem output.

## Matched face comparisons

The [earlier fixtures](../README.md#two-node-measurements) use periodic
binary64 ideal MHD in a unit cube, γ = 5/3, unit magnetic permeability
and no gravity. Four mixed windows end at 1/512 for the 8³ prescribed
wave and the plane-constrained gas and at 2⁻¹⁹ for the 4³ irregular gas.
Both fluid trajectories use one Lloyd correction limited to 0.1 times
the sound speed. Incidence stays fixed within each window. The
[four-level clock](../../METHOD.md) has 16 ticks per window. The
two-level cases have four.

The [first comparison](../../../../../tests/reference/m3_moving_owners/098c111b35/checks.json)
uses driver `098c111b35` and runner `ec62e1dc0f`. Both paths request an
all-rank checkpoint on every tick. Each row gives the smaller ranks for
the pending checkpoint and the larger ranks for resume and both full
runs. Arrows compare full runs on the larger layout.

| nnewl2 job | Case | Ranks | Peak retained faces | Advance MiB | Wall seconds | Peak MiB per rank |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2110 | Wave switch | 4 → 16 | 1536 → 192 | 71.19 → 40.33 | 9.36 → 9.37 | 205.6 → 207.3 |
| 2111 | Plane Lloyd | 4 → 12 | 1536 → 240 | 52.20 → 29.91 | 7.39 → 7.38 | 213.3 → 213.4 |
| 2112 | Wave, four levels | 6 → 14 | 1536 → 233 | 246.77 → 120.74 | 28.57 → 28.52 | 208.9 → 210.0 |
| 2113 | Irregular Lloyd | 2 → 8 | 537 → 167 | 9.84 → 4.16 | 232.54 → 228.68 | 175.7 → 176.5 |
| 2116 | Wave switch | 4 → 48 | 1536 → 68 | 223.43 → 119.77 | 10.58 → 10.83 | 210.2 → 211.3 |

Each comparison also migrated rows at the first fine close in every
window, checked that the pending image was unchanged and continued to
the serial endpoint. This forced case is excluded from the timing pairs.

## Why the checkpoint writer matters

In the [second comparison](../../../../../tests/reference/m3_moving_owners/019f818c2c/checks.json)
the driver at `019f818c2c` alternated between the last rank on odd ticks
and rank zero on even ticks. The output check distributes a digest, which
is included separately in the total. Both all-rank controls were repeated
with the same executable. Each output column counts checkpoint assembly
on every tick. The driver writes only the final image of each segment.

| Job / ranks | Face results | Image on | Advance MiB | Output MiB | Digest MiB | Total MiB | Wall s | Peak MiB per rank |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2120 / 16 | All ranks | All ranks | 71.19 | 16.98 | 0.00 | 88.18 | 9.22 | 205.2 |
| 2120 / 16 | Incident | All ranks | 40.33 | 97.14 | 0.00 | 137.47 | 9.37 | 207.1 |
| 2120 / 16 | All ranks | One writer | 71.19 | 0.96 | 0.04 | 72.19 | 9.34 | 205.3 |
| 2120 / 16 | Incident | One writer | 40.33 | 5.86 | 0.04 | 46.23 | 9.40 | 205.4 |
| 2121 / 48 | All ranks | All ranks | 223.43 | 53.36 | 0.00 | 276.79 | 10.50 | 210.1 |
| 2121 / 48 | Incident | All ranks | 119.77 | 304.51 | 0.00 | 424.28 | 10.78 | 210.8 |
| 2121 / 48 | All ranks | One writer | 223.43 | 1.01 | 0.31 | 224.75 | 10.40 | 210.3 |
| 2121 / 48 | Incident | One writer | 119.77 | 6.20 | 0.31 | 126.28 | 10.78 | 210.6 |

Reconstructing all face records everywhere increased the cost of the
all-rank output control. With one writer on both paths the routed run
received 43.8% fewer bytes at 48 ranks. Compared with the original
all-rank control, the reduction was 54.4%. Neither change reduced wall
time in this trial. Timings include launch, checkpoint checks and final
output on shared nodes. The peak is the largest Linux VmHWM over ranks.
The table sums nonlocal MPI packet and halo bytes received across ranks.
It excludes agreement hashes and MPI protocol overhead.

Of 119.77 MiB for the 48-rank routed advance, 53.52 MiB went to
prediction, 41.77 MiB to the common cell rates, 19.83 MiB to publishing
the synchronized fluxes and 4.65 MiB to incident face delivery. The
first two terms account for 79.6%. Reduce the need for global prediction
and projection, then measure larger problems before tuning the
repartition threshold.

## Evidence and limits

All seven runs reproduced the serial tick diagnostics and checkpoint
hashes over 160 serial ticks, including resumption with pending flux at
a different rank count. The launcher compared the final bytes with
serial for each segment that reached the end. Density and pressure
stayed positive. The largest normalized budget error was 6.897e-15,
the largest relative volume closure error was 7.814e-14 and the
largest projection residual was 9.985e-12. The respective limits are
1e-10, 1e-12 and 1e-9. These comparisons do not extend the physical
convergence or independent magnetic divergence evidence. Job 2124
replayed the full archive and rejected 14 altered controls.

The [independent reader](check_images.py) compared pending and final
images across jobs 2073/2110/2120, 2074/2111, 2075/2112 and
2079/2116/2121. It checked the native lengths, both SHA-256 envelopes,
the driver ID and the whole file digest. Across builds it left out the
two 32-byte build IDs and their two enclosing checksums. Every other
byte matched within each group, including the pending ledger and mesh
quadrature. [Job 2122 records](../../../../../tests/reference/m3_moving_owners/019f818c2c/images.json)
retain the file and compared-state hashes. This read-only analysis
does not enable restarting with a different binary.

The four-rank [failure test](../../../../../apps/openmhd-mpi/examples/moving-face-faults.rs)
exercised a missing face, a mismatched rate tick and invalid history
in jobs 2115 and 2119. Job 2119 also rejected different writers across
ranks, an invalid writer index, inconsistent metadata and a dropped
row on the writer. Each rank recovered the previous synchronized or
pending checkpoint and matched serial after retry.

| Code | Workspace on Rust 1.85.1 | MPI on Rust 1.97.1 and Open MPI 5.0.10 |
| --- | --- | --- |
| Face routing | 2108 at `45de8d22f8`, 908 passed, 10 ignored | 2109 at `098c111b35`, 25 passed |
| Single writer | 2117 at `674a8214e8`, 909 passed, 10 ignored | 2118 at `019f818c2c`, 25 passed |

## Reproduce

From the repository root, replay the compact traces with standard
library Python 3.10 or later. These include the CPU assignments with
hosts replaced by ordinals. The matrix checks the measured counters
against the independent message sizes. It also checks the thresholds,
cell forecasts, rank schedules, output placement and serial diagnostics.
The archive contains hashes of the images. Repeating the byte comparisons
requires retaining the native output of new runs.

```bash
tools="$PWD/benchmarks/m4/moving-bins/owners/halo"
python3 -B "$tools/test_halo.py" -v
python3 -B "$tools/verify.py" tests/reference/m3_moving_owners/{098c111b35,019f818c2c}/*.json.gz
```

For the 16-rank writer comparison, use a fresh two-node Slurm allocation
with eight ranks and 48 GiB per node, one CPU per task and PMIx v4.
The launcher starts each segment on its own step. Use a distinct job
for each independent comparison and keep the binary fixed within a job.

```bash
set -euo pipefail
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
out=$(mktemp -d "$PWD/results-halo-XXXXXXXX")
rev=019f818c2ccd306e8fa8b714ec7a065e4c0c6220
git archive --prefix=source/ "$rev" Cargo.toml Cargo.lock rust-toolchain.toml crates apps docs/galaxy/fixtures | tar -xf - -C "$out"
export CARGO_TARGET_DIR="$out/target"
cargo build --locked --release --manifest-path "$out/source/apps/openmhd-mpi/Cargo.toml" --example moving-owners-mpi --example moving-face-faults
strip -o "$out/driver" "$CARGO_TARGET_DIR/release/examples/moving-owners-mpi"
git rev-parse "$rev" > "$out/revision"
cp benchmarks/cosmology/planar-gas/slurm/affinity.py "$out/"
{ rustc --version; cargo --version; mpirun --version | head -1; } > "$out/toolchain"
tools="$PWD/benchmarks/m4/moving-bins/owners/halo"
(cd "$out" && python3 -B "$tools/run.py" wave switch 4 16 --writer)
python3 -B "$tools/verify.py" --pack "$out/archive" "$out/case-$SLURM_JOB_ID"
```

Use `wave switch 4 48 --writer` for the larger repeat. For the first
series use `098c111b35`, omit `--writer` and select `wave switch 4 16`,
`wave switch 4 48`, `gas mixed 4 12`, `wave deep 6 14` or
`irregular mixed 2 8`. Supply matching directories from different builds
to `python3 -B "$tools/check_images.py" old/case-N new/case-M`. For
the fault test use four tasks split evenly between the nodes and
`srun --exact --mpi=pmix_v4 --cpu-bind=cores --kill-on-bad-exit=1 "$CARGO_TARGET_DIR/release/examples/moving-face-faults"`.
