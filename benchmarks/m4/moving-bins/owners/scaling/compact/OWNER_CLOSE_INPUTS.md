# Magnetic input stencils at MPI synchronization

`--owner-close-inputs` is an opt-in extension of the
[owner-held magnetic field](OWNER_CLOSE_FIELD.md) for irregular mixed
Lloyd timesteps. It sends vector potential A and cleaning scalar φ in
separate exchanges. The earlier option gathered both at every close
and sent them together to the wider stencil at the next opening.

## What a rank needs

* A cell owner reconstructs φ for its own cells. It needs the centre,
  quadratic fit samples and values used to construct the gas stencil.
* The vector limiter also needs gradients from the neighbours of
  face donors. Starting from the owned cells, two expansions through
  the periodic face graph give the gradient targets. The A exchange
  includes their centres and quadratic fit samples plus the gas stencil.
* Every receiver checks the ordered samples against the producer.
  Channel identifiers distinguish a vector from a scalar. The check
  includes the cell ordinal and the original floating-point bits.
  The accepted digest also binds the field and gas samples at the
  next opening.

The [subscription code](../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/predict/inputs.rs)
keeps the physical curl, ordered fit coefficients and cell numbering
unchanged. Each target uses the same limiter formula as before.

## Measurements

The [15 REANA cases](../../../../../../tests/reference/m3_owner_close_inputs/6628df3b93/)
use the [periodic irregular gas model](../../geometry/opening/README.md)
in code units with binary64, γ = 5/3, unit magnetic permeability and
no self-gravity. Lloyd corrections are limited to 0.1 times the sound
speed. Each complete history has 16 ticks of 2⁻²³ at 4³ or 2⁻²⁷ at 8³.
Closes occur at ticks 4, 8, 12 and 16. The following windows open at
ticks 5, 9 and 13.

Counts include local and remote samples, summed over ranks for one
exchange. Every close and reopening gave the same totals. The φ
gradient count equals the number of cells in the mesh. The earlier option
computed both gradients for every cell on every rank at closure.

| Cells | Ranks × workers | Previous samples per channel | A samples | φ samples | A gradients | φ gradients | Donors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 192 | 192 | 192 | 192 | 64 | 184 |
| 4³ | 4 × 2 | 256 | 256 | 256 | 256 | 64 | 235 |
| 4³ | 8 × 1 | 512 | 512 | 512 | 512 | 64 | 394 |
| 8³ | 4 × 2 | 2,048 | 2,048 | 2,020 | 1,980 | 512 | 1,165 |
| 8³ | 8 × 1 | 4,096 | 4,096 | 3,756 | 3,512 | 512 | 1,650 |

The [audit](close_inputs.py) checks received bytes at every tick and
on every rank. Each incoming A now costs 24 bytes and φ costs 8.
The previous close used 32 bytes per remote cell plus 113 bytes per
remote rank for the block header, seal and exchange framing.
Reopening formerly used 48 bytes per remote vector sample. That
record included both values, the cell ordinal and the tick.

The table covers all 16 ticks, including communication unrelated to the
magnetic inputs. The application counters exclude MPI protocol overhead
and agreement collectives. Driver times include startup and output.
Each run had its own REANA workflow.

| Cells | Ranks × workers | Prior bytes | Trial bytes | Saved bytes | Prior s | Trial s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4³ | 3 × 2 | 17,146,132 | 17,137,276 | 8,856 (0.052%) | 44.06 | 44.52 |
| 4³ | 4 × 2 | 18,717,964 | 18,703,324 | 14,640 (0.078%) | 27.34 | 12.11 |
| 4³ | 8 × 1 | 47,677,898 | 47,631,082 | 46,816 (0.098%) | 83.37 | 85.97 |
| 8³ | 4 × 2 | 162,242,188 | 162,161,468 | 80,720 (0.050%) | 138.57 | 157.44 |
| 8³ | 8 × 1 | 309,729,452 | 309,513,068 | 216,384 (0.070%) | 135.19 | 146.83 |

At 8³ on eight ranks the scalar stencil held 3,756 of the original
4,096 samples across ranks. Only 512 scalar gradients were needed.
The A stencil still reached every cell. Across the 16 ticks, the
reduction in total received bytes was 0.070%. The new route took longer
in four of the five individual pairs. The independent job placements
prevent a speedup claim. The geometry catalogue and physical curl fits
remain replicated.

### Where the bytes went on eight ranks at 8³

The old exchanges for A and φ accounted for 1,000,160 bytes. The new
ones accounted for 783,776 bytes, a **21.6%** reduction in this part
of the communication. The new exchanges were just 0.253% of total
received bytes. Per-tick advance counters include all work during
that tick, including the regular fluid update.

| Part of the trial | Ticks | Received bytes |
| --- | --- | ---: |
| Window starts | 1, 5, 9, 13 | 117,772,936 |
| Intermediate advances | 2, 3, 6, 7, 10, 11, 14, 15 | 143,531,264 |
| Synchronizing advances | 4, 8, 12, 16 | 33,907,956 |
| Checkpoint collection | All | 14,288,256 |
| Outside the measured steps | | 12,656 |
| Total | | 309,513,068 |

The first two groups account for 84.4% of received bytes. Separate
geometry, projection and halo traffic within those steps before
choosing the next optimization. No timing is attributed to a kernel
from the byte counts alone.

## Validation

Solver `6628df3b93` passed formatting and strict Clippy for the workspace
and MPICH build. The workspace passed 1,049 tests with the ten separate
release geometry cases ignored. All three MPI library tests passed.
The original local collector used Python 3.9 with an unsupported
`zip(strict=True)` option. Rechecking equal lengths explicitly recovered
all 15 saved receipts. No simulation or tolerance changed. The archived
audit uses Python 3.11 or later. All seven archive tests passed in a
separate REANA workflow with Python 3.11.6. They check build identity,
clock and native state, the previous MPICH build, sample counts, the
traffic breakdown, rollback and deliberate receipt corruption.

* Each of the five MPI pairs reproduced the serial history, including
  the checkpoint digest at each tick. The terminal checkpoints matched
  byte for byte. The previous MPICH build also matched after checking
  its binary identity and checkpoint seal separately.
* A two-rank checkpoint at tick 2 contained 32 pending cells. Resuming
  on four ranks reproduced the last 14 ticks and terminal file. The
  rejection tests moved 11 and 20 pending cells on three and eight
  ranks respectively.
* On four ranks the fault driver changed a finite sample in one channel
  at a time, both at close and at reopening. Each injection required
  collective rejection and rollback before the clean retry.
* The workspace tests cover missing and nonfinite samples, an idle
  rank, a narrower scalar stencil, reordered slots, the transition to
  common timesteps and restart.

This tests the transport of the same physical solution. It provides no
new convergence measurement or independent divergence experiment.
The [earlier cross-platform differences](STENCIL_OPEN.md#evidence-and-limits)
remain unresolved. Keep M3 open until the distributed geometry,
remaining synchronized state and repeated inter-node scaling pass.

## Reproduction

Run the archive checks from the repository root with Python 3.11 or
later. For fresh MPI comparisons, use the [build and run_gas function](STENCIL_OPEN.md#reproduction)
with four ranks and two physical cores per rank. The
[case driver](../../../../../../tests/reference/m3_owner_close_inputs/6628df3b93/inputs_case.py.txt)
records each REANA invocation.

```sh
python3 -B benchmarks/m4/moving-bins/owners/scaling/compact/test_close_inputs.py -v
result=$(mktemp -d)
run_inputs() {
    output_file=$1
    mesh_side=$2
    shift 2
    run_gas "$output_file" "$mesh_side" --stencil-open --compact-columns \
        --writer-rates --owner-gas-close --owner-close-matrix --owner-close-field "$@"
}
for n in 4 8
do
    side=""
    if test "$n" = 8
    then
        side=8
    fi
    run_inputs "$result/prior$n.bin" "$side"
    run_inputs "$result/trial$n.bin" "$side" --owner-close-inputs
    cmp "$result/prior$n.bin" "$result/trial$n.bin"
done
mpiexec -n 4 "$bin/moving-face-faults" direct owner-close-inputs
```
