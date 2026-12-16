# Compact projection columns for mixed Lloyd windows

The optional `--compact-columns` path reduced measured MPI receives
by 4.72% on 4³ and 12.11% on 8³ relative to [stencil opening](STENCIL_OPEN.md).
All twelve pairs reproduced their indexed checkpoints. The time
measurements do not establish a speedup. Keep this option experimental.

## Method and boundaries

The end of a mixed window and the next opening use the same positions
and geometry. The accepted static curl operator is independent of the
new Lloyd velocity. Each closing rank [keeps its rows, transpose
columns and diagonal](../../../../../../crates/mhd-vector-pot/src/moving3/projection/retained.rs).
Reopening checks the exact shared geometry, ordered cell cut and
correction method. A rejected opening can retry against the same
operator. The first accepted tick releases it. The evolution still
recomputes velocity-dependent rates and solves the projection.

During the drift the [coefficient exchange](../../../../../../crates/mhd-vector-pot/src/moving3/projection/columns.rs)
uses the ordered row and column pairs implied by the stencils. The
sender hashes its actual order. Each receiver derives its own sequence,
verifies the digest and checks the sealed source, destination, tick,
time, trajectory, coefficient coverage and finiteness. For a nonempty
packet with N coefficients the packet size changes from
136 + 40N bytes to 176 + 24N. One extra hash can outweigh the saving
for a packet with one or two coefficients.

The cache adds memory, including empty slots indexed by global cell
number. Each rank still holds shared geometry and the closing solve
still constructs a global state. On both meshes every rank still
needs all magnetic inputs. Prescribed waves bypass the new
path. Initial steps and the common-clock fallback retain their prior
semantics. Defaults and restart formats are unchanged. M3 remains open.

## Measured traffic and timing

Use the [periodic gas fixture and units](STENCIL_OPEN.md#gas-comparisons-on-nnewl2)
with irregular cells, fixed incidence, 16 ticks and three reopenings.
The time reported is the median of the slowest rank in each pair for
a given version. Each pair used the same executable and eight distinct
cores, with four MPI ranks and two Rayon workers per rank. At 4³, the
indexed version ran first in pairs 1 and 4, the compact version in
pairs 2 and 3. At 8³ each version ran first once. Peak memory is the
largest rank high-water mark over all pairs.

| Job | Cells | Nodes | Pairs | Indexed s | Compact s | Indexed KiB | Compact KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5574 | 4³ | 1 | 4 | 12.401 | 12.726 | 185144 | 185812 |
| 5575 | 4³ | 2 | 4 | 12.377 | 12.381 | 190160 | 189860 |
| 5576 | 8³ | 1 | 2 | 143.567 | 143.180 | 262268 | 263360 |
| 5578 | 8³ | 2 | 2 | 142.802 | 142.999 | 266344 | 267444 |

Both placements recorded identical traffic totals on each mesh.
Traffic covers all 16 ticks across four ranks. Agreement collectives
and network overhead are excluded.

| Cells | Indexed bytes | Compact bytes | Saved on drift | Saved at reopening |
| --- | ---: | ---: | ---: | ---: |
| 4³ | 19,665,516 | 18,737,580 | 565,632 | 362,304 |
| 8³ | 185,532,604 | 163,058,572 | 13,824,768 | 8,649,264 |

Against the earlier [owner-parent](OWNER_PARENT.md) gas path, the
compact route still receives 1.37% more on 4³ (18,484,344 baseline
bytes) but 1.52% less on 8³ (165,571,072 baseline bytes).
These comparisons keep the rank and core counts fixed. They measure
the cost of each route and placement. Strong scaling needs a sweep
over increasing core counts.

## Verification and earlier failures

- Source `9caf39307f` passed 1,038 workspace and three MPI tests on
  REANA, with ten release cases ignored. nnewl2 job 5571 passed 226
  MHD and 167 mesh tests. A preceding build failed to compile a
  threaded test after sharing rows. The fix iterates over the rows
  explicitly.
- All [17 MPICH cases](../../../../../../tests/reference/m3_compact_columns/9caf39307f)
  matched the previous build's histories and the comparable bytes
  of all four checkpoint types. The gas tests include an uneven
  three-rank partition, rejection on three and eight ranks and a
  two-to-four rank restart with 32 pending cells. The 8³ and 16³
  prescribed waves check the unchanged path, including the recorded
  divergence summaries.
- Job 5572 moved 20 cells. Four ranks rejected an order mismatch,
  wrong clock, nonfinite value and missing coefficient on drift,
  retried and completed the existing opening and closing fault checks.
- Job 5573 stopped after the first pair. Its files matched, but the
  accounting omitted [one eight-byte size per other rank](../../../../../../apps/openmhd-mpi/src/transport/direct.rs)
  when an entire direct exchange disappears. At four ranks this adds
  24 bytes per rank per reopening to the saving. Job 5574 rechecked the
  original records before starting the four fresh pairs. The stopped
  pair is excluded from the timing table.
- All twelve fresh Slurm pairs matched byte for byte within the new
  executable. The comparison with earlier builds verifies the executable
  digests and seals separately and compares the other 11,214 bytes at 4³
  and 86,478 at 8³.
  The [existing cross-platform difference](STENCIL_OPEN.md#evidence-and-limits)
  remains unresolved. Each platform uses its own earlier reference.

## Reproduction

From the repository root, use Python 3.12 to replay the archived
receipts and corruption tests. For new calculations build the two
[example binaries and define the run_gas function](STENCIL_OPEN.md#reproduction).
Reserve two physical cores per MPI rank for timings. Use a fresh
directory and alternate the order as above.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_compact_columns.py -v
result=$(mktemp -d)
run_gas "$result/indexed4.bin" "" --stencil-open
run_gas "$result/compact4.bin" "" --stencil-open --compact-columns
cmp "$result/indexed4.bin" "$result/compact4.bin"
run_gas "$result/indexed8.bin" 8 --stencil-open
run_gas "$result/compact8.bin" 8 --stencil-open --compact-columns
cmp "$result/indexed8.bin" "$result/compact8.bin"
mpiexec -n 4 "$bin/moving-face-faults" direct compact-columns
```
