# Cold gas that collapses to a plane

`zeldovich_wave_collapses` in `crates/galaxy-sim/tests/cosmic.rs` failed on Linux from the day it was added
([#520](https://github.com/arm2arm/openmhd-rs-/issues/520)). This page says why, what changed and what is still open.

A plane wave of gas and dark matter collapses in an expanding box with 32³ cells and 32³ particles.
The first shells meet at a = 1. The run ends at a = 1.5.

## Cause

At the collapse the cells are a hundred times wider than thick, and the gas falls onto them much faster than sound.
Four rules of the mesh motion `Flow` assume round cells or slow flow:

| Rule | What went wrong |
|---|---|
| Time step from the speed of sound | At a = 1 one step was several times longer than two neighbouring sites needed to meet |
| Steering to the centre of the cell at the speed of sound | Far too slow across a layer. Along the layer it pushed sites at a multiple of the speed of the gas |
| Sites closer than the radius of a round cell do not approach | In a stack all neighbours are that close, and what they ask for cancels. The two that are about to meet still do |
| Refused steps are repeated with half the time | Steps were refused only when a cell had lost all its mass or heat. Cells with a ten-thousandth of their mass went on |

Nearly empty cells then became very hot, the time step fell by many orders of magnitude, and in the end a step was refused at any length.

**The test passed on macOS and failed on Linux.** The passes on macOS from 24 to 26 December 2026 repeated 210 steps, and rounding decided
the rest. They also had 27% too little heat, which the test did not check. The earlier table in [the results](../README.md) comes from these runs.

## Change

The new motion `Collapsing` in `crates/galaxy-sim/src/gas.rs` differs from `Flow` in flat cells only, apart from the time step:

1. The step also ends before two neighbouring sites, or the gas of their cells, can meet (30% of that time).
2. Across a layer, a site is steered as fast as its neighbours come nearer.
3. Along a layer, it is steered as fast as the cells beside it move, not with the gradients in the thin cell.
4. Two sites count as close when they are closer than the layer is thick.

The collapse test uses this motion now. All other motions give the same bits as before.

## Independent solution

[reference.py](reference.py) solves both cases below in one dimension with layers of constant mass. It shares no code with the moving mesh.

| Layers | Gas alone, heat at t = 1.5 | With dark matter and gravity, heat at a = 1.5 |
|---:|---:|---:|
| 128 | 3.640e-3 | 1.078e-3 |
| 512 | 3.607e-3 | 1.057e-3 |
| 2048 | 3.596e-3 | 1.051e-3 |

Its kinetic energy at a = 0.5 is within 0.05% of the exact value 7.916e-4.

## Result of the collapse test

| Check at a = 1.5, or at a = 0.5 where stated | Result | Limit |
|---|---:|---:|
| Velocity of the dark matter, a = 0.5 | 0.08% | 1% |
| Velocity of the gas, a = 0.5 | 0.44% | 2% |
| Density of the gas, a = 0.5 | 0.12% | 3% |
| Heat in cold flow, a = 0.5 | 0.2% | 10% |
| Energy equation, open part over kinetic energy | 0.59% | 2% |
| Total momentum over the sum of its sizes | 5.5e-17 | 1e-6 |
| Heat, against 1.051e-3 of the independent solution | +6.9% (1.124e-3) | 15% |

No step was repeated in 277 steps. The test takes three minutes on half of a 48-core node; before, it stopped after 1.5 to 2 hours.
Runs with [24](rows/box-24-threads.txt) and [23](rows/box-23-threads.txt) threads print the same numbers.
All recorded runs used commit `575aa4c9d`, Rust 1.101.0 and one node of the cluster.

## A small collapse for every check

`crates/galaxy-sim/tests/sheet.rs` drops cold gas without gravity onto a plane, with 4 x 4 cells per layer. With 32 layers it takes
seconds without optimization, so every pull request runs it. With 128 layers and in the survey below it needs `--release`.

The error is that of the heat at the end. "Hottest" is the most heat per mass in any cell at any time, over the largest kinetic energy per
mass at the start. Values far above 1 are wrong.

| Layers | Cells across | Out of place | Sound | First layer | `Flow`: heat error | hottest | steps / refused | `Collapsing`: heat error | hottest | steps / refused |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 32 | 4 | 1e-6 | 1e-3 | 0.25 | -0.9% | 1.0 | 156 / 78 | +4.9% | 1.2 | 213 / 0 |
| 32 | 8 | 1e-6 | 1e-3 | 0.25 | -0.2% | 1.3 | 192 / 116 | +5.1% | 1.2 | 258 / 0 |
| 32 | 4 | 1e-6 | 1e-3 | 0.5 | -0.1% | 1139.2 | 196 / 163 | +5.0% | 1.2 | 185 / 1 |
| 32 | 4 | 1e-6 | 1e-4 | 0.25 | -0.4% | 15.2 | 150 / 50 | +4.9% | 3.7 | 200 / 1 |
| 32 | 4 | 1e-4 | 1e-3 | 0.4 | +0.1% | 6.2 | 119 / 3 | +5.3% | 1.2 | 242 / 0 |
| 32 | 4 | 1e-3 | 1e-3 | 0.25 | -0.7% | 2.4 | 110 / 1 | +5.3% | 11.2 | 370 / 4 |
| 32 | 4 | 1e-2 | 1e-3 | 0.25 | -2.1% | 1.0 | 100 / 0 | +3.0% | 1.1 | 233 / 0 |
| 32 | 4 | 1e-1 | 1e-3 | 0.25 | -3.4% | 0.9 | 94 / 0 | -2.6% | 0.9 | 99 / 0 |
| 32 | 4 | 3e-1 | 1e-3 | 0.5 | -1.1% | 0.9 | 90 / 0 | -1.1% | 0.9 | 91 / 0 |
| 64 | 4 | 1e-6 | 1e-3 | 0.25 | -1.1% | 1.3 | 432 / 451 | +1.6% | 1.4 | 497 / 6 |
| 64 | 4 | 1e-6 | 1e-4 | 0.5 | -1.5% | 176.1 | 490 / 553 | +1.6% | 8.7 | 489 / 4 |
| 64 | 4 | 1e-5 | 1e-3 | 0.4 | -1.2% | 6.2 | 335 / 281 | +0.4% | 1.3 | 544 / 3 |
| 64 | 4 | 1e-2 | 1e-3 | 0.25 | -1.9% | 1.4 | 170 / 0 | -1.1% | 1.3 | 373 / 4 |
| 128 | 4 | 1e-6 | 1e-3 | 0.25 | stopped | | 2561 / 5814 | -0.1% | 2.9 | 766 / 81 |
| 128 | 4 | 1e-6 | 1e-3 | 0.5 | -0.2% | 592.0 | 1119 / 1958 | -0.1% | 1.4 | 943 / 114 |
| 128 | 4 | 1e-3 | 1e-3 | 0.25 | -0.0% | 1.4 | 325 / 1 | -0.1% | 1.9 | 622 / 30 |

These are the numbers of [one survey on Linux](rows/survey.txt). "Out of place" is in units of the spacing. `Flow` stopped once and
repeated up to 1958 steps, and single cells got up to a thousand times too hot. `Collapsing` finished all sixteen cases with at most 114
repeated steps, and its heat error falls from 5% to 0.1% as layers are added. Which cases stop with `Flow` depends on rounding.
An earlier scan on macOS stopped in five. With irregular sites both motions work, and `Flow` needs about half the steps.
With 32 layers the final heat of `Flow` is closer to the reference wherever it finishes.

## What is still open

- The published cosmological boxes used `Flow`. None of them repeated a step, and their cells are not on a lattice.
  `Collapsing` has since passed the [comparison in such boxes](../motion/README.md) up to 64³, and new boxes use it.
- With 128 layers up to 12% of the steps are still repeated. In the worst case a single cell got 11 times too hot for a short time.
- The galaxy and disc programs keep their motions. Whether their time step needs the same limit has not been measured.
- Restart files know only `Fixed` and `Flow`.
- The new 32³ run was made on Linux only. The small collapse passed on Linux and macOS.

## To repeat

```sh
cargo test --release -p galaxy-sim --test cosmic --test sheet -- --nocapture
cargo test --release -p galaxy-sim --test sheet -- --ignored --nocapture
python3 benchmarks/cosmology/gas-box/collapse/reference.py sheet 128 512 2048
python3 benchmarks/cosmology/gas-box/collapse/reference.py expanding 128 512 2048
```

The limits for the heat (15% in the box, 8% and 2% on the plane) are new. They were set after trials of the method and before the
recorded runs. All older limits of the test are unchanged.
