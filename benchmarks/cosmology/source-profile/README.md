# MPI traffic and threaded cooling in a box with active stellar sources

**30 December 2026.** A periodic, expanding box with 4,096 gas cells,
4,096 dark particles, 8,192 stellar births and one accreting sink
exercised the MPI source driver. Gas ownership limited this particular
box to four nonempty partitions. On one rank, the local source solve
took 4.213 s with one worker and 1.127 s with four. The threaded runs
matched the physical files at each fixed rank count. **Four of the
seven layouts failed the exact source payload comparison** with
the normal time-dependent gravity partition.

These short, deliberately dense controls use double precision, a
periodic moving mesh, a γ = 5/3 gas, primordial cooling without UV,
thermal feedback and the [joint particle clock](../particle-blocks/README.md#restart-through-the-public-mpi-driver).
See the [source model](../../../docs/galaxy/COSMIC_STARS.md) and
[units and black-hole controls](../../../docs/galaxy/COSMIC_BLACK_HOLE.md).
There is no magnetic field. The initial clouds are artificial.
These measurements test implementation and data movement.

## One worker per rank

The [registered experiment](PROTOCOL.md) used the same MPICH package
and binary at every size. Two accepted steps took the scale factor
from 0.01 to 0.010101. The table gives the largest wall time and Linux
process high-water memory on any rank. Each time column has its own
maximum. Traffic sums remote deliveries over all ranks. MB are decimal.

| Ranks | Driver (s) | Cell solves (s) | Gravity refresh (s) | Peak (MB) | Remote (MB) | Reduction inputs (MB) |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 10.404 | 4.335 | 2.683 | 54.74 | 0.00 | 0.84 |
| 2 | 7.035 | 2.187 | 2.367 | 41.44 | 42.72 | 2.44 |
| 3 | 6.038 | 2.149 | 1.570 | 39.59 | 62.45 | 3.66 |
| 4 | 4.184 | 1.080 | 1.104 | 34.57 | 75.67 | 4.89 |
| 8 | 4.230 | 1.146 | 0.811 | 36.20 | 106.23 | 9.78 |

![Cooling and stellar draw time beside birth routing on four and eight ranks](layout.svg)

The [gas partition](../../../crates/galaxy-sim/src/gas/divided.rs)
assigns whole groups of 1,024 cells on this input. At eight ranks,
ranks 0, 2, 4 and 6 have no local cells. They enter birth routing early
and spend about 1.15 s there, including the wait for their partners.
They can still own particles and do gravity work. Cell counts in the
figure follow the partition formula. Times come from [per-rank reports](evidence/runs.json).

All five layouts, an unprofiled three-rank control and a three-rank
restart from the [two-rank seed](../particle-blocks/driver/evidence/seed2.xz)
agreed on physical records, births, sink histories and gravity clocks.
The largest relative difference in the source totals was 1.087 × 10⁻¹³,
below 10⁻¹¹. Switching profiling on at three ranks preserved checkpoint
and source file bytes. All Linux memory samples were available.
[Rank results](results.json) include the restart and physical digests.

## Rayon within each MPI process

The [thermal update](../../../crates/galaxy-sim/src/cosmic/stars.rs)
evaluates independent cell states and random draws on the existing
Rayon team, in batches of at most 1,024 cells. The calling thread
consumes indexed results in gas order. It selects the first error,
assigns IDs, charges wind credits and accumulates source budgets
in that order. Peer calls stay on the communication thread.

The [thread controls](hybrid/controls.json) include two simultaneous
bad cells, an unchanged failed checkpoint, a successful retry and
fractional births at one and four workers. All 30 controls passed.
The [driver comparison](hybrid/PROTOCOL.md) used one new binary for
every row. The last row resumes at a = 0.0101 and advances one step.

| Ranks × workers | Driver (s) | Cell solves (s) | Source step (s) | Change in source bytes versus parent |
|---|---:|---:|---:|---:|
| 1 × 1 | 10.061 | 4.213 | 6.785 | 0 |
| 1 × 2 | 5.884 | 2.168 | 3.661 | 0 |
| 1 × 4 | 3.838 | 1.127 | 2.050 | 0 |
| 2 × 2 | 4.244 | 1.068 | 2.311 | +5,736 |
| 4 × 1 | 4.203 | 1.057 | 2.218 | +88,656 |
| 4 × 2 | 4.165 | 0.764 | 1.883 | +442,456 |
| 3 × 2 restart | 2.744 | 0.055 | 0.758 | +167,024 |

Every row matched the parent checkpoint, source, birth and sink files
byte for byte at the same MPI size. The ordinary `history.tsv` includes
wall times and was excluded. The [four failures](hybrid/results.json)
were entirely in the gravity refresh after mass exchange. Reduction
inputs and the measured birth and sink transfers agreed.

The [same-binary repeats](hybrid/REPEAT.md) used four ranks and one
worker each. The parent delivered 28,621,928, 28,658,112 and 28,652,624
source bytes. The threaded build delivered 28,710,584, 28,639,704 and
28,724,808. In all six, subtracting gravity refresh left 2,710,368 bytes.
Thus changing threads is unnecessary to produce the traffic discrepancy.

## Repeatable partitions for profiling

The [normal TreePM policy](../../../crates/cosmology/src/domain/evolve.rs)
uses observed time per unit of work for sufficiently long walks. The
partition can change between runs. The separate [counted experiment](hybrid/counted/PROTOCOL.md)
used the existing `TreePmBalance::Counted` throughout driver setup,
recovery, drift and refresh. It ignores wall time and uses a different
rule for the smallest walks. The experiment changes both together.

All [five policy tests](hybrid/counted/controls.json) and [eight MPI
comparisons](hybrid/counted/results.json) passed. Every counted layout
repeated sent bytes and reduction inputs across all 30 reported phases
(31 on restart), comparing one and two workers at fixed MPI size.
A second four-rank, one-worker run repeated them too.

| Counted experiment | Runs | All remote bytes | Source bytes | Of which gravity refresh |
|---|---:|---:|---:|---:|
| 2 ranks | 2 | 42,554,928 | 16,122,624 | 14,679,008 |
| 4 ranks | 3 | 75,662,856 | 28,618,512 | 25,908,144 |
| 3 ranks, restart | 2 | 40,731,224 | 12,278,312 | 11,224,808 |

The eighth run used normal profiling with four ranks and delivered
28,703,816 source bytes. All eight reproduced the original physical
files and clocks. The original traffic failures remain in the record.
The counted choice is scoped to the calling thread. Explicit field
policies still take precedence. The default load balancer is unchanged.

## Run one job

Use the [MPI example](../../../apps/openmhd-mpi/examples/cosmic-box-mpi.rs)
in a fresh directory per direct job. For example, request four CPUs
and 8 GiB for two ranks with two workers each. Keep other libraries
single threaded.

```sh
export RAYON_NUM_THREADS=2 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
mpiexec -n 2 ./cosmic-box-mpi --mpi-profile stars-zero-uv --dense 16 0.010101 1 run 0.678 1e-12 17 \
  --k08-bh 0.0101 4095 245 --particle-blocks 6e-14 8
```

For counted work replace `--mpi-profile` with `--mpi-profile-counted`.
Omit either prefix to disable measurement. For a restart, restore the
same checkpoint and histories before launch. The [launcher](sample.py)
uses [the original driver arguments](../particle-blocks/driver/case.py).
For counted runs, stage `sample.py` with its single literal
`"--mpi-profile"` replaced by `"--mpi-profile-counted"`.
The [reader](measure.py) checks the exact staged file and command.

The [profiler](../../../crates/mhd-parallel/src/peers/profile.rs)
collects data on the calling thread without adding MPI messages.
The current driver writes these records to standard output.

```text
MPI_BALANCE rank Measured|Counted
MPI_TEAM rank workers
MPI_PEAK rank VmHWM_bytes
MPI_PHASE rank invocations elapsed_ns calls peer_ns sent_words received_words reduction_input_words phase_name
```

Each word holds 64 bits. Remote deliveries include lengths and one
copy per remote recipient of a broadcast or gather. Local copies,
transport overhead and MPI internals are excluded. Reduction counts
are local inputs. A peer call can include waiting. Phases contain
their children, so adding them double counts time and traffic. Peak
memory includes process initialization. Zero means unavailable.

## Reproduce the evidence

Each independent case ran in a separate REANA job. The original
library enumeration and [34 library tests](evidence/parallel.json)
include the [three dedicated profiler tests](evidence/controls.json).
The library source was `dc2f5c04a`. The [parent](evidence/runs.json),
[threaded](hybrid/runs.json) and [counted](hybrid/counted/runs.json)
drivers were `2e17f6fb4`, `a83602cff` and `3755ec024`.
The [same-binary repeats](hybrid/repeats/runs.json) record their
original solver digests. An interrupted upload for the extra counted
repeat was resumed on the same workflow before execution.

Each driver job requested one CPU per worker, 8 GiB and a 900 s
limit. All ranks were local to one job. The containers reported
`nproc = 1` and `cpu.max = max 100000`. The timings are single
samples with uncontrolled CPU placement. Multi-node strong and weak
scaling and larger, uneven particle distributions remain untested.

Replay the stored archives with Python 3.10 or later from the repository
root. The hybrid comparison deliberately exits with status 1 when it
reproduces the failed payload limit. Compare its entire report as well.

```sh
set -eu
d=benchmarks/cosmology/source-profile
python3 -B "$d/measure.py" | cmp - "$d/results.json"
python3 -B "$d/layout.py" | cmp - "$d/layout.svg"
out=$(mktemp)
trap 'rm -f "$out"' EXIT
rc=0
python3 -B "$d/hybrid/compare_teams.py" > "$out" || rc=$?
test "$rc" = 1
cmp "$out" "$d/hybrid/results.json"
python3 -B "$d/hybrid/counted/compare.py" | cmp - "$d/hybrid/counted/results.json"
```
