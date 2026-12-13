# Gas and dark matter in a periodic 3D box

**13 December 2026 UTC · fixed comoving gas sites, zero field, one clock**

The two components gravitate together. The early growth runs measure
linear modes. The [collapse runs](#first-crossing) follow the gas and
particle layers past the first change in their order. Both test
components of [C2](../../../docs/ROADMAP.md#c2--gas-and-magnetic-fields-in-an-expanding-box).
The [matched cosmological box](../../../docs/C1_PERIODIC_DARK_MATTER.md)
still fails. No run here has adaptive geometry, independent clocks or
magnetic evolution in an expanding universe.

![Growth errors and discrepancy between two estimates of gas work](../../../docs/images/c2_coupled_20261213/controls.png)

## What ran

The [serial driver](../../../crates/cosmology/examples/coupled/mod.rs)
advances gas by the fixed Cartesian Drift HLLD method and collisionless
matter by kick–drift–kick. Both see a single compensated TSC mesh plus a
reciprocal short-range tree. Gas contributes its cell mass at its centroid.
The [work diagnostic](../../../crates/cosmology/examples/coupled/budget.rs)
subtracts self terms and compares the gas energy gain with mass transported
through the potential difference at each face. It does not impose agreement
by a global energy correction. The [protocol](README.md) defines the clock,
units, EOS, tests and failure stops.

| REANA campaign | Outcome |
| --- | --- |
| [First attempt](../../../tests/reference/c2_coupled_box/017de8dcdf/original.json) | Six static and six expanding cases passed. At 16³ the warm 16-interval case exceeded the CFL bound before step one. The rejection stays in the archive. |
| [Amended tests](../../../tests/reference/c2_coupled_box/017de8dcdf/amended.json) | 17/17 on `017de8dcdf`. Retained twelve successful histories. Added 32 and 64 warm intervals and three static 16³ runs. |
| [Independent repeat](../../../tests/reference/c2_coupled_box/7cb8b2f6f0/report.json) | 17/17 on the shared driver `7cb8b2f6f0` in serial mode. Every CSV hash matched the first build. Three one-thread restarts reproduced the four-thread final checkpoint and subsequent samples on each build. |
| [Spacing](../../../tests/reference/c2_coupled_box/017de8dcdf/spacing.json) | 4/4 on the first binary at PM 64³. Changed the gas and particle counts together. |
| [Time, force and opening](../../../tests/reference/c2_coupled_box/017de8dcdf/refinement.json) | 8/8 on the first binary. Tested one more time halving, PM 96³ and 128³, and actual quadrupole grouping. |
| [Softening](../../../tests/reference/c2_coupled_box/b6d8eb52f5/softening.json) | 8/8 on `b6d8eb52f5`. Three historical CSVs matched. All three midpoint restarts reproduced their checkpoints and later samples. |

The five successful sets comprise 54 different REANA workflows. They
include the 17 repeated controls and three additional baseline repeats.
Across those workflows the maximum fractional component mass error was
2.63 × 10⁻¹³ and peak CFL usage was 95.79%. The archive
also preserves the [failed trace](../../../tests/reference/c2_coupled_box/017de8dcdf/rejected-trace.txt).
These comparisons do not determine an order of spatial accuracy.

## Static force and gravitational work

The 8³ offset case gave observed time orders 1.965 for gas and 2.000 for
particles from the final cosine coefficients at 4, 8 and 16 steps. Over
the 17 amended cases, the maximum component mass error was 9.05 × 10⁻¹⁴,
the net force norm stayed below 4.69 × 10⁻¹⁷ and the total momentum norm
below 1.49 × 10⁻¹⁸. The measured pressure ratio under homogeneous expansion
was 0.32768, consistent with the adiabatic factor $(0.25/0.3125)^5$.

For the static comparison below, every row uses 16 steps to time 0.04.
The work column is the magnitude of the cumulative discrepancy divided
by the magnitude of the cumulative face work. The energy column is the
maximum absolute total energy change divided by the initial gas energy.

| Gas cells and particles, each | PM | Work discrepancy | Energy fraction |
| --- | --- | ---: | ---: |
| 8³ | 32³ | 27.36% | 1.58 × 10⁻⁵ |
| 16³ | 32³ | 2.140% | 2.00 × 10⁻⁶ |
| 16³ | 64³ | 2.155% | 1.21 × 10⁻⁶ |
| 32³ | 64³ | 0.0160% | 2.53 × 10⁻⁷ |

At 8³ the θ = 0.3 control never used a multipole. At 16³ and PM 32³,
θ = 0.3 and 0.5 reached 28 and 48 accepted groups per evaluation,
respectively. The largest relative change of a final cosine coefficient
against the fully opened calculation was 2.05 × 10⁻⁹ or less. This is
one short smooth test. It provides no per-particle error bound for haloes.

## Growth in the expanding box

The [independent two-fluid reference](review.py) starts from unit
growth and unit logarithmic derivative. The Einstein–de Sitter box
expands from 0.25 to 0.3125. The initial density contrast is 0.001.
At 8³ and 16³ the largest amplitude errors on PM 32³ were 0.389% for
gas and 0.149% for dark matter, both below the 2% limits. The two
components respond differently to resolution.

For the near-pressureless mode the following signed values measure
100 times the simulated growth divided by the unsoftened reference,
minus 100. Softening stays fixed at 1/16 of the box.

| Count per component | PM | Intervals | Gas | Dark matter |
| --- | --- | ---: | ---: | ---: |
| 16³ | 64³ | 8 | −0.12360% | −0.14675% |
| 16³ | 64³ | 16 | −0.12132% | −0.14448% |
| 16³ | 96³ | 8 | −0.10768% | −0.14886% |
| 16³ | 128³ | 8 | −0.10533% | −0.14869% |
| 32³ | 64³ | 8 | −0.13900% | −0.14369% |
| 32³ | 64³ | 16 | −0.13672% | −0.14141% |
| 32³ | 96³ | 8 | −0.13832% | −0.14315% |
| 32³ | 128³ | 8 | −0.13607% | −0.14339% |

At 32³, doubling the step count or changing PM 96³ to 128³ changes
growth by less than 0.0023% for either component. These variations
leave most of the discrepancy in place, motivating the next comparison.

## How the spline scale affects the result

The [independent estimate](SOFTENING.md) uses the Fourier transform
of the spline density and the two pressureless Einstein–de Sitter
growth laws. The simulation includes a small nonzero gas pressure.
We kept the original unsoftened two-fluid comparison as the accuracy
test. The [eight workflows](../../../tests/reference/c2_coupled_box/b6d8eb52f5/softening.json)
passed the registered checks. The pressureless estimate explains one contribution to the error.

![Measured gas and particle growth against the pressureless spline prediction](../../../docs/images/c2_coupled_20261213/softening.png)

| Softening / box side | Pressureless prediction | 16³ gas | 16³ dark matter | 32³ gas | 32³ dark matter |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1/16 | −0.13888% | −0.10533% | −0.14869% | −0.13607% | −0.14339% |
| 1/32 | −0.03526% | −0.17581% | +0.00361% | −0.03151% | −0.04008% |
| 1/64 | −0.00885% | −0.88225% | +0.16450% | −0.16418% | +0.02052% |

For each row PM is 128³ and the mode evolves over eight identical log
intervals. At 32³ with ε = 1/32 and 16 intervals, the errors were
−0.02915% and −0.03772%. At the coarser 16³ sampling the gas error
**increased** at the smaller scales. At 32³ the finest force scale also
worsened the gas result. Spline filtering predicts much of the original
deficit at 32³. It cannot explain the full change with sampling.

Keep the unchanged default of 1/16 for the original controls.
The next comparison should vary the relative offset between gas
sites and particles and their number densities independently, with
a direct short-force reference. Quantify how much the discrete forces
of one species alter the other before choosing a rule for adaptive
softening. These small linear results do not resolve the failures of
the 50 Mpc/h dark matter comparison.

To set the comoving softening for this example, put the option after
the opening angle, before any resume directive.

```sh
coupled-box --threads 8 mode 32 128 8 0 --softening 0.03125 > steps.csv
coupled-box --threads 1 mode 32 128 8 0 --softening 0.03125 resume middle.chk > resumed.csv
```

The same scale is checked at restart. Run each case in a fresh directory.

## Two-node comparison

The [MPI driver](../../../apps/openmhd-mpi/examples/coupled-box-mpi.rs)
uses Peano–Hilbert ownership of shared face work and partitions reciprocal
tree interactions. Rank zero evaluates the periodic mesh force and mesh
potential. Cell, particle and tree storage are replicated. The [comparison
protocol](slurm/README.md) covers serial, 2, 4 and 96 ranks, eight ranks
with twelve threads each, and 2 → 4 and 96 → 8 rank restarts at step four.
It checks every conserved gas integral divided by its reference cell mass
and each periodic particle position and canonical momentum component.

Both two-node jobs passed all seven layouts or continuations. The
maxima below include the intermediate and final comparisons and both
layout changes. The independent archive check also compares every
recorded scalar to the REANA history, resetting interval diagnostics
at the initial sample of a restart.

| Case on `7cb8b2f6f0` | Gas maximum | Particle maximum | Maximum scalar difference vs REANA |
| --- | ---: | ---: | ---: |
| [Static offset](../../../tests/reference/c2_coupled_box/7cb8b2f6f0/mpi-offset.json.gz) | 3.59 × 10⁻¹⁶ | 2.60 × 10⁻¹⁸ | 1.55 × 10⁻¹⁶ |
| [Growing mode](../../../tests/reference/c2_coupled_box/7cb8b2f6f0/mpi-mode.json.gz) | 9.60 × 10⁻¹⁹ | 5.01 × 10⁻¹⁹ | 1.79 × 10⁻¹⁷ |

| Case | Ranks × threads | Max rank time | Slurm step | Peak/mean face work | Peak/mean covered pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Static offset | 96 × 1 | 1.60 s | 7.18 s | 1.188 | 1.539 |
| Static offset | 8 × 12 | 1.14 s | 37.51 s | 1.010 | 1.394 |
| Growing mode | 96 × 1 | 1.55 s | 7.18 s | 1.188 | 1.487 |
| Growing mode | 8 × 12 | 1.10 s | 37.36 s | 1.010 | 1.015 |

The 96 × 1 and 8 × 12 runs received 360.7 MB and 26.5 MB of aggregate
recorded face traffic respectively in each case. This counter excludes
the force reductions and MPI overhead. The hybrid runs spent less time
inside the measured solver. Slurm launch and teardown dominated the
short steps. Slurm also warned about the 12-thread steps within a
single-CPU-per-task allocation. The driver verified disjoint 12-core
bindings and 48 active cores on each node. Measure sustained workloads
and separate allocations before selecting a default. These 8³
comparisons cannot establish production scaling.

## Reproduce the review

Use the [original](../../../tests/reference/c2_coupled_box/017de8dcdf/checks.json)
and [shared-driver](../../../tests/reference/c2_coupled_box/7cb8b2f6f0/checks.json)
build receipts for exact commands, test profiles and workflow identifiers.
The [scale comparison build](../../../tests/reference/c2_coupled_box/b6d8eb52f5/checks.json)
adds one new argument and restart test to each applicable package,
giving 35 release tests and 14 MPI package tests. The Newton evidence
uses the earlier `7cb8b2f6f0` executable. All three sources passed formatting
and strict Clippy. At each source the optimized workspace test profile
retained debug assertions and overflow checks. It passed 850 tests with
ten expensive dynamic geometry tests ignored. All ten passed separately
in release mode. The earlier shared driver passed 34 release tests and
13 MPI package tests. These totals overlap. The [spacing](SPACING.md) and [time and force](REFINEMENT.md)
checks have their own protocols. Use Python 3, NumPy and SciPy to
reconcile downloaded workflows, and Matplotlib for the figure.

```sh
cd benchmarks/cosmology/coupled-box
python3 review.py "$FIRST" "$FIRST/amended.json" --amendment --expanded
python3 review_spacing.py "$FIRST" "$FIRST/spacing.json"
python3 review_refinement.py "$FIRST" "$FIRST/refinement.json"
python3 review.py "$SECOND" "$SECOND/c2-report.json" --expanded
python3 review_softening.py "$THIRD" "$THIRD/eps-base.json"
python3 review_softening.py "$THIRD" "$THIRD/softening.json" --complete
python3 archive.py
python3 plot.py
```

FIRST, SECOND and THIRD identify the three local workflow directories. The last
two commands use only the committed records. [Scalar histories](../../../tests/reference/c2_coupled_box/trajectories.json.gz)
and [softening histories](../../../tests/reference/c2_coupled_box/b6d8eb52f5/softening.csv.json.gz)
are stored once per case in each study. Checkpoint hashes and native comparator errors
are retained. Repeating the full-state comparisons requires native files
or new runs.

For the subsequent scale, collapse and work comparisons, run
[`python3 archive_coupled.py`](archive_coupled.py) in the same directory.
It verifies the release and protocol identities, checks the stored
histories against their digests, and recomputes growth, crossing,
work and rejection diagnostics. The expected inventory is 21 complete
and eight rejected workflows. A clean archive check includes the
rejections. It does not qualify the experimental work source.

## Fixed-grid growth at 64 cells per axis

[All three growth controls](../../../tests/reference/c2_coupled_box/7e65652123/scale64.json)
passed on REANA. Each used 262,144 gas cells and 262,144 particles,
a periodic 128³ TSC mesh, individual short-range pairs in a reciprocal
octree, and a common clock from a = 0.25 to 0.3125. Fields stayed zero.
The gas sites were fixed. Errors below are signed relative to independent
unsmoothed two-fluid growth. The left panel uses the simpler cold law.

![Growth histories and errors against theory](../../../docs/images/c2_coupled_20261213/scale64.png)

| ε | Steps | Gas error | Dark matter error | Elapsed s | Peak RSS GiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1/32 | 8 | −0.03768% | −0.03886% | 586.3 | 8.93 |
| 1/32 | 16 | −0.03532% | −0.03650% | 1,318.8 | 8.94 |
| 1/64 | 8 | −0.01040% | −0.01265% | 1,088.6 | 9.05 |

At ε = 1/32, halving the step changed both amplitudes by less than
0.00237%. The maximum component mass discrepancy was 5.96 × 10⁻¹²
relative, with total momentum below 1.30 × 10⁻²¹ in code units. The
peak energy defect was below 1.32 × 10⁻⁶ of initial gas energy. It
increased with time refinement. The phase and energy accounting
checks passed. The busiest force evaluation covered 475,189,248
short-range pairs. Timings are separate eight-core jobs on shared
hardware. These runs test early growth only.

At ε = 1/64 the absolute gas error fell from 0.16418% at 32³ to
0.01040% at 64³. At ε = 1/32 the eight-step gas error instead rose
from 0.03151% to 0.03768%. Against the pressureless spline prediction
the last row differs by −0.00276% and −0.00380%, respectively.
Keep the softening choice explicit. The setting with the smallest
error here need not work at another mass resolution.

The [capacity correction](SCALE64.md) uses the existing opt-in geometry
budget. The [three 32³ repeats](../../../tests/reference/c2_coupled_box/7e65652123/repeats32.json)
matched the original scalar histories and all six sealed state payloads
after [binary identity verification](CHECKPOINTS.md). The default size
limit stays at 32³. To reproduce the plot from the [stored histories](../../../tests/reference/c2_coupled_box/7e65652123/scale64.csv.json.gz),
run `python3 benchmarks/cosmology/coupled-box/plot_scale64.py`.

## Restart from a saved large grid

All three [fresh REANA continuations](../../../tests/reference/c2_coupled_box/7e65652123/restart64.json)
passed their [registered comparisons](RESTART64.md) on `7e65652123`.
Each file contains both species in 60,817,982 bytes. Each resumed
row at the midpoint reproduced all state diagnostics, with only the
eight per-step diagnostics reset. Every following row and the complete final
checkpoint matched the uninterrupted run byte for byte.

| ε | Resumed at step | Total steps | Equal subsequent rows | Runtime, eight cores |
| ---: | ---: | ---: | ---: | ---: |
| 1/32 | 4 | 8 | 4/4 | 655.9 s |
| 1/64 | 4 | 8 | 4/4 | 324.1 s |
| 1/32 | 8 | 16 | 8/8 | 593.6 s |

Use `python3 benchmarks/cosmology/coupled-box/review_restart64.py`
to recheck the archived records. With downloaded native files in RUNS,
add `--bundle "$RUNS" output.zip` to package the original Linux
executable, case arguments, three histories, six state files, guide
and checksums. The [new rolling checkpoint options](SEGMENTS.md)
require a new build. Retain the original binary for these six files.

## Rolling MPI restart

The [fresh MPI processes](../../../tests/reference/c2_coupled_box/1a34017243/segments.json.gz)
on REANA used an 8³ smooth mode with eight total steps. On two
ranks `--checkpoint-steps 2 --stop-at-step 3` stopped one step
after a scheduled save. A new process resumed that accepted state
on four ranks, changing the checkpoint interval to three. Every
force call, pair count and face solve matched the required inventory.
The [full-state comparisons](review_segments.py) passed at all three
outputs on this build. The clock and endpoint are independent of
the output schedule.

| Step | File | Max gas difference per unit mass | Max particle difference |
| ---: | --- | ---: | ---: |
| 4 | middle.chk | 4.50 × 10⁻¹⁹ | 2.13 × 10⁻¹⁹ |
| 6 | restart.chk | 4.50 × 10⁻¹⁹ | 2.66 × 10⁻¹⁹ |
| 8 | end.chk | 1.82 × 10⁻¹⁶ | 3.04 × 10⁻¹⁹ |

Use `python3 benchmarks/cosmology/coupled-box/review_segments.py`
to recheck the archived trajectories and comparisons. See the
[batch guide](SEGMENTS.md) for the new options. Rank changes use
the same executable, shared files and replicated state.

The [test receipts](../../../tests/reference/c2_coupled_box/1a34017243/checks.json)
for `1a34017243` cover formatting, strict Clippy, 851 passing
workspace tests with overflow checks and debug assertions and ten
geometry tests run separately in release mode. All ten passed.
The 46 release tests, 21 MPI-package tests, the MPI example's
11-test preflight and the debug restart also passed. Counts overlap.

## First crossing

![The particle layers change order as the central gas density and entropy increase](../../../docs/images/c2_coupled_20261213/sheet.png)

[Replot the sheet](plot_crossing.py) with Python, Matplotlib and NumPy.

[All four REANA runs](../../../tests/reference/c2_coupled_box/7e65652123/crossing.json)
passed their [registered diagnostics](CROSSING.md) between a = 0.25
and 0.625. Both 192-step cases reproduced the subsequent samples and
final checkpoint from a one-thread restart. [Transverse means and
step histories](../../../tests/reference/c2_coupled_box/7e65652123/crossing.csv.json.gz)
retain the initial particle labels. The following values use 384 steps.

| Number per species | First layer reversal in a | Final gas peak / mean | Central K at a = 0.31212 / initial K | Final K / initial K |
| --- | ---: | ---: | ---: | ---: |
| 8³ | 0.487888 | 2.6765 | 1.2232 | 6.1679 |
| 16³ | 0.446152 | 4.7478 | 1.1469 | 3.4064 |

Halving the step shifts the first reversal by at most 7.70 × 10⁻⁷
in a and the final peak density by at most 0.000351%. Spatial sampling
changes both substantially. The cold continuum fold at a = 0.4 is
earlier than reversal of the two finite, labelled layers. The central
entropy proxy K increases well before that fold.

**The energy error remains large.** At 8³ and 16³ the peak energy defect
after expansion work is 3.510 and 1.133 times the *initial gas energy*.
The 16³ endpoint defect is 2.0132 × 10⁻⁵ in code units. Gas kicks
supply 1.1285 × 10⁻⁴ and face transport accounts for 9.2697 × 10⁻⁵.
Their difference, 2.0156 × 10⁻⁵, nearly explains the defect. Refining
time alone does little. The accounting check independently recovers
the residual to 3.53 × 10⁻¹⁹. It places no smallness requirement on
that residual. Keep the energy and shock-accuracy decisions open.

[Release checks](../../../tests/reference/c2_coupled_box/7e65652123/checks.json)
for this branch cover 851 workspace tests, all ten separately scheduled
geometry tests, the debug restart, 39 release tests and 17 in the
separate MPI package. Counts overlap. Two earlier revisions each had
a [compilation failure](../../../tests/reference/c2_coupled_box/7e65652123/failed-builds.json)
in a test of the geometry limit. The corrected test formats the boxed
error before checking the hint.

## Two-node first crossing

[Slurm 1716](../../../tests/reference/c2_coupled_box/7e65652123/mpi-sheet.json.gz)
repeated the 8³ + 8³, 192-step, velocity-work control with the
[separate MPI build](slurm/SHEET.md) after the seven example tests
passed on the compute node. Serial, 2, 4 and 96 ranks and restarts from
2 to 4 and 4 to 96 ranks reproduced the same reversal at a = 0.4878873934
and central entropy ratio 6.167793696. The largest absolute differences
in the native middle and final checks were 1.31 × 10⁻¹⁵ for gas in
units of the reference cell mass and 5.56 × 10⁻¹⁷ for particles.
All 3,014,784 covered pairs and 589,824 conservative face evaluations
were accounted for in the full 96-rank run. Peak/mean work was 1.1875
for face rows and 1.6912 for covered pairs.

The serial execution took 33.2 s, two ranks 46.8 s, four ranks 64.0 s
and 96 ranks 71.1 s. The mesh and particles remain replicated and the
PM calculation runs on rank zero. This tiny problem slows down across
ranks. These comparisons preserve the same physical energy defect.
[Recheck the histories](slurm/review_sheet.py) with
`python3 benchmarks/cosmology/coupled-box/slurm/review_sheet.py`.
The [compressed CSVs](../../../tests/reference/c2_coupled_box/7e65652123/mpi-sheet.csv.json.gz)
and rank summaries are portable. Repeating the full native state
comparison needs the checkpoints on Newton.

## Gravitational work and positivity

The [optional face work](FACE_WORK.md) on `787eb7e4e3` **failed**
its [collapse comparison](../../../tests/reference/c2_coupled_box/787eb7e4e3/work.json).
The five smooth and static controls passed, including three restarts.
The two original 192-step histories repeated byte for byte. All four
face-work crossings failed the primitive-state check. The last accepted
density stayed positive and the minimum pressure approached zero.
The [full and partial histories](../../../tests/reference/c2_coupled_box/787eb7e4e3/work.csv.json.gz)
retain the state before rejection. No fallback or pressure floor was used.

| Per species | Last step, 192 / 384 | Last accepted a | Minimum pressure, 384 | Thermal energy / adiabatic bound, 384 |
| --- | ---: | ---: | ---: | ---: |
| 8³ | 96 / 192 | 0.395285 | 8.38 × 10⁻⁹ | 0.3571 |
| 16³ | 123 / 246 | 0.449646 | 1.66 × 10⁻⁸ | 1.1190 |

The two clocks stop at the same accepted scale factor for each spatial
resolution. In all four partial histories, summed absolute per-step gas
work discrepancies stayed below 1.92 × 10⁻¹⁶. Exact agreement of those
two work estimates cannot ensure positive thermal energy.

The [post-failure diagnostic](review_face_work.py) compares the sum of
plane pressures with the sum of K₀ times each plane's mean density
to the power γ. Constant initial entropy and convexity make the latter
a lower bound on the pressure sum for gas whose entropy never decreases.
At 8³ even redistribution at fixed density, momentum and total gas
energy cannot restore that bound at the last accepted state. At 16³
the aggregate bound holds but the layer next to the central pair falls
below 0.53% of its initial K. This requires a joint test of the momentum
source, mass transport and spatial force resolution. Keep the default
and the experimental source distinct. Neither qualifies a physical
shock.

### Force smoothing did not repair the pressure failure

Eight [paired diagnostics](WORK_SPACING.md) changed only the length ε
at 192 steps. The [measured comparison](../../../tests/reference/c2_coupled_box/787eb7e4e3/work-spacing.json)
also includes the two ε = 1/16 pairs above. The default completed all
six 192-step cases and passed their original crossing diagnostics.
Every face-source run stopped at the primitive-state check.
The table reports the last accepted a and the smallest plane K
at a = 0.312116 relative to the initial value for this source.

| ε | 8³ last a | 8³ early K | 16³ last a | 16³ early K |
| --- | ---: | ---: | ---: | ---: |
| 1/8 | 0.367977 | 0.573 | 0.526340 | 0.856 |
| 1/16 | 0.395285 | 0.543 | 0.449646 | 0.777 |
| 1/32 | 0.362746 | 0.389 | 0.568104 | 0.778 |

The baseline velocity source had a minimum early plane K between
0.967 and 0.977 times its initial value. Even at ε = 1/8, its peak
energy discrepancy reached 1.388 and 0.322 times the initial gas
energy at 8³ and 16³. Do not select softening by the time of failure.
The [new histories](../../../tests/reference/c2_coupled_box/787eb7e4e3/work-spacing.csv.json.gz)
and [release checks](../../../tests/reference/c2_coupled_box/787eb7e4e3/checks.json)
belong to `787eb7e4e3`. Strict Clippy, 851 workspace tests with
overflow checks and assertions, ten separate geometry cases, a debug
restart, 41 release tests and 19 MPI-package tests passed. These sets
overlap. The numerical work-source verdict is failed.

Reconcile the downloaded release in a directory named by WORK.
The first command writes the rejected decision and exits with status 1.

```sh
python3 review_face_work.py "$WORK" "$WORK/work.json"
python3 review_work_spacing.py "$WORK" "$WORK/work-spacing.json"
```

## Gravity reconstructed from the recorded states

The [96 independent Newton replays](../../../tests/reference/c2_coupled_box/787eb7e4e3/layers.json.gz)
passed the [registered checks](slurm/LAYERS.md) in job 1718, using
48 separate CPU cores on each node. The counts of covered short-range
pairs matched exactly. Rebuilding the 3D catalogue from the plane means
reproduced the particle acceleration inferred from the recorded kicks
to 8.80 × 10⁻¹⁰ in absolute code units. Maximum discrepancies in
energy, net force and transverse acceleration were 2.83 × 10⁻¹⁵,
2.75 × 10⁻¹⁷ and 4.23 × 10⁻¹⁶ respectively.

The table shows mass-weighted relative RMS differences for the gas
on the experimental work histories at a = 0.312116. The first
comparison replaces the discrete transverse sampling by uniform
planes. The second integrates gas sources and targets through the
cell widths starting from those planes. The third compares the
applied 3D acceleration with a centred difference of its self-excluded
potential. The first two effects can cancel. The last column compares
the 3D measurement directly with the volume-averaged layer model.

| Side | ε | 3D to planes | Planes to slabs | 3D to potential difference | 3D to slabs |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 1/8 | 0.029% | 4.290% | 14.932% | 4.266% |
| 8 | 1/16 | 0.305% | 7.583% | 24.193% | 7.298% |
| 8 | 1/32 | 11.544% | 14.575% | 28.117% | 4.564% |
| 16 | 1/8 | 0.035% | 1.074% | 3.860% | 1.081% |
| 16 | 1/16 | 0.032% | 1.956% | 6.977% | 1.970% |
| 16 | 1/32 | 0.136% | 3.611% | 11.907% | 3.480% |

This measures sensitivity to the force model. Replacing the gas
acceleration alone by a discrete gradient could break reciprocity
with the particles. Keep that substitution out of the integrator.

The first [preflight](../../../tests/reference/c2_coupled_box/787eb7e4e3/layers-preflight.json)
stopped job 1717 before any replay. The new reference integral normalized
the second primitive on the wrong side of the periodic seam. Revision
`27988fff92` corrected the sign, tested both sides of the seam and
kept the original tolerance. All 12 Newton tests and the overlapping
44 REANA release tests passed. Recheck the archive from the repository
root with `python3 benchmarks/cosmology/coupled-box/slurm/review_layers.py`.

## Where the thermal energy went

[Newton 1719](../../../tests/reference/c2_coupled_box/787eb7e4e3/kicks-summary.json)
replayed 1,424 accepted states on 96 cores, including all 96 earlier
measurements byte for byte. Across the 1,412 intervals, the inferred
face work agreed with the simulation to 4.46 × 10⁻¹⁸. The measured
energy source agreed to 1.04 × 10⁻¹⁷. The minimum reconstructed gas
pressure after transport and before the last kick was positive at
2.66 × 10⁻⁸. This covers the accepted intervals only.

The [local energy calculation](slurm/KICKS.md) follows the fixed
plane with the lowest K at a = 0.312116 in each face-work experiment.
Every entry is in units of that plane's initial K. Adding the first
two changes to one recovers K/K₀. The last two columns decompose the
source using the kinetic work D inferred from a centred potential
difference. T uses the two actual impulses. W is the allocated face
work. All three are evaluated on the same recorded states.

| Side | ε | K/K₀ | Gas transport | Source W − T | W − D | D − T |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8 | 1/8 | 0.57287 | +0.06135 | −0.48848 | −0.07119 | −0.41729 |
| 8 | 1/16 | 0.54333 | +0.05760 | −0.51427 | −0.00107 | −0.51320 |
| 8 | 1/32 | 0.38945 | +0.05791 | −0.66846 | +0.01796 | −0.68642 |
| 16 | 1/8 | 0.85649 | −0.01678 | −0.12673 | −0.03806 | −0.08867 |
| 16 | 1/16 | 0.77720 | +0.00550 | −0.22830 | −0.02638 | −0.20192 |
| 16 | 1/32 | 0.77807 | +0.00652 | −0.22844 | −0.00782 | −0.22063 |

![Recorded thermal histories with the gravity contribution separated from gas transport](../../../docs/images/c2_coupled_20261213/kicks.png)

The [figure](slurm/plot_kicks.py) keeps the selected plane fixed.
Circles mark a = 0.312116. Squares mark the last accepted states.
The shaded difference is the accumulated W − T contribution
on the measured trajectory. The dashed curve is one plus the
accumulated gas transport term. Neither curve continues past rejection.

At ε = 1/16 the D − T contribution is 99.8% of the early source
loss at 8³ and 88.4% at 16³. An active update using D would change
the mass fluxes and impulses. At 16³ and ε = 1/32 even W − D
reaches −1.84 K₀ on the last accepted minimum plane. A correction
must preserve reciprocal impulses, account for the potential energy
of transported mass and control local thermal loss together.

Reproduce the decomposition from the [stored fields](../../../tests/reference/c2_coupled_box/787eb7e4e3/kicks.json.gz)
with `python3 benchmarks/cosmology/coupled-box/slurm/review_kicks.py`.

## Force and work from a common layer potential

[Newton 1720](../../../tests/reference/c2_coupled_box/787eb7e4e3/volumes-summary.json)
passed 48 release tests and [reconstructed](slurm/VOLUMES.md)
the 1,424 states with the same input hash as job 1719. The Rust
[potential integrals](../../../crates/cosmology/examples/sheet_force/volumes.rs)
include the finite width of the gas and its binding energy. Gas
acceleration agreed with the drop across each cell divided by
the cell width to 4.52 × 10⁻¹⁵. The total impulse residual per
unit kick was below 2.00 × 10⁻¹⁸. Both ways to distribute energy
reproduced the total work to 1.82 × 10⁻¹⁸.

At ε = 1/16 the largest absolute cumulative source change across
all planes at a = 0.312116, in units of initial K, was as follows.

| Side | Original experiment | Layer force, equal shares | Layer force, shared face potential |
| ---: | ---: | ---: | ---: |
| 8 | 0.51427 | 0.41832 | 0.36458 |
| 16 | 0.22830 | 0.20779 | 0.04273 |

With the recorded fluxes and velocities held fixed, the equal division
predicted nonpositive K at 16³ and ε = 1/32. The division at the face
kept the inferred K positive in every accepted interval across the six
histories. The smallest inferred value was 0.173 K₀. Only the latter
qualified for a short live test. This changes the force model to a
uniform transverse layer. Any result must remain separate from 3D
TreePM. To check the [raw output](../../../tests/reference/c2_coupled_box/787eb7e4e3/volumes.json.gz)
run `python3 benchmarks/cosmology/coupled-box/slurm/review_volumes.py`.

## Active infall with the integrated layer model

[Newton 1721](../../../tests/reference/c2_coupled_box/7718215439/infall-summary.json)
**failed the physical comparison**. Each of four independent CPU
teams advanced one case. The live calculation used the same
[3D fluid update](../../../crates/cosmology/examples/coupled/mod.rs)
and a [separate plane-symmetric gravity model](../../../crates/cosmology/examples/sheet_force/infall.rs).
The 62 release checks include repeated tests of the common driver.
All four cases passed [the early stop](slurm/INFALL.md) one update
beyond the previously rejected state. Each resumed from that
checkpoint. There was no pressure floor or change to the clock.

| Side | Steps | Last accepted step | Last a | Thermal / minimum adiabatic energy | Minimum final plane K/K₀ | Verdict |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 8 | 192 | 146 | 0.501811 | 0.29479 | 0.02624 | Next primitive rejected |
| 8 | 384 | 294 | 0.504212 | 0.28742 | 0.01672 | Next primitive rejected |
| 16 | 192 | 192 | 0.625000 | 0.78570 | 0.68100 | Central heating failed |
| 16 | 384 | 384 | 0.625000 | 0.78136 | 0.67624 | Central heating failed |

The 16³ cases agree on peak density to 0.000027% and on first
reversal to Δa = 1.31 × 10⁻⁶. Halving the step reduced peak
expansion-adjusted energy error from 0.02067% to 0.00517% of
initial gas energy. The 192-step replay from step 96 on one
thread reproduced the subsequent rows and endpoint. Both final
central K ratios fell below the required 1.05. At both clocks
the summed pressure first fell below the minimum adiabatic bound
at a = 0.562708. Holding mass, momentum and energy fixed, even an
arbitrary redistribution of thermal energy cannot restore the bound.
Spatial mass and momentum transport require a separate check.

Run `python3 benchmarks/cosmology/coupled-box/slurm/review_infall.py`
with NumPy and SciPy to verify the [complete and partial traces](../../../tests/reference/c2_coupled_box/7718215439/infall.json.gz).
Exit 1 retains the failed result. The 16³ endpoints demonstrate why
a successful restart, pressure positivity and energy accounting are
insufficient for scientific acceptance.

## Gas reconstruction on the same layer force

[Newton 1722](../../../tests/reference/c2_coupled_box/a211a392c7/linear-summary.json)
**failed the physical comparison**. The build passed all 64 release
checks on Newton. Four independent 24-core teams reproduced their
previous Drift histories byte for byte up to the registered stops.
All four attempts to resume a Drift checkpoint with the other
reconstruction failed with the intended error. Only then did each team
run [limited linear](slurm/LINEAR.md) under the same force and clock.

| Side | Steps | Last accepted step | Last a | Thermal / minimum adiabatic energy | Minimum final plane K/K₀ | Verdict |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 8 | 192 | 114 | 0.430742 | 0.25618 | 0.01794 | Next primitive rejected |
| 8 | 384 | 229 | 0.431771 | 0.24436 | 0.00349 | Next primitive rejected |
| 16 | 192 | 192 | 0.625000 | 0.75431 | 0.65989 | Central heating failed |
| 16 | 384 | 384 | 0.625000 | 0.74991 | 0.65503 | Central heating failed |

The 16³ peak reached 4.73224 times mean density. The 384-step
run reproduced the reversal time of the 192-step run to
Δa = 1.23 × 10⁻⁶. Halving the step reduced peak energy error
from 0.02068% to 0.00517% of initial gas energy. The one-thread
replay matched subsequent samples and final bytes. The 384-step
central K ratio rose to 1.08216 at a = 0.312116 but fell to
0.65503 by a = 0.625. Neither spatial reconstruction removed the
deficit. The small energy error and similar compression histories
are poor indicators of the gas temperature in this problem.

![Gas compression and thermal energy relative to the minimum adiabatic bound for both reconstructions](../../../docs/images/c2_coupled_20261213/infall.png)

The [figure](slurm/plot_infall.py) uses the 384-step histories up
to the last accepted states. With equal cell volumes and initially
uniform entropy K₀ the plotted ratio is Σp / (K₀ Σρ^(5/3)).
Run `python3 benchmarks/cosmology/coupled-box/slurm/review_infall.py --linear`
to recheck the [measured histories](../../../tests/reference/c2_coupled_box/a211a392c7/linear.json.gz).
Exit 1 retains the failures. The [first REANA build](../../../tests/reference/c2_coupled_box/7718215439/checks.json)
passed 851 workspace checks, all ten separate geometry cases, a debug
restart check, 62 release checks and 22 standalone MPI package checks.
The [limited-linear build](../../../tests/reference/c2_coupled_box/a211a392c7/checks.json)
passed the same workspace, geometry and debug restart checks, 64 release
checks and 23 standalone MPI package checks. Both builds passed formatting
and strict Clippy. The release sets repeat common driver tests across
executables. The workspace runs used optimization level one with debug
assertions and overflow checks.

## Spatial comparison at fixed softening

[Newton 1723](../../../tests/reference/c2_coupled_box/27553dae41/spatial-summary.json)
reached a = 0.625 in all four 32³ cases. The
[registered comparisons](slurm/SPATIAL.md) passed for pressure,
compression, particle reversal, central heating, balance, time
refinement and restart. **The separate local entropy warning remains
in every run.** Two reconstructions, two clocks and a single smoothing
length ε = 1/16 isolate the effect of increasing both gas and particle
sampling relative to the 16³ cases. Gravity is plane symmetric. The
fixed gas cells evolve in 3D without magnetic fields.

| Reconstruction | Steps | First reversal a | Peak / mean density at end | Early central K/K₀ | Final central K/K₀ | Minimum K/K₀ anywhere in the history |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Drift | 192 | 0.4368125 | 8.68152 | 1.08341 | 1.77650 | 0.85053 |
| Drift | 384 | 0.4368128 | 8.68152 | 1.08405 | 1.77547 | 0.85095 |
| Limited linear | 192 | 0.4367869 | 8.64944 | 1.03783 | 1.75406 | 0.87700 |
| Limited linear | 384 | 0.4367872 | 8.64944 | 1.03816 | 1.75296 | 0.88026 |

The [REANA checks](../../../tests/reference/c2_coupled_box/27553dae41/checks.json)
for `27553dae41` passed in 16 workflows. The workspace passed 851
tests with debug assertions and overflow checks enabled. The ten
geometry tests skipped there each passed in a separate release job.
The standalone MPI package passed 23 tests. Formatting, strict Clippy,
the debug restart and 64 release checks also passed. Counts overlap
where the drivers share code.

All 64 release checks passed again on Newton. Four teams with 24 cores
each advanced to a = 0.46050 and passed the early controls before
resuming from their own stopped states. Both 192-step cases reproduced
every subsequent sample and the final bytes when restarted at step 96
on 12 threads. The largest relative mass error was 3.17 × 10⁻¹³.
The summed absolute gas work discrepancy stayed below 2.83 × 10⁻¹⁵.
Peak expansion-corrected energy error fell from 0.02136% or less to
0.00534% or less of initial gas energy with the finer clock.

Halving the step changed peak gas density by less than 0.000062%.
Doubling the side count at fixed clock changed it by **83%**.
The total thermal energy now satisfies the adiabatic lower bound at
all recorded steps. Locally, Drift lost about 15% of initial K before
first crossing. Limited linear lost up to 12.3% over the full history.
Time refinement and central heating alone cannot establish a
resolved gas shock.

![Drift gas density, entropy, infall velocity and multistream particle velocities at 16³ and 32³](../../../docs/images/c2_coupled_20261213/spatial.png)

[Replot](slurm/plot_spatial.py) from the [stored trajectories](../../../tests/reference/c2_coupled_box/27553dae41/spatial.json.gz).
The dark matter panel shows the central region. The gas panels show
the full periodic box. Recheck with
`python3 benchmarks/cosmology/coupled-box/slurm/review_spatial.py`.
Exit 1 retains the local entropy warning even with all endpoint checks
passing.

## Energy at matched spatial resolution

The [reduction](slurm/HEAT.md) reconstructed gas energy from the plane
means across 12 full or partial histories to 2.09 × 10⁻¹² of initial
gas energy. At 16³ and 384 steps, the thermal deficit at a = 0.625 was
2,544 times the peak total energy residual for Drift and 2,907 times
for limited linear. Assigning the entire signed error to gas heat
would leave the gas at 78.15% and 75.00% of the adiabatic bound.
At those densities and fixed particle state, another 2.32% and 2.65%
of gas kinetic energy above bulk motion would be needed as heat.
No correction was applied.

The [matched comparisons](../../../tests/reference/c2_coupled_box/27553dae41/heat.json)
below use the 384-step endpoints. Adjacent pairs of 32³ planes are
combined to compare the same physical volumes at 16³. The density
column sums absolute mass differences over all planes and divides by
total coarse gas mass. Heat ratios use the original 16³ heat as
denominator.

| Reconstruction | Density difference | Native 32³ heat ratio | Heat ratio after combining cells | Share of combined heat from velocity variance |
| --- | ---: | ---: | ---: | ---: |
| Drift | 0.6184% | 2.950 | 3.584 | 17.70% |
| Limited linear | 0.3874% | 3.004 | 3.671 | 18.18% |

Even at matched resolution the close density profiles conceal a large
difference in thermal energy. Combining cells transfers unresolved
kinetic energy into the inferred heat. Compare mass, momentum, energy
and entropy separately when changing the mesh.

## Local heat loss during first crossing

A separate [Fourier reduction](slurm/HEAT.md#identify-the-local-loss)
reconstructed the layer potential from the measured gas and particle
positions and masses. Across [3,087 accepted intervals](../../../tests/reference/c2_coupled_box/27553dae41/local.json),
the largest absolute differences in binding energy and gas work were
1.01 × 10⁻¹⁶ and 6.23 × 10⁻¹⁷ in box units. The entropy histories
closed to 1.47 × 10⁻¹² of initial K. Doubling the number of positive
modes from 256 to 512 changed the cumulative terms by less than
9.81 × 10⁻¹⁴.

At the minimum K in the 384-step trajectories, the three columns of
changes sum to K/K₀ − 1. Each follows the affected spatial plane from
the beginning of that run.

| Side and reconstruction | a | Plane | Fluid update | Work from mean mass flux minus kinetic kicks | Potential curvature | K/K₀ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 Drift | 0.62500 | 7 | +2.40921 | −3.14573 | +0.41276 | 0.67624 |
| 16 limited linear | 0.62500 | 8 | +2.41941 | −3.17553 | +0.41115 | 0.65503 |
| 32 Drift | 0.37957 | 17 | −0.01712 | −0.12694 | −0.00500 | 0.85095 |
| 32 limited linear | 0.58044 | 19 | +0.16552 | −0.26870 | −0.01656 | 0.88026 |

In the 32³ Drift run the largest local loss comes before first
crossing. Gravity accounts for 0.13193 of the 0.14905 decrease.
In the limited-linear calculation, positive gas transport partly
offsets the source loss. The small curvature term alone cannot
account for either 32³ minimum. The next controlled comparison must
test the impulse and the measured face mass flux together, preserve
reciprocal momentum and potential energy, and track the minimum K
on every step. A pressure floor would obscure the effect.

## Can sharing work alone prevent the first loss?

[All twelve first updates](../../../tests/reference/c2_coupled_box/27553dae41/shares.json)
were checked at fixed mass transfer, momentum and work. A forward
sweep and an [independent linear program](slurm/HEAT.md#first-update-work-allocation)
agreed on all twelve feasibility decisions. The following numbers
are for the 384-step clock. The last column gives the smallest possible
maximum change of a face share, in percentage points of total face work.

| Side | Reconstruction | Planes below K₀ after one update | Thermal / minimum adiabatic energy | Minimum change using independent shares |
| ---: | --- | ---: | ---: | ---: |
| 8 | Drift | 2 | 0.99991444 | Infeasible |
| 8 | Limited linear | 2 | 0.99966569 | Infeasible |
| 16 | Drift | 4 | 1.00025253 | 12.18 |
| 16 | Limited linear | 0 | 1.00046459 | 0 |
| 32 | Drift | 8 | 1.00007641 | 21.79 |
| 32 | Limited linear | 6 | 1.00007377 | 4.14 |

Both clocks gave the same decisions. No constant donor fraction
worked in any case. A common blend of equal sharing and the measured
face potential worked only for 16³ limited linear, where the measured
allocation already passes step one. At 8³ there is too little total
heat even on the first step. Adjusting the distribution of work
cannot fix all three grids. Investigate how the impulse and fluid
transport set the kinetic energy, then repeat the same cold comparison.
The analysis does not modify the solver or qualify a new work model.
