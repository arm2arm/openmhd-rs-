# Slow gravity forces on moving magnetic gas

[Plan](PLAN.md) · [Solver](https://github.com/arm2arm/openmhd-rs-/tree/84f1df0108f9cf27fa081cd130edf9ec315a7023) · [Build and run records](../../../../tests/reference/m4_gravity_clocks/84f1df0108/checks.json) · [Method](../../../../docs/NUMERICS.md#holding-a-slow-pair-force-until-its-next-update)

**Holding the force between slow gravity updates restored a refinement
ratio near four in two short tests.** At the finest spacing, the gas
momentum difference from uniform fine gravity fell by factors of
422 before the change of neighbours and 53 through it. The
[registered comparison](PLAN.md#integrity-and-interpretation) passed
on both paths. The combined energy change through the contact
remained about +4.66 × 10⁻⁴ in code units.

![Gas momentum difference falls with refinement in both comparisons. The total energy changes remain close.](momentum.png)

## What the two comparisons isolate

A periodic unit cube contains 27 magnetized gas cells and 64 live
dark matter particles. We use binary64, γ = 5/3, G = 1, unit magnetic
permeability, fixed scale factor one and an 8³ spectral PM field.
Gas uses volume integrals of the CIC weights. Particles use point
CIC. The prescribed trajectory changes neighbours at
(3/8 + 1/2048) H, with H = 1/256.

* **Prefix** stops at H/4. The gas schedule is identical across all
  nine trajectories. We checked 32 windows, 128 stage times, the
  actual cell and face commits and 1,920 mixed face exchanges in
  each run. Each comparison interval lasts H/8. Only gravity
  timing varies.
* **Contact** continues to 2H with intervals of length H. Both
  gas and gravity steps decrease under refinement. Each accepted
  trajectory has 20 face births and 20 retirements. The independent
  ledger includes 12 deferred contacts and closes with no pending
  flux. All three event refinements passed.

The [original method](../README.md) applies each interaction on the
faster of the source and target clocks. The held method samples at
exactly those same times. It applies the last sampled force on the
intervening steps and corrects the impulse when the next sample
arrives. This preserves the trapezoidal impulse for given samples.
The resulting trajectories can differ. The fine control samples
every interaction at each fine boundary. The two mixed schedules
require 13 PM solves per block and the fine control takes five.

## Distances from uniform fine gravity

Each entry is an RMS Euclidean difference per object at the same
time and gas resolution. Gas momentum is the cell integral, matched
by persistent ID. DM velocity is specific canonical momentum at
scale factor one. The reduction factor divides the original gas
difference by the held difference. It measures agreement with the
fine time integration on this grid. Spatial accuracy requires
separate evidence.

| Path | Blocks | Gas original | Gas held | Reduction factor | DM original | DM held |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| prefix | 1 | 3.11670e-09 | 3.35666e-11 | 92.85 | 3.27315e-09 | 2.78557e-09 |
| prefix | 2 | 1.77452e-09 | 8.39250e-12 | 211.44 | 8.22224e-10 | 6.96395e-10 |
| prefix | 4 | 8.84849e-10 | 2.09812e-12 | 421.73 | 2.07476e-10 | 1.74099e-10 |
| contact | 1 | 2.00332e-07 | 1.75122e-08 | 11.44 | 1.67914e-06 | 1.42963e-06 |
| contact | 2 | 1.15581e-07 | 4.37666e-09 | 26.41 | 4.21412e-07 | 3.57455e-07 |
| contact | 4 | 5.78956e-08 | 1.09332e-09 | 52.95 | 1.06022e-07 | 8.93610e-08 |

## Successive differences within each schedule

The ratios divide the difference between one and two blocks per
interval by the difference between two and four. A ratio of four
corresponds to second order over these three spacings. Both held
gas orders were about 2.035. The dark matter velocity orders were
both within 0.001 of two.

| Path | Gravity | Gas 1→2 | Gas 2→4 | Gas ratio | DM 1→2 | DM 2→4 | DM ratio |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| prefix | Original | 1.54116e-09 | 9.62667e-10 | 1.601 | 2.68281e-09 | 6.73118e-10 | 3.986 |
| prefix | Held | 3.87827e-11 | 9.46531e-12 | 4.097 | 2.30613e-09 | 5.76540e-10 | 4.000 |
| prefix | Fine | 3.28423e-11 | 7.81050e-12 | 4.205 | 2.87054e-10 | 7.17715e-11 | 4.000 |
| contact | Original | 1.02035e-07 | 6.25881e-08 | 1.630 | 1.37654e-06 | 3.45296e-07 | 3.987 |
| contact | Held | 1.49585e-08 | 3.64923e-09 | 4.099 | 1.18337e-06 | 2.95876e-07 | 4.000 |
| contact | Fine | 3.29514e-09 | 8.41185e-10 | 3.917 | 1.47020e-07 | 3.67404e-08 | 4.002 |

## Energy balance

Use the change in gas total energy plus particle kinetic energy
plus deposited potential energy, subtracting the particle diagonal.
The adaptive and boosted tests use the [original four intervals](../PLAN.md)
of length 2⁻²⁰, with two split and merge cycles on 64–65 moving
cells. The last column isolates potential jumps at the edits.

| Path | Blocks | Original ΔE | Held ΔE | Fine ΔE | Held edit contribution |
| --- | ---: | ---: | ---: | ---: | ---: |
| prefix | 1 | +7.1822272e-06 | +7.1865512e-06 | +7.1865564e-06 | +0.0000000e+00 |
| prefix | 2 | +7.1822971e-06 | +7.1863921e-06 | +7.1863934e-06 | +0.0000000e+00 |
| prefix | 4 | +7.1843278e-06 | +7.1863546e-06 | +7.1863550e-06 | +0.0000000e+00 |
| contact | 1 | +4.6626306e-04 | +4.6630900e-04 | +4.6619805e-04 | +0.0000000e+00 |
| contact | 2 | +4.6603886e-04 | +4.6619357e-04 | +4.6616584e-04 | +0.0000000e+00 |
| contact | 4 | +4.6609455e-04 | +4.6616449e-04 | +4.6615756e-04 | +0.0000000e+00 |
| adaptive | 1 | +4.8072648e-05 | +4.8072648e-05 | +4.8072648e-05 | +4.8130329e-05 |
| adaptive | 2 | +4.8072648e-05 | +4.8072648e-05 | +4.8072648e-05 | +4.8130329e-05 |
| adaptive | 4 | +4.8072648e-05 | +4.8072648e-05 | +4.8072648e-05 | +4.8130329e-05 |
| boost | 1 | +4.8098135e-05 | +4.8098135e-05 | +4.8098135e-05 | +4.8129958e-05 |
| boost | 2 | +4.8098135e-05 | +4.8098135e-05 | +4.8098135e-05 | +4.8129958e-05 |
| boost | 4 | +4.8098135e-05 | +4.8098135e-05 | +4.8098135e-05 | +4.8129958e-05 |

The normalized change below uses the absolute value of the initial
combined energy as denominator. The sum of both kick works and the
potential change leaves a positive residual at every spacing.
At four blocks per interval the held drift is 0.02133% of the
initial energy magnitude, within 7 × 10⁻⁹ code units of the fine
control. Both drifts persist under time refinement. The potential
jumps at cell edits account for most of the net change on the
adaptive path.

| Contact, four blocks | Gas work | Particle work | Potential change | ΔE / abs(E₀) |
| --- | ---: | ---: | ---: | ---: |
| Original | +1.2242119e-04 | +1.3546578e-03 | -1.0109845e-03 | +2.13227e-04 |
| Held | +1.2242067e-04 | +1.3546558e-03 | -1.0109120e-03 | +2.13259e-04 |
| Fine | +1.2242151e-04 | +1.3546501e-03 | -1.0109140e-03 | +2.13256e-04 |

## Motion and magnetic checks

For the first two paths below the reference is the fine gravity run
at the same resolution. The common-frame rows compare the held
adaptive run to its held boosted partner after removing the velocity
offset (1/4, −1/8, 1/16) and the corresponding displacement.
Use the nearest periodic image for positions. The adaptive run is
very short. Differences close to roundoff on this path provide
little evidence about the order of the method.

| Held vs. reference | Blocks | Gas position | Gas momentum | DM position | DM velocity |
| --- | ---: | ---: | ---: | ---: | ---: |
| adaptive | 1 | 0.0000e+00 | 7.7754e-19 | 0.0000e+00 | 4.1960e-17 |
| adaptive | 2 | 0.0000e+00 | 1.0075e-18 | 0.0000e+00 | 1.0491e-17 |
| adaptive | 4 | 0.0000e+00 | 1.4751e-18 | 8.6736e-19 | 2.6224e-18 |
| boost | 1 | 0.0000e+00 | 1.9346e-18 | 1.3932e-17 | 1.1647e-16 |
| boost | 2 | 3.4694e-18 | 2.7742e-18 | 1.3878e-17 | 1.6473e-16 |
| boost | 4 | 0.0000e+00 | 3.9699e-18 | 0.0000e+00 | 2.1701e-16 |
| common frame | 1 | 5.5103e-17 | 3.0941e-13 | 7.2434e-17 | 2.9885e-11 |
| common frame | 2 | 7.7093e-17 | 3.0941e-13 | 6.0597e-17 | 2.9885e-11 |
| common frame | 4 | 8.1735e-17 | 3.0941e-13 | 5.9451e-17 | 2.9885e-11 |

The divergence maxima at saved endpoints use the trace of the
cell-centred linear fit, arithmetic face flux and limited reconstructed
face flux. The last two divide the net oriented flux by cell volume.
Values have units of magnetic field per box length.

| Path | Gravity | Least squares | Arithmetic face | Limited face |
| --- | --- | ---: | ---: | ---: |
| prefix | Original | 3.67217e-05 | 6.68081e-05 | 1.48850e-04 |
| prefix | Held | 3.67220e-05 | 6.68081e-05 | 1.48850e-04 |
| prefix | Fine | 3.67220e-05 | 6.68081e-05 | 1.48850e-04 |
| contact | Original | 4.09462e-05 | 7.14325e-05 | 1.48850e-04 |
| contact | Held | 4.09447e-05 | 7.14255e-05 | 1.48850e-04 |
| contact | Fine | 4.09447e-05 | 7.14255e-05 | 1.48850e-04 |
| adaptive | Original | 1.17884e-02 | 1.51067e-02 | 1.64008e-02 |
| adaptive | Held | 1.17884e-02 | 1.51067e-02 | 1.64008e-02 |
| adaptive | Fine | 1.17884e-02 | 1.51067e-02 | 1.64008e-02 |
| boost | Original | 1.17884e-02 | 1.51067e-02 | 1.64008e-02 |
| boost | Held | 1.17884e-02 | 1.51067e-02 | 1.64008e-02 |
| boost | Fine | 1.17884e-02 | 1.51067e-02 | 1.64008e-02 |

Across all 36 trajectories, the largest norm of the change in the
volume-weighted magnetic mean from its initial value was 2.6490e-17.
The replay multiplies and sums the recorded binary64 field and volume
values as exact fractions in the unit box. Rounding each endpoint
before subtraction masked this small difference.
The minimum gas density and pressure were 0.83392 and 0.98149.
The largest absolute component of net force was 4.7740e-15,
the maximum kick-work error was 2.0361e-15 and the largest geometric
closure residual was 2.8684e-15. These diagnostics leave general boost
invariance and magnetic collapse open.

## Reproduction

Build [revision `84f1df0108`](https://github.com/arm2arm/openmhd-rs-/tree/84f1df0108f9cf27fa081cd130edf9ec315a7023) and follow
the [launch instructions](../README.md#reproduction) with this
directory's [runner](trial.sh). Each case uses four Rayon workers,
one BLAS thread and 10 GiB. Set `CASE_NODE` to the requested Slurm
node and `CASE_SLOT` to its index, 0 or 1. Repeat on the other node.

```sh
cargo build --locked --release -p cosmology --example adaptive-gravity
target/release/examples/adaptive-gravity blocks prefix-held 1 4
target/release/examples/adaptive-gravity blocks contact-held 4 4
```

Choose `prefix`, `contact`, `adaptive` or `boost` with no suffix,
`-held` or `-fine`, and 1, 2 or 4 blocks per comparison interval.
Slurm passed six focused release checks, 1,071 workspace tests and
two example checks. REANA passed formatting, strict Clippy and the
same workspace tests. Ten scheduled geometry cases have
[separate records](../../../../docs/M5_GEOMETRY_RELEASE.md).

Each run reproduced its midpoint restart and final native checkpoint.
Both nodes returned identical output in all 36 pairs. All physical
rows in the 18 repeated controls matched the [prior archive](../../../../tests/reference/m4_gravity_clocks/99af73827b).
The replay uses those rows with the two current checkpoint digests
and verifies the reconstructed bytes against both new run hashes.
The other 18 trajectories are stored in full.

From this directory at the report revision use Python 3.10 or later.
The figure alone needs Matplotlib.

```sh
python3 -B test_held.py -v
python3 -B study.py
python3 -B plot.py
```

The measured improvement applies to these short, fixed-scale-factor
trajectories. The held method needs storage for slow forces, preserves
the mixed solve count and still uses serial face ownership with Rayon.
The current default is unchanged. Spatial work balance, cost at
matched accuracy, owner migration and sustained collapse remain open.
