# A periodic magnetic gas box with MPI and individual dark matter clocks

The opt-in driver advances short-range dark gravity on power-of-two
subintervals in ln(a). The starting acceleration of each particle sets
its bin. A short pair uses the faster bin and kicks both partners.
The particle mesh stays on the outer clock. The magnetic field, its
force and heat follow the gas. This experiment measures the carried
field in `galaxy-sim`. The [moving 3D MHD solver](../../../../../../crates/mhd-vector-pot/src/moving3)
has separate validation requirements.

```sh
mpiexec -n 3 cosmic-box-mpi --mpi-profile-counted \
    gas-magnetic-mpi-blocks cold.csv 8 0.0162 1 box 1e-14 0.0001 8
```

The arguments after the folder are the initial uniform comoving field
a²B along z in h G, η and the maximum bin. A bin of b gives 2ᵇ intervals.
The grouping factor is per axis. The first 8 combines the 128³ input
into 16³ gas cells and 16³ dark particles. See [the catalogue](run.py)
and [the inputs and limits](PROTOCOL.md). The worker uses one numerical
thread per process and the counted gravity partition.

## State and recovery

The [box driver](../../../../../../crates/galaxy-sim/examples/cosmic-box.rs)
keeps the existing shared-clock command and `FMPI0001` companion.
The new mode uses `FMPI0002`. Keep `motion.txt`, `restart.bin` and
`restart.field` together. The companion binds the parent state, the
magnetic controls, η and maximum bin. Ranks can change at a synchronized
restart. A trial works on a copy until the gas and dark state can commit
together. Depth exhaustion and a failure after dark drift must leave
the state usable. This costs a second copy of local trial data.
The test refuses adaptation and the particle clock for stars and sinks.
It uses fixed gas counts and excludes stellar sources.

## In-process controls

The [distributed integration tests](../../../../../../crates/galaxy-sim/tests/cosmic_magnetic_divided.rs)
exercise two outer intervals and explicitly reorder cells between them.
At η = 10⁻⁷, both 16³ reports place 4,084 dark particles in bin 0,
ten in bin 1 and two in bin 4. Each interval reports 15,260 short
pair kicks in bin 1 and 24,544 in bin 4 across sixteen fine intervals.
The two-rank sort moves 2,048 gas labels across owners. The uneven
three-rank sort moves 2,560. The 8³ cut also checks empty owners.
The per-sample maximum discrepancy is measured against the undivided
trajectory with denominator max(1, |reference|). It was zero at all four
samples in these controls. Bin zero matched a shared update exactly.
The rejection and retry tests checked the clock on every owner and
verified rollback on depth exhaustion and a magnetic failure.

The 36 [Rust controls](controls.json) include the 14 distributed
magnetic tests, six dark clock tests, eight identity tests, three
face and gas driver checks and five serial magnetic controls. The
serial collapse error fell from 4.91% to 1.48% between 16 and 32
cells per axis. The two normalized amplitude errors of the expanding
Alfvén wave fell from 0.048 and 0.063 to 0.012 and 0.015. These are
separate regression tests for the underlying solver.

## MPICH with a displaced lattice

The cold catalogue changes each x coordinate by −0.25 sin(2πx/50)
Mpc/h and leaves velocities unchanged. The nonuniform gravity makes
the adaptive schedule observable in just two gas steps. In this
experiment η = 10⁻⁴ and the depth limit is 8.

| Gas step | Final scale factor | Bin 0 | Bin 1 | Bin 2 | Finest intervals | Pair kicks in bins 1 and 2 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 0.01594064593791806 | 0 | 2,048 | 2,048 | 4 | 929,792 and 4,481,024 |
| 2 | 0.0162 | 1,024 | 3,072 | 0 | 2 | 2,906,112 and 0 |

The two final divergence ratios for the nonzero seed were 4.4482 × 10⁻⁸
and 4.4488 × 10⁻⁸. The first uses the trace of the fitted magnetic
gradient. The second sums arithmetic face-field fluxes and divides by
cell volume. Both use the volume-weighted normalization in the
[protocol](PROTOCOL.md). Both are undefined at zero field.

### Comparison and restart

[The 17 cases](cases.json) give [nine comparisons](comparison.json).
The six direct runs (two seeds on one, two or three ranks) and the two
seeded restarts (2 → 3 and 3 → 2) matched their respective single-process
physical records bit for bit. The binned populations and pair kick
counts also matched. Both restarts reproduced the native bytes, magnetic
companion and exported field of uninterrupted execution on the receiving
layout. With η = 1 and maximum bin zero the physical record also matched
the original shared-clock run. The two companion formats intentionally
identify different schedules. Every compared history had zero measured
difference after removing elapsed wall time and handling the undefined
zero-field ratios.

Changing η, changing the depth and requesting shared steps failed at
the motion check. Forging that label to agree with the new η still
failed the binary configuration check. Damaging a potential failed
the integrity check. All five rejections left the trial directory
unchanged.

### Seeded run, both gas steps combined

| Ranks | Rank | Owned | Peak field rows | Peak two-ring rows | Peak RSS (bytes) | Sent words | Received words | Seconds |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0 | 4,096 | 4,096 | 4,096 | 152,059,904 | 0 | 0 | 1.838172 |
| 2 | 0 | 2,048 | 2,560 | 3,072 | 150,020,096 | 1,345,832 | 1,121,652 | 1.018865 |
| 2 | 1 | 2,048 | 2,560 | 3,072 | 150,409,216 | 1,121,652 | 1,345,832 | 1.018853 |
| 3 | 0 | 1,024 | 1,584 | 2,224 | 106,614,784 | 1,365,801 | 1,215,749 | 0.743579 |
| 3 | 1 | 1,024 | 1,600 | 2,288 | 104,140,800 | 1,341,996 | 1,386,012 | 0.743567 |
| 3 | 2 | 2,048 | 2,560 | 3,072 | 105,603,072 | 1,258,992 | 1,365,028 | 0.743596 |

[Per-rank profiles](profiles.json) report logical binary64 payloads
excluding self copies, with reductions separate. Field and stencil
counts include ghosts. RSS covers the whole process including input.
The timed phase surrounds `Universe::step_dark_blocks`, including
the trial copy and gravity, gas and field updates. It excludes
catalogue construction and output. These are single observations
on one node. They do not establish a speedup or multi-node scaling.

## Scope and reproducibility

The earlier [external comparison](../../README.md) still misses three
of thirteen limits against AREPO. The two-step tests here leave
magnetic subcycling, adaptive cell counts, stellar feedback with a
live field and large-volume scaling open. The measured equality
applies only to these initial conditions and layouts.

[Replay instructions](REPLAY.md) · [Archive](records.tar.xz) ·
[Reduction receipts](receipts.json). The first build found a formatting
difference. On corrected source `68a316cbf` both builds passed workspace
formatting and all-target, all-feature Clippy. They compiled the
workspace test programs and the selected release executables. The
36 named Rust cases ran separately. One partial input transfer was
completed before starting its workflow.
