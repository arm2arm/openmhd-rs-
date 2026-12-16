# Compact projection columns for mixed Lloyd windows

The optional `--compact-columns` path reduced measured MPI receives
by 4.72% on four ranks relative to [stencil opening](STENCIL_OPEN.md).
Its two-node median time was almost unchanged. The median was 2.63% higher on
one node. Keep this option experimental.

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
still constructs a global state. In this small experiment every
rank needs all magnetic inputs. Prescribed waves bypass the new
path. Initial steps and the common-clock fallback retain their prior
semantics. Defaults and restart formats are unchanged. M3 remains open.

## Measured traffic and timing

Use the [periodic gas fixture and units](STENCIL_OPEN.md#gas-comparisons-on-nnewl2)
with 4³ irregular cells, fixed incidence, 16 ticks and three reopenings.
The time reported is the median of the slowest rank in each of four
paired runs. Each run used the same executable and eight distinct
cores, with four MPI ranks and two Rayon workers per rank. The indexed
version ran first in pairs 1 and 4, the compact version in pairs 2 and
3. Peak memory is the largest rank high-water mark over all pairs.

| nnewl2 job | Nodes | Indexed s | Compact s | Indexed KiB | Compact KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| 5574 | 1 | 12.401 | 12.726 | 185144 | 185812 |
| 5575 | 2 | 12.377 | 12.381 | 190160 | 189860 |

Both placements recorded 19,665,516 indexed and 18,737,580 compact
bytes across all ranks. Drift saved 565,632 bytes and reopening saved
362,304. This is still 1.37% above the 18,484,344 bytes of the earlier
[owner-parent](OWNER_PARENT.md) run. Traffic excludes agreement
collectives and network overhead. These small tests establish no
speedup or strong scaling result.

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
- All eight fresh Slurm pairs matched byte for byte within the new
  executable. The comparison with earlier builds verifies the executable
  digests and seals separately and compares all 11,214 other bytes.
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
mpiexec -n 4 "$bin/moving-face-faults" direct compact-columns
```
