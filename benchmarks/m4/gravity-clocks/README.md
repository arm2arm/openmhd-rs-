# Individual gravity clocks on moving gas and dark matter

[Experiment plan](PLAN.md) · [Solver](https://github.com/arm2arm/openmhd-rs-/commit/99af73827b929c6ddcdd7b9b4d1079de725c5ec7) · [Run and build records](../../../tests/reference/m4_gravity_clocks/99af73827b/checks.json)

The three-level gravity update conserved impulse and reproduced
joint gas and particle restarts through a changing Voronoi contact
and repeated cell edits. **Gas momentum converged more slowly on
mixed gravity clocks.** Over two refinements of the contact,
the ratio of successive differences was 1.63 with mixed gravity
and 3.92 with uniform fine gravity. Dark matter gave ratios close
to four in both runs. We retain the uniform control while we
investigate the gas error. M4 remains open.

The [held-force experiment](held/README.md) subsequently recovered
a gas refinement ratio near four with the same number of solves.
It retains the original measurements below as controls.

The [algorithm](../../../docs/NUMERICS.md#pairwise-gravity-clocks-at-fixed-scale-factor)
uses the faster clock of each source and target. The solver groups
sources by bin and gathers from the same weights that deposited
the mass. The five force boundaries require **13 PM solves per
mixed block** and **five in the fine control**. Each block contains
four finest gravity steps, with separate gas caps of h and h/2.
Here h equals the block width divided by four.
This reference checks reciprocity. Timing and peak memory in a large
cosmological box remain unmeasured.

## Matched trajectories

All 18 runs used 64 live particles and a periodic 8³ force grid
at fixed scale factor one. The contact path prescribed the motion
of 27 magnetized cells. The other paths used gas velocities with
one Lloyd iteration, starting from 64 irregular cells. They followed
the same two split and merge cycles, 64 → 65 → 64 → 65 → 64.
Each midpoint restart reproduced the second half of its trajectory
and the final native checkpoint. Repeating each case on the other
node produced identical output.

The table reports final RMS Euclidean differences per object between
the two gravity schedules at the same gas resolution. Positions use
nearest periodic images. Gas entries refer to generator positions
and cell-integrated momenta, paired by persistent ID. Particle
velocity here equals specific canonical momentum. All quantities
use code units.

| Path | Blocks per interval | Gas position | Gas momentum | DM position | DM velocity |
| --- | ---: | ---: | ---: | ---: | ---: |
| contact | 1 | 0.0000e+00 | 2.0033e-07 | 4.7841e-09 | 1.6791e-06 |
| contact | 2 | 0.0000e+00 | 1.1558e-07 | 1.1971e-09 | 4.2141e-07 |
| contact | 4 | 0.0000e+00 | 5.7896e-08 | 2.9960e-10 | 1.0602e-07 |
| adaptive | 1 | 1.7935e-16 | 1.3311e-18 | 1.8555e-16 | 4.9395e-17 |
| adaptive | 2 | 2.5393e-16 | 1.6888e-18 | 2.7671e-16 | 1.2352e-17 |
| adaptive | 4 | 3.8549e-16 | 2.1432e-18 | 4.2859e-16 | 3.0960e-18 |
| boost | 1 | 1.8000e-16 | 3.0105e-18 | 1.9429e-16 | 1.3534e-16 |
| boost | 2 | 2.6921e-16 | 4.7583e-18 | 2.7684e-16 | 1.7764e-16 |
| boost | 4 | 3.7561e-16 | 6.5701e-18 | 4.2753e-16 | 3.1807e-16 |

## What changes under refinement

Refine both the gravity and gas timesteps. The entries below compare
the contact at the same final time 2H, where H = 1/256. With one
block per interval the shortest gravity step is H/4. The uniform
control at this spacing reproduced all 195 printed endpoint and
particle rows from the [previous CIC experiment](../adaptation/volume/work/force/live/README.md)
after aligning step numbers.

| Schedule | Refinement | Gas position | Gas momentum | DM position | DM velocity |
| --- | --- | ---: | ---: | ---: | ---: |
| Mixed | 1 to 2 | 0.0000e+00 | 1.0204e-07 | 3.9719e-09 | 1.3765e-06 |
| Mixed | 2 to 4 | 0.0000e+00 | 6.2588e-08 | 9.9351e-10 | 3.4530e-07 |
| Fine | 1 to 2 | 0.0000e+00 | 3.2951e-09 | 5.8520e-10 | 1.4702e-07 |
| Fine | 2 to 4 | 0.0000e+00 | 8.4119e-10 | 1.4636e-10 | 3.6740e-08 |

The gas momentum differences between schedules already appear at
H/4 in the four-block run. The prescribed contact occurs later,
at (3/8 + 1/2048) H. The first column compares different times as
the block count changes. The other two columns compare fixed times.
The early discrepancy makes the smooth interval before the contact
a useful next control. No single cause has been established.

| Blocks per interval | At first block | At H | At 2H |
| ---: | ---: | ---: | ---: |
| 1 | 8.9803e-08 | 8.9803e-08 | 2.0033e-07 |
| 2 | 2.1186e-08 | 4.9686e-08 | 1.1558e-07 |
| 4 | 5.2122e-09 | 2.8845e-08 | 5.7896e-08 |

## Energy and momentum

Each value is the signed change of gas total energy plus particle
kinetic energy plus deposited potential energy, with the particle
diagonal removed. The last column isolates potential jumps from
changing the cells. At four blocks per interval the adaptive
calculation had a net change of +4.8073 × 10⁻⁵ and an edit
contribution of +4.8130 × 10⁻⁵. Subtracting these leaves
−5.77 × 10⁻⁸. The contact calculation had no edits and retained
a change of about +4.66 × 10⁻⁴ at every resolution.

| Path | Blocks per interval | Mixed change | Fine change | Mixed edit contribution |
| --- | ---: | ---: | ---: | ---: |
| contact | 1 | +4.6626306e-04 | +4.6619805e-04 | +0.0000000e+00 |
| contact | 2 | +4.6603886e-04 | +4.6616584e-04 | +0.0000000e+00 |
| contact | 4 | +4.6609455e-04 | +4.6615756e-04 | +0.0000000e+00 |
| adaptive | 1 | +4.8072648e-05 | +4.8072648e-05 | +4.8130329e-05 |
| adaptive | 2 | +4.8072648e-05 | +4.8072648e-05 | +4.8130329e-05 |
| adaptive | 4 | +4.8072648e-05 | +4.8072648e-05 | +4.8130329e-05 |
| boost | 1 | +4.8098135e-05 | +4.8098135e-05 | +4.8129958e-05 |
| boost | 2 | +4.8098135e-05 | +4.8098135e-05 | +4.8129958e-05 |
| boost | 4 | +4.8098135e-05 | +4.8098135e-05 | +4.8129958e-05 |

The maximum absolute component of the net weighted force was
4.774e-15. The largest kick-work check was 2.036e-15,
including an independent check of particle kinetic energy. The
largest geometric closure residual was 2.868e-15. Final contact
branches each had 20 face births and 20 retirements, with deferred
flux at 12 changes. Independent integration of the three refinement
histories left no pending flux. Kick work balance alone does not
establish conservation of gravitational energy.

## Magnetic and frame checks

The three independent divergence maxima use the trace of the
cell-centred linear fit, finite-volume arithmetic face flux and
finite-volume limited reconstructed face flux, in that order.
The units are field per box length. Across the contact endpoints
the maxima were 4.095e-5, 7.143e-5, 1.488e-4.
Across both adaptive series the maxima were
1.179e-2, 1.511e-2, 1.640e-2. The minimum reported pressure
was 0.98149. These are diagnostics without a new
physical acceptance threshold.

The following table compares the adaptive path with its boosted
counterpart after transforming back to the original frame.
The boost is (1/4, −1/8, 1/16) and the PM grid stays fixed.
The elapsed time is only 4 × 2⁻²⁰. Gas momentum and particle
velocity differences persist under refinement. This test leaves
general frame invariance and sustained collapse unresolved.

| Gravity | Blocks per interval | Gas position | Gas momentum | DM position | DM velocity |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mixed | 1 | 6.1991e-17 | 3.0941e-13 | 6.9486e-17 | 2.9885e-11 |
| Mixed | 2 | 6.9993e-17 | 3.0941e-13 | 7.3603e-17 | 2.9885e-11 |
| Mixed | 4 | 6.6261e-17 | 3.0941e-13 | 8.4860e-17 | 2.9885e-11 |
| Fine | 1 | 5.5103e-17 | 3.0941e-13 | 7.3884e-17 | 2.9885e-11 |
| Fine | 2 | 7.7015e-17 | 3.0941e-13 | 5.8987e-17 | 2.9885e-11 |
| Fine | 4 | 8.1735e-17 | 3.0941e-13 | 5.9406e-17 | 2.9885e-11 |

## Reproduction

Use the [source revision](https://github.com/arm2arm/openmhd-rs-/tree/99af73827b929c6ddcdd7b9b4d1079de725c5ec7)
and build with Rust 2024. The Slurm runs used Rust 1.97.1, four
Rayon workers per trajectory and one thread for each BLAS library.
REANA used pinned Rust 1.85.1 for formatting, strict Clippy and
1,069 passing workspace tests. Slurm passed the same 1,069 and
the extra joint rollback test in release and test builds. Ten
large geometry cases have a [separate schedule](../../../docs/M5_GEOMETRY_RELEASE.md).

```sh
cargo build --locked --release -p cosmology --example adaptive-gravity
target/release/examples/adaptive-gravity blocks contact 1 4
cargo test --locked -p cosmology --example adaptive-gravity block
```

Replace `contact` with `adaptive` or `boost` and append `-fine` to
any name for uniform fine gravity. Use 1, 2 or 4 blocks per
interval. The last argument is the thread count. For Slurm, copy
the binary to an empty run directory as `gravity`, copy
[trial.sh](trial.sh) there, record the source commit in `revision`
and run `sha256sum gravity > gravity.sha256` and
`sha256sum trial.sh > trial.sha256`. Submit with
`sbatch trial.sh contact 1` from that directory.

From this directory at the report revision, use standard-library
Python 3.10 or later to replay the [archives](../../../tests/reference/m4_gravity_clocks/99af73827b)
and regenerate the tables.

```sh
python3 -B test_blocks.py -v
python3 -B analyze.py
```
