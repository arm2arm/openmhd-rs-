# Distributed magnetic correction on moving cell owners

14 December 2026 UTC · [Plan](PLAN.md) · [Baseline](../stencil/README.md) · [Peano–Hilbert decisions](../balance/README.md)

**The distributed correction matched the reference at every tick, but
was slower on the five small trials.** On 48 ranks the largest local
search vector held 16 of 512 cells. The midpoint rate exchange
fell from 31.33 to 3.54 MiB. Applying the distributed induction operator
and reducing the scalar products required another 659.68 MiB. Wall
time rose from 10.57 to 11.58 s and peak memory from 213.1 to 228.4 MiB
per rank. Use the existing common solve for these small problems.

At [16³ on two nodes](relay/README.md) the distributed solve reduced
the 16-rank MPI median by 18.3%. Serial still finished earlier.

## The distributed solve

Call `MovingSteps3::distribute_projection(&layout, Some(policy))`
with a sparse layout. This example keeps the [gas stencil](../stencil/README.md)
and [incident face exchange](../halo/README.md). Peano–Hilbert owners
remain fixed from one synchronization to the next unless the caller
explicitly migrates a pending ledger. A rank takes the following steps
at an intermediate magnetic sample.

1. Compute the raw vector-potential rate, cleaning rate, physical
   induction target and timestep limit for each local cell. Publish
   a sealed count and minimum timestep per rank. Check the CFL condition
   on each owner's individual clock and agree on the result.
2. Exchange the raw samples needed by the local physical curl. Evaluate
   the original face integrals in their canonical order. The quadratic
   path reconstructs shared face jets, the cubic path retains its
   surface weights. This preserves the floating-point order in the
   defect, including the moving geometry term.
3. For the [screened operator](../../../../../crates/mhd-vector-pot/src/moving3/projection.rs),
   write C for the assembled curl, V for cell volumes and D for the
   existing method-dependent diagonal screen. Apply Cᵀ V C + D in two
   [sparse exchanges](../../../../../crates/mhd-vector-pot/src/moving3/projection/distributed.rs).
   Gather the required search vector samples for each local row. Weight
   its curl by the cell volume. Gather the weighted rows for the local
   transpose columns and then add the screen. Each direction has its own
   list of remote entries. Periodic images share the same transmitted
   vector but retain their original numerical contributions.
4. For a scalar product, each rank computes one dot product per local
   cell. A single rank sums these scalars in permanent-ID order and
   broadcasts one binary64 result. The recipient rotates with the
   midpoint index in the window. It holds a full scalar array for this
   reduction. All ranks use the same conjugate-gradient recurrence,
   true residual check and second solve when the method requires it.
5. Apply the corrected rate and cleaning scalar only where a cell
   clock needs a sample. Discard the temporary communication lists when
   this metric expires. [MPI](../../../../../apps/openmhd-mpi/src/transport/halo.rs)
   reuses the peer counts, offsets and slot maps for every iteration
   at that metric. A bad input still participates with a padded buffer
   so all ranks can reject the exchange together.

This distributes the intermediate iterative correction and its working
vectors. All ranks still have the geometry and coefficient catalogue,
the common magnetic prediction, the geometry derivative, the parent
and full rates and fluxes at synchronization. The initial slope at
window opening and the uniform-grid Fourier candidate use the common
solver. The trials have fixed incidence, total-energy closure and
gravity disabled. No numerical defaults or native formats changed.

## Two-node comparisons

Four mixed windows use the [same periodic fixtures](../README.md#two-node-measurements)
in a unit cube with γ = 5/3, unit magnetic permeability and binary64
arithmetic. The 8³ wave and plane gas end at 1/512. The 4³ irregular
gas ends at 2⁻¹⁹. Both gas cases use one Lloyd correction limited to
0.1 times the sound speed. The four-level case takes 16 ticks per
window. The others take four. The switching wave swaps the fast and
slow halves after the second window. Each Slurm task uses one CPU.

The tables compare the two uninterrupted runs at the larger rank count.
An arrow denotes common → distributed correction. Both drivers use the
same gas recipients, face producers, cell assignments and checkpoint
writer at each tick. The forced migration and pending restart controls
are separate runs. Memory is the maximum per-rank Linux VmHWM and
includes MPI. Time includes launch and output checks. Treat these
single measurements on shared nodes as timing observations only.

| Job | Case | Pending restart | Peak owned cells | Serial s | MPI s | Peak MiB per rank |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2143 | Irregular Lloyd gas | 2 → 8 | 12 | 233.52 | 268.99 → 277.65 | 177.1 → 178.6 |
| 2144 | Wave, switched caps | 4 → 16 | 48 | 6.42 | 9.30 → 9.37 | 206.1 → 210.4 |
| 2145 | Plane Lloyd gas | 4 → 12 | 64 | 4.83 | 7.37 → 7.41 | 212.5 → 215.7 |
| 2146 | Wave, four levels | 6 → 14 | 58 | 24.25 | 28.13 → 28.38 | 208.8 → 211.4 |
| 2147 | Wave, switched caps | 4 → 48 | 16 | 6.47 | 10.57 → 11.58 | 213.1 → 228.4 |

| Job | Row actions | Ordered sums | Vectors MiB | Scalars MiB | Midpoint rate packets MiB | Advance MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2143 | 348 | 996 | 7.14 | 0.49 | 0.58 → 0.09 | 4.04 → 11.17 |
| 2144 | 1678 | 4938 | 346.43 | 18.47 | 9.95 → 0.38 | 32.34 → 387.66 |
| 2145 | 335 | 957 | 56.43 | 3.58 | 7.30 → 0.21 | 23.46 → 76.39 |
| 2146 | 8388 | 24684 | 1625.74 | 92.01 | 43.12 → 1.43 | 93.66 → 1769.71 |
| 2147 | 1678 | 4938 | 639.08 | 20.60 | 31.33 → 3.54 | 92.53 → 724.42 |

The [auditor](verify.py) reconstructs the new payload from sparse
recipient counts, call counts and message widths. Each row or column
exchange moves three doubles per remote sample. Each scalar exchange
moves one double per contribution or result. The ordered sum includes
both. Each nonlocal peer sends 137 bytes of rate diagnostics per
distributed stage including framing. The common path used a count
and a 113-byte packet per remote cell. Row actions include the
physical curl, applications of the screened normal matrix, residual
checks and any curl between solves. The number of transpose actions
matches the row count in these tests. Ordered sums and row counts
are per run, independent of the number of ranks.

Advance bytes sum the measured nonlocal payload over all ranks and
include synchronized rate and flux packets. Checkpoint, file digest
and forced migration traffic are separate. Agreement hashes, MPI
envelopes and reductions to detect errors are excluded from payload.
On a private copy of each trace the auditor replaces only the measured
projection traffic with the expected common rate traffic. It then
uses the previous auditor for the unchanged clock, forecast, migration,
gas, face and output checks. It compares all other direct advance
bytes against the separately executed common run.

## Equal-core measurements

The [hybrid driver](hybrid.py) repeated the 512-cell switching wave
three times per method per job, alternating which method ran first.
Each job used two nodes with eight CPUs per node. The executable sets
a Rayon team for the MPI work callbacks. The CG iterations call MPI
from the initialization thread. The measurements include serial regions
and give no estimate of the speed of a fully threaded projection.

Slurm assigned some of the same cores to the irregular job 2143 and
jobs 2151 and 2152 in the first group. Job 2152 took 129.17 s for the
first distributed trial and 9.28 s for the next. Treat the first group
as contention evidence only. Job 2143's times in the previous table
are also affected. Jobs 2153–2156 repeated the full comparison with
at most two equal-core jobs running together. The CPU masks in each
concurrent pair were disjoint from one another and the active wave
review allocations. All timings below are medians of three trials.
Advance time takes the longest rank's total advance time for each trial.

| Job | Ranks × threads | Wall s | Advance s | Advance MiB |
| --- | ---: | ---: | ---: | ---: |
| 2149 | 2 × 8 | 8.59 → 8.68 | 5.74 → 5.85 | 3.02 → 50.70 |
| 2150 | 4 × 4 | 8.68 → 8.63 | 5.69 → 5.68 | 7.88 → 127.57 |
| 2151 | 8 × 2 | 14.43 → 15.85 | 8.54 → 10.29 | 16.65 → 238.53 |
| 2152 | 16 × 1 | 9.32 → 9.41 | 5.92 → 6.03 | 32.34 → 387.66 |
| 2153 | 2 × 8 | 8.53 → 8.58 | 5.65 → 5.68 | 3.02 → 50.70 |
| 2154 | 4 × 4 | 8.58 → 8.58 | 5.66 → 5.62 | 7.88 → 127.57 |
| 2155 | 8 × 2 | 8.78 → 8.68 | 5.72 → 5.66 | 16.65 → 238.53 |
| 2156 | 16 × 1 | 9.13 → 9.16 | 5.82 → 5.87 | 32.34 → 387.66 |

All 48 runs reproduced every serial tick and final file from job
2144. In the disjoint repeats the two-rank common run had the lowest
median wall time and exchanged just 3.02 MiB during the advance.
The difference between methods in the same layout was below 0.11 s
in median wall time. Neither method beat the 6.42 s serial reference.
The 48-rank data and the four-level wave show why smaller per-cell
packets alone cannot deliver a speedup. Repeated vector exchanges
dominate the distributed solve. Measure larger meshes and reduce the
number of communicated iterations before adopting this path.

## Evidence and bounds

All 128 ticks of the registered comparisons agreed with the serial
diagnostics and native digests. The prefix stopped at tick two with
pending flux. The restart on a different communicator matched the
uninterrupted run, including the number of row actions and ordered
sums. Explicit migration at the first fine close in each window
also matched. Final files compared equal byte for byte. Density and
pressure remained positive, no trial was rejected and the observed
maxima stayed within the registered limits.

| Diagnostic | Upper bound on measured maximum | Limit |
| --- | ---: | ---: |
| Relative volume closure | 7.82 × 10⁻¹⁴ | 10⁻¹² |
| Conservation budget | 6.90 × 10⁻¹⁵ | 10⁻¹⁰ |
| Projection residual | 9.99 × 10⁻¹² | 10⁻⁹ |

[Job 2148](../../../../../tests/reference/m3_moving_owners/727c5e6a4c/images.json)
used the [independent reader](../halo/check_images.py) to compare
both the pending and final images against the gas predictor build
`918c947999`. It checked both SHA-256 envelopes, then excluded the
two build IDs and enclosing checksums. Every other byte agreed within
each pair. The runtime still requires a matching build for restart.

The [four-rank check](../../../../../apps/openmhd-mpi/examples/moving-face-faults.rs)
in job 2141 exercised a producer-only rank, a recipient-only rank and
two ranks with no rows. It rejected a missing vector, nonfinite
transpose input, nonfinite product and broadcast, and a damaged summary
on one receiver. The ranks recovered the previous synchronized image
and matched serial after retry. The original migration, writer and
stencil failure cases also ran.

The first MPI build (2137) stopped at compile time. The displacement
helper required integer slots for a list of optional destinations and
the receive buffer had no explicit element type. Commit `727c5e6a4c`
fixed both. Jobs 2140–2142 used the corrected driver.

| nnewl2 job | Code and test profile | Passed | Ignored |
| --- | --- | ---: | ---: |
| 2136 | Workspace at `c204de2f95`, Rust 1.85.1, test profile with opt-level 1 | 917 | 10 |
| 2142 | Release `mhd-vector-pot` library | 166 | 0 |
| 2140 | MPI at `727c5e6a4c`, Rust 1.97.1, Open MPI 5.0.10, release all targets and features | 25 | 0 |

## Reproduce

From the repository root, replay the compact traces with Python 3.10
or later. This checks both partitions, rank placement, writer traffic,
cell closes, matrix and reduction counts, diagnostic values and
common checkpoint digests. The [archive](../../../../../tests/reference/m3_moving_owners/727c5e6a4c/checks.json)
stores hashes of the complete images. To repeat the byte comparisons
keep the raw files from fresh runs.

```bash
tools="$PWD/benchmarks/m4/moving-bins/owners/projection"
python3 -B "$tools/test_projection.py" -v
data=tests/reference/m3_moving_owners/727c5e6a4c
python3 -B "$tools/verify.py" "$data"/[0-9]*.json.gz
python3 -B "$tools/hybrid_check.py" "$data/2144.json.gz" "$data"/team-*.json.gz
```

For the 16-rank comparison use a fresh allocation of two Slurm nodes
with eight tasks and 48 GiB per node, one CPU per task and PMIx v4.
The driver source precedes the [launcher](run.py) at `6b687080fe`.
Use the same binary for all segments in one job.

```bash
set -euo pipefail
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
out=$(mktemp -d "$PWD/results-projection-XXXXXXXX")
rev=727c5e6a4c71dcc269f000e62145323b4742313d
git archive --prefix=source/ "$rev" Cargo.toml Cargo.lock rust-toolchain.toml crates apps docs/galaxy/fixtures | tar -xf - -C "$out"
export CARGO_TARGET_DIR="$out/target"
cargo build --locked --release --manifest-path "$out/source/apps/openmhd-mpi/Cargo.toml" --example moving-owners-mpi --example moving-face-faults
strip -o "$out/driver" "$CARGO_TARGET_DIR/release/examples/moving-owners-mpi"
git rev-parse "$rev" > "$out/revision"
cp benchmarks/cosmology/planar-gas/slurm/affinity.py "$out/"
{ rustc --version; cargo --version; mpirun --version | head -1; } > "$out/toolchain"
tools="$PWD/benchmarks/m4/moving-bins/owners/projection"
(cd "$out" && python3 -B "$tools/run.py" wave switch 4 16)
python3 -B "$tools/verify.py" --pack "$out/archive" "$out/case-$SLURM_JOB_ID"
```

For the other comparisons use a separate job per case. Set the
allocation to the larger rank count for `wave switch 4 48`,
`gas mixed 4 12` and `wave deep 6 14`, split evenly across the nodes.
For `irregular mixed 2 8 --parallel` reserve 17 tasks per node for
concurrent Slurm steps. Each of the five steps requests 6 GiB per
participating node. The restart reuses the prefix allocation.
For the fault test launch the release `moving-face-faults` example
with four tasks split evenly between the nodes and
`srun --exact --mpi=pmix_v4 --cpu-bind=cores --kill-on-bad-exit=1`.
To compare a previous build run
`python3 -B "$tools/../halo/check_images.py" old/case-N new/case-M`.

For a [hybrid repeat](hybrid.py) use the driver from the comparison
and retain the switched-wave serial control. Reserve eight CPUs per
node and 24 GiB per node. Set the total ranks to 2, 4, 8 or 16, split
evenly across nodes, with 16 divided by the rank count CPUs per task.
Run `(cd "$out" && python3 -B "$tools/hybrid.py" case-N)` with N equal
to the serial reference job number. The executable sets the explicit
Rayon team from the CPUs assigned to each rank. Run the jobs on
disjoint cores and verify affinity across allocations.
