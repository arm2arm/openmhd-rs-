# Moving MHD rollback on the opening ownership cut

The opt-in `--owner-rollback` path stores the accepted cell records
on their opening owners while a mixed window is active. The 16³
switching wave on eight ranks reduced the busiest rank's backup
from 4,096 to 768 rows. The single-writer run wrote a checkpoint
on every tick. Its extra application receive count was 7,449,696 bytes.
The count measures traffic across all ranks over all 16 ticks.

## What stays local

The [backup implementation](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/rollback.rs)
uses the same binary64 fields and native order as the default parent.
The opening partition stays fixed for backup purposes even when
the current Peano–Hilbert cut moves pending registers. Each rank
keeps the common header and a sealed block of `120 + 176 × rows`
bytes. Each row has an ordinal, a length and a 160-byte record.
A rank without cells contributes a verified empty block.

The [single-writer path](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/output.rs)
routes the blocks to the requested writer. Recovery or a request for
a checkpoint on all ranks must reconstruct the global parent.
Reject missing, duplicate, stale and damaged input before replacing
any state. A successful rollback decodes the native image and verifies
a second encoding before clearing the pending trial. The default keeps
direct access to the resident parent. The optional form exposes
`resident_parent` at common time and collective `rollback_window`
for an explicit rejection.

Opening the window still materializes a full image transiently.
A common close, the accepted mesh, and the full working inputs of
the original trial remain global in this build. The 81.25% reduction
refers only to the largest retained backup row count.

## Validation

The [17 REANA cases](../../../../../../tests/reference/m3_owner_rollback/16ea460189/README.md)
use the [periodic fixtures](OWNER_LLOYD.md#matched-trajectories),
the [ordered gas reduction](GAS_FOLD.md) and solver
`16ea46018948f102df66d5bda4253db3af472d41`.
Formatting, strict Clippy, 1,009 workspace tests and three MPI tests
passed. This run excludes the ten separate release cases.
On the 64-cell fixture rejection moved 11 pending records with
three ranks and 20 with eight. The forced retry reproduced the
transfer counts in all four windows. A two-rank checkpoint recovered
32 pending records on four ranks.

The Slurm build passed 212 release tests in the vector-potential
crate. Job 4957 supplied the 16³ serial reference. Jobs 4958 and
4959 each ran three pairs over two nodes. Every run reproduced
the serial trajectory, the four divergence reports and the native
final file. The driver alternates control and trial order and uses
identical CPU bindings within each job. Both paths use the same
binary and the same ordered magnetic mean and gas reductions.

## Paired measurements

Values are medians over three runs. Wall time includes launching
the step with Slurm. The slowest rank and largest peak use the
maximum reported elapsed time and process high-water mark over
all ranks in a run. Application bytes sum all receivers.

| Ranks × workers | Mode | Wall time (s) | Slowest rank (s) | Largest peak (KiB) | Received bytes |
| --- | --- | ---: | ---: | ---: | ---: |
| 4 × 2 | control | 28.315 | 21.316 | 530,248 | 2,115,643,088 |
| 4 × 2 | trial | 28.259 | 21.482 | 524,740 | 2,121,866,288 |
| 8 × 1 | control | 34.369 | 27.194 | 427,312 | 3,334,501,344 |
| 8 × 1 | trial | 34.412 | 27.401 | 424,448 | 3,341,951,040 |

Changes within pairs are 100 × (trial / control − 1), in pair order.

| Ranks × workers | Wall time | Slowest rank | Largest peak |
| --- | ---: | ---: | ---: |
| 4 × 2 | -0.197%, +0.002%, -0.180% | +0.775%, +0.831%, +0.604% | -0.871%, -1.039%, -1.019% |
| 8 × 1 | -0.072%, +0.124%, +0.064% | +0.673%, +0.763%, +0.639% | -0.367%, -0.646%, -0.849% |

The median of the largest process peaks fell by 1.04% with four
ranks and 0.67% with eight. All six pairs showed a lower peak and
a longer slowest-rank time. The latter increased by 0.60–0.84%.
Wall time changed in both directions. Keep this option experimental.
Three pairs per layout on a shared cluster do not establish a general
speedup or memory scaling with global problem size.

Each mixed output adds the sealed blocks of all non-writers plus
eight bytes per directed peer for counts. That explains exactly
6,223,200 and 7,449,696 bytes for four and eight ranks. Outside the
application counter there are three extra digest agreements per
window and one per mixed output. With P ranks that adds
`24 × 32 × P × (P − 1)` logical receive bytes across all ranks.
These counts exclude MPI protocol overhead. Checkpoint frequency
matters. This comparison used 12 mixed writes and four common ones.

## Reproduction

Use the [build procedure](OWNER_LLOYD.md#reproduction) at the pinned
revision. Set `exe` to the absolute driver path. In a clean directory
on eight cores, compare the default and optional paths.

```bash
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
opts=(--scaling --peers --sync-rows --compact-lloyd --owner-proofs --local-lloyd
      --local-sweeps --incident-supports --owner-columns --owner-lloyd --split-mean --split-gas)
"$exe" serial --scaling wave switch new end reference forced 16
mpiexec -n 4 "$exe" 2 "${opts[@]}" wave switch new end control assembly 16
mpiexec -n 4 "$exe" 2 "${opts[@]}" --owner-rollback wave switch new end trial assembly 16
cmp reference control
cmp reference trial
```

The [paired Slurm runner](mean_scaling.py) at the pinned revision
takes `16 --owner-rollback` followed by the serial output directory
for the MPI allocations. The [archive](../../../../../../tests/reference/m3_owner_rollback/16ea460189/slurm.json.gz)
includes rank traces, placements and checksums. Replay both archives
from the repository root with Python 3.12.

```bash
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_owner_rollback.py -v
```
