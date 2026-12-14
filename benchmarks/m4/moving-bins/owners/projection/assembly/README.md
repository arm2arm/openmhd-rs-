# Building the moving magnetic operator on its owners

14 December 2026 UTC · [Plan](PLAN.md) · [Measured records](../../../../../../tests/reference/m3_moving_owners/741ad71e35/checks.json) · [Previous timing study](../metric/README.md)

**Four MPI ranks with four Rayon workers each completed the 16³ wave
in 23.33 s on nnewl2.** Building just the needed rows, columns and gas
fits cut median wall time by 9.2% on four ranks and 16.0% on eight
ranks. All 16 timed MPI runs matched every serial tick and the final
checkpoint. For repeating this particular wave on 16 cores, the best
measured configuration is four ranks with `assembly`. This was 2.34
times as fast as the single 54.54 s serial run.

## Wall time and memory at 16³

The two MPI jobs ran concurrently with disjoint CPU bindings on the
same two nodes. Each alternated the order of the two methods in four
paired trials. The table gives median times and the largest per-rank
VmHWM over the trials. Wall time includes launch, in-driver checks and checkpoint writes.
Advance excludes checkpoint checks. Each phase uses the maximum over
ranks of the sum over ticks. Geometry includes operator construction.
Payload counts nonlocal receives during advance. The serial comparison
is a single run.

| Job | Ranks × workers and method | Wall s | Advance s | Geometry s | Payload MiB | Peak MiB/rank |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2201 | serial | 54.54 | 50.30 | — | — | 357.30 |
| 2202 | 4 × 4 metric | 25.68 | 19.19 | 12.33 | 1903.24 | 658.84 |
| 2202 | 4 × 4 assembly | 23.33 | 16.84 | 9.99 | 1903.24 | 601.09 |
| 2203 | 8 × 2 metric | 34.17 | 27.58 | 21.49 | 3017.27 | 617.83 |
| 2203 | 8 × 2 assembly | 28.71 | 22.14 | 16.10 | 3017.29 | 597.03 |

Both variants use [owner-local magnetic prediction](../metric/README.md)
and the same direct exchange. `metric` builds complete matrices and
all gas fits on each rank. `assembly` builds the quadratic screened curl
on owned rows and its transpose on owned columns at intermediate ticks.
It sums the diagonal in the original row order. It derives subscriptions
from support even when coefficients cancel. Each rank sends a 33-byte
packet to every other rank to check the global diagonal scale. Only
cells incident to this rank's assigned face solves need cell-average
gas polynomial fits. An endpoint can be needed on several ranks.

| Ranks | Method | Matrix entries | Peak entries on one rank | Gas fits | Additional bytes |
| ---: | --- | ---: | ---: | ---: | ---: |
| 4 | metric | 24,772,608 | 516,096 | 196,608 | 0 |
| 4 | assembly | 6,193,152 | 193,536 | 62,844 | 4,752 |
| 8 | metric | 49,545,216 | 516,096 | 393,216 | 0 |
| 8 | assembly | 6,193,152 | 96,768 | 69,960 | 22,176 |

Entry and fit counts sum the 12 intermediate ticks on all ranks.
Each entry counts one index and one three-component coefficient in
either orientation. The peak is the largest combined row and column
count at one intermediate tick on any rank. These counts exclude
the four synchronized ticks, allocation capacity and temporary work.
At four ranks, 9.99 s of the 16.84 s advance still went to geometry
and operator construction. Every rank still holds the geometry
catalogue, static fits, potential, cleaning scalar, synchronized state
and rollback parent. The ordered fold and the common synchronization
stage remain. Cubic and eligible Fourier paths keep complete operators.

## How often did the partition change?

The [weighted Peano–Hilbert check](../../balance/README.md) runs at the
start of each mixed window. There were four such checks per uninterrupted
run, including initial assignment. Each bin b contributes 2ᵇ scheduled
cell updates. A peak above 115% of the mean triggers a proposed cut.
Only a lower peak after the configured ownership cost wins. The example
uses zero cost while the parent is replicated. Faces are assigned each
sweep. Neither wall time nor the matrix storage counts affected the cuts.

| Case | Ranks | New cut after startup | Peak scheduled updates before → after | Cells reassigned |
| --- | ---: | --- | ---: | ---: |
| 8³ wave | 8 | Window 3 | 192 → 96 | 416 / 512 |
| 16³ wave | 4 | Window 3 | 3,072 → 1,536 | 2,560 / 4,096 |
| 16³ wave | 8 | Window 3 | 1,536 → 768 | 3,328 / 4,096 |
| 8³ Lloyd gas | 8 | None | 96 → 96 | 0 / 512 |
| 4³ irregular Lloyd gas | 4 | None | 24 → 24 | 0 / 64 |

Only the waves swap fast and slow cells after window two. The changes
above are logical assignments at synchronization. The separate
`assembly-force` controls start with equal weights and migrate pending
state at the first fine close in each window. Restarts compute a fresh
assignment. The archive checks the forecasts against the actual commits.

## Smaller controls

Each row is a single run. Job 2198 used the wave, 2199 used gas with
plane-constrained motion, and 2200 used irregular gas with unrestricted
3D motion. Both gas cases used one Lloyd correction capped at 0.1 times
the sound speed. The 8³ gas run was slower on MPI than on one core.
The irregular mesh uses a different geometry method. Its timings do
not predict the cost per cell of the larger meshes.

| Job | Ranks × workers and method | Wall s | Advance s | Geometry s | Payload MiB | Peak MiB/rank |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2198 | serial | 6.53 | 5.55 | — | — | 53.86 |
| 2198 | 8 × 2 metric | 6.32 | 3.26 | 2.67 | 239.82 | 233.66 |
| 2198 | 8 × 2 assembly | 5.67 | 2.60 | 2.03 | 239.84 | 226.95 |
| 2198 | 8 × 2 assembly-force | 5.92 | 2.78 | 2.15 | 240.63 | 228.45 |
| 2199 | serial | 4.87 | 4.01 | — | — | 61.12 |
| 2199 | 8 × 2 metric | 5.42 | 2.47 | 1.65 | 57.36 | 239.03 |
| 2199 | 8 × 2 assembly | 5.22 | 2.38 | 1.58 | 57.38 | 249.11 |
| 2199 | 8 × 2 assembly-force | 5.42 | 2.40 | 1.59 | 56.95 | 233.66 |
| 2200 | serial | 225.55 | 220.08 | — | — | 30.79 |
| 2200 | 4 × 2 assembly | 123.56 | 116.01 | 41.43 | 5.32 | 192.79 |

## Validation and replay

The [fixtures](../../README.md#two-node-measurements) use the
[existing midpoint method](../../../METHOD.md), a periodic unit cube
in code units, binary64, γ = 5/3, unit magnetic permeability and no
gravity. Each advances two bins through four windows ending at 1/512
or 2⁻¹⁹ for the irregular cloud. The waves are prescribed moving
oblique magnetic waves. All runs had fixed incidence, positive pressure
and density and zero rejected trials. Maximum geometric conservation
error stayed below 3.41e-13, maximum absolute budget component below
1.28e-14 and projection residual below 1.00e-11. The respective limits
are 1e-12, 1e-10 and 1e-9. These comparisons do not qualify topology
changes, magnetic divergence or full M3 scaling. Defaults are unchanged.

1. Job 2194 ran the locked workspace suite at `5f4111a231` using Rust
   1.85.1 with 923 passed and 10 ignored. Job 2195 built the MPI
   [solver driver](../../../../../../apps/openmhd-mpi/examples/moving-owners-mpi.rs)
   and fault driver at `741ad71e35` with Rust 1.97.1 and Open MPI 5.0.10.
   It passed 172 release vector-potential tests, 26 MPI tests and
   strict Clippy for the MPI library, tests and drivers.
2. Jobs 2196 and 2197 tested failed scale, row and column exchanges on
   four ranks with direct and relayed communication. Retry preserved
   serial results. Both 8³ jobs resumed a four-rank pending checkpoint
   on eight ranks. Within each build every tick digest and complete
   native final file matched the serial run.
3. Job 2204 [compared](../metric/images.py) all four endpoints and both
   pending states with jobs 2183–2186. Only the source and executable
   digests and enclosing checksums were excluded. All compared bytes
   [matched](../../../../../../tests/reference/m3_moving_owners/741ad71e35/images.json).
   Native restart loading still checks the build identity.
4. Use the same binary layout and [launch steps](../metric/README.md#checks-and-reproduction)
   with this [runner](run.py). Run the smaller cases independently
   before timing the two 16³ layouts. Keep external libraries single
   threaded. The [analyzer](analyze.py) checks affinity, ownership,
   phase counts, checkpoint agreement and storage. Job 2206 passed
   all 19 archived tests including missing-entry and false-fit checks.

Replay from the repository root with Python 3.11 or later.

```sh
python3 -B benchmarks/m4/moving-bins/owners/projection/assembly/test_assembly.py -v
python3 -B benchmarks/m4/moving-bins/owners/projection/assembly/analyze.py tests/reference/m3_moving_owners/741ad71e35
```
