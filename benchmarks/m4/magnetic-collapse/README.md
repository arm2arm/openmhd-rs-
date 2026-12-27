# Collapse of a magnetised slab: results

24 December 2026. [PROTOCOL.md](PROTOCOL.md) fixed the limits before the 32³ runs.
**All limits pass.** Gas with a magnetic field collapses under its own gravity to 3.3 times
the mean density, on a mesh that follows the gas, while cells split and merge.

| At 32³, `flow adaptive` | Result | Limit |
| --- | --- | --- |
| Errors of density, velocity, pressure, field | 1.24%, 0.84%, 1.77%, 1.32% | ≤ 3% |
| Their orders from 8³ to 32³ | 2.17, 2.07, 2.03, 2.10 | ≥ 1.8 |
| The same errors over those without splits and merges | 0.99 to 1.03 | ≤ 1.10 |
| Change of the total energy over that of the potential energy | 0.067% | ≤ 1% |
| Smallest P/ρ^γ of any cell over its start | 0.92 | ≥ 0.7 |
| Largest change of an error with half the step, at 16³ | 0.21% | ≤ 10% |

Splits happen in every quarter of the run and merges in the second half, at each resolution. The 32³ run
made 12,096 splits and 1,064 merges. Its errors match those of the mesh without edits, which has 25% fewer cells
at the end. The test shows that edits do no harm here, not that they pay off.

Revision `37641f06`, one process with 70 threads. The 32³ runs took 8.3 hours with
edits and 4.8 hours without.

Build the program with the larger cell limit. The default build stops above 512 cells:

    cargo build --release --locked -p cosmology \
        --features large-geometry-budget --example jeans-refinement
    target/release/examples/jeans-refinement collapse 32 flow adaptive 320 3 THREADS

## All runs

The `through` runs, where gas streams through a mesh almost at rest, have no limit and are **not qualified**: at 16³ the
density error is 12% to 17%, and P/ρ^γ falls to 0.52 to 0.57 of its start. The protocol lists this and the failures at higher
contrast.

<!-- replay: python3 summary.py rows -->

| Sites | Mesh | N | Intervals | Density | Velocity | Pressure | Field | Energy | Least entropy | Splits | Merges | Cells | Steps |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| flow | adaptive | 8 | 80 | 24.896% | 14.812% | 29.571% | 24.265% | 5.713% | 0.795 | 186 | 72 | 626 | 160 |
| flow | adaptive | 16 | 160 | 6.579% | 3.406% | 8.321% | 6.567% | 0.144% | 0.837 | 1517 | 148 | 5465 | 322 |
| flow | adaptive | 16 | 320 | 6.578% | 3.401% | 8.339% | 6.571% | 0.145% | 0.702 | 1563 | 194 | 5465 | 640 |
| flow | adaptive | 32 | 320 | 1.235% | 0.844% | 1.767% | 1.318% | 0.067% | 0.922 | 12096 | 1064 | 43800 | 672 |
| flow | kept | 8 | 80 | 25.883% | 15.493% | 28.987% | 25.577% | 5.334% | 0.879 | 0 | 0 | 512 | 160 |
| flow | kept | 16 | 160 | 6.662% | 3.471% | 8.189% | 6.694% | 0.080% | 0.877 | 0 | 0 | 4096 | 320 |
| flow | kept | 32 | 320 | 1.235% | 0.852% | 1.762% | 1.275% | 0.086% | 0.976 | 0 | 0 | 32768 | 640 |
| through | adaptive | 8 | 80 | 38.070% | 22.037% | 40.636% | 36.494% | 6.402% | 0.630 | 435 | 302 | 645 | 320 |
| through | adaptive | 16 | 160 | 12.152% | 5.008% | 14.333% | 11.445% | 0.308% | 0.565 | 4890 | 3497 | 5489 | 664 |
| through | kept | 8 | 80 | 41.587% | 24.890% | 44.520% | 41.096% | 9.590% | 0.621 | 0 | 0 | 512 | 320 |
| through | kept | 16 | 160 | 17.376% | 6.763% | 18.391% | 17.027% | 1.789% | 0.517 | 0 | 0 | 4096 | 640 |

```text
flow
  density: order 2.167, finest 1.235%, over the kept mesh 1.000
  velocity: order 2.066, finest 0.844%, over the kept mesh 0.991
  pressure: order 2.032, finest 1.767%, over the kept mesh 1.003
  field: order 2.101, finest 1.318%, over the kept mesh 1.034
  energy 0.067%, least entropy over the initial one 0.9222
  8³: splits and merges per quarter 38+0, 15+0, 47+26, 86+46
  16³: splits and merges per quarter 242+0, 133+1, 277+13, 865+134
  32³: splits and merges per quarter 1860+0, 906+0, 2165+22, 7165+1042
VERDICT pass

STEPS largest change 0.21% (pressure) pass
```

## Repeat on 27 December 2026

Four `flow` cases at 8³ and 16³, all but the one with half the step, ran again from revision `f6bf0baea5` of the
current code, on another cluster. **All four agree with the archived runs.** The
numbers of steps, splits and merges are the same, and so is every printed digit of the final errors,
energy and entropy. The states differ in their last bits. [rerun.py](rerun.py) states the rule, and
[provenance.json](rerun-20261227/provenance.json) lists the runs. The 32³ runs were not repeated.

<!-- replay: python3 rerun.py rerun-20261227 -->

| Repeat | Cells, splits, merges | Largest relative change | Same bits | |
| --- | --- | ---: | --- | --- |
| collapse-flow-adaptive-16-160-3 | 5465, 1517, 148 | 0.0e+00 (density) | no | pass |
| collapse-flow-adaptive-8-80-3 | 626, 186, 72 | 0.0e+00 (density) | no | pass |
| collapse-flow-kept-16-160-3 | 4096, 0, 0 | 0.0e+00 (density) | no | pass |
| collapse-flow-kept-8-80-3 | 512, 0, 0 | 0.0e+00 (density) | no | pass |

## What this does not show

- Collapse in three dimensions, rotation, field lines along the collapse, shocks, cooling or sink particles.
- Contrasts above 3.3. Trials to 5 times the mean density stopped with a negative pressure or density.
- Individual clocks together with the collapse, or distributed memory.
