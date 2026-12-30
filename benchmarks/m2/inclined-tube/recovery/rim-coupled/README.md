# The rim rule keeps the axial ordering when the gas responds

**The fine-grid axial ratio stayed above the coarse-grid ratio
through both coupled intervals.** Keeping the Local magnetic
jump only on the tube rim gave a final difference of +23.442746
millionths. Applying Local on every face gave −5.064165.
The rim rule retained more magnetic energy and translated the
field more accurately than Local, but increased all three RMS
divergence estimates at both endpoints on both grids.

![Coupled axial separation, its change from prescribed gas, energy loss and limited-face divergence](response.png)

## How much does gas feedback change the ordering?

One tick represents 1/1024 of a crossing. The axial ratio is the
mean absolute magnetic component along (−1,0,2)/√5 divided by
the initial RMS field on that grid. The table gives N = 32 minus
N = 16 in **millionths**. Drift already differs at entry. The
two Local variants begin from identical states.

| Coupled rule | Tick 11 | Tick 12 | Tick 13 | Change 11–12 | Change 12–13 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Local | +1.287899 | −1.623615 | −5.064165 | −2.911514 | −3.440549 |
| Local on rim | +1.287899 | +13.306104 | +23.442746 | +12.018205 | +10.136642 |
| Drift | +27.038517 | +27.786245 | +28.525908 | +0.747728 | +0.739663 |

The next table subtracts the [unchanged-gas experiment](../rim-history/README.md)
from each coupled result in **unscaled ratios**. The largest
shift was 2.53 × 10⁻¹³ in magnitude, compared with an endpoint
separation above 10⁻⁵ for the rim rule. The sign survived both
intervals.

| Rule | Shift at tick 12 | Shift at tick 13 |
| --- | ---: | ---: |
| Local | 1.6902 × 10⁻¹⁴ | −1.4845 × 10⁻¹⁴ |
| Local on rim | −2.1383 × 10⁻¹⁴ | −2.5337 × 10⁻¹³ |

The gas did respond. The [saved cells](gas.json) show identical
initial conserved quantities for the two treatments. At tick 13
at least one conserved component differed in 8,192 of 8,192 cells
at N = 16 and in 62,969 of 65,536 cells at N = 32. The maximum
absolute pressure differences were 1.96 × 10⁻⁹ and 4.14 × 10⁻⁹
in code units. These cell counts include roundoff. They describe
the saved states and carry no acceptance threshold.

## Energy, translation and divergence

At tick 13 the rim rule reduced magnetic energy loss relative
to Local by 5.17% at N = 16 and 3.29% at N = 32. The respective
translation errors fell by 2.61% and 1.18%, while the limited-face
RMS divergence rose by 0.43% and 0.47%. Drift had the smallest
loss and translation error and the largest divergence in every
comparison below.

The [regional sums](../rim-divergence/README.md) show that
the rim offsets the increase for the linear and arithmetic
operators. For the limited-face estimate, most of the extra
mean square comes from the interior at N = 16 and the rim
at N = 32.

Magnetic energy is mean squared field relative to the seed.
Translation is the mean vector error against the discrete curl
of the shifted seed divided by 0.001. The final three columns
give RMS divergence multiplied by 10⁶ in code units. The operators
are the linear least-squares trace, arithmetic shared-face sum
and limited shared-face sum. The first two agree at the precision
shown for these cells.

| Grid and tick | Rule | Retained energy | Translation | Linear LS | Arithmetic | Limited |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 / 12 | Local | 99.457933% | 0.00701897 | 95.65913 | 95.65913 | 173.39784 |
| 16 / 12 | Local on rim | 99.473125% | 0.00692083 | 95.84334 | 95.84334 | 173.77123 |
| 16 / 12 | Drift | 99.995563% | 0.00580566 | 100.27914 | 100.27914 | 181.78807 |
| 16 / 13 | Local | 99.414369% | 0.00745544 | 95.29278 | 95.29278 | 171.87527 |
| 16 / 13 | Local on rim | 99.444640% | 0.00726073 | 95.65910 | 95.65910 | 172.61071 |
| 16 / 13 | Drift | 99.995203% | 0.00613150 | 100.26175 | 100.26175 | 180.21252 |
| 32 / 12 | Local | 99.618674% | 0.00562164 | 126.03074 | 126.03074 | 186.04541 |
| 32 / 12 | Local on rim | 99.625449% | 0.00558611 | 126.14401 | 126.14401 | 186.48043 |
| 32 / 12 | Drift | 99.996850% | 0.00479327 | 137.91373 | 137.91373 | 215.43624 |
| 32 / 13 | Local | 99.589369% | 0.00589291 | 125.14204 | 125.14204 | 181.63266 |
| 32 / 13 | Local on rim | 99.602879% | 0.00582336 | 125.38971 | 125.38971 | 182.48382 |
| 32 / 13 | Drift | 99.996604% | 0.00497039 | 137.87043 | 137.87043 | 211.27157 |

## What is coupled

The [original stationary periodic tube](../../PROTOCOL.md)
uses binary64 and N × N × 2N cubic cells in a 1 × 1 × 2 box in
code units. The seed has density and pressure 1, velocity
(1,1,2), γ = 5/3, μ₀ = 1 and magnetic scale 0.001. The time
step is 1/(64 N). The initial auxiliary position comes from
the [earlier matched history](../rim-history/README.md).

The Drift reference retains its own magnetic field. The other
two paths start at 11/1024 with the archived Local potential,
cleaning scalar and reconstructed field. All three use exactly
the same initial conserved cell integrals, including total
energy. Substituting Local changes the partition of thermal and
magnetic energy. Both treatment paths consequently start with
the same recovered pressure. Neither receives an energy source.

Local modifies the tangential magnetic jump using the [second
moment of the magnetic field](../../../../../crates/mhd-vector-pot/src/moving3/stage/tube/moments.rs)
on the two adjacent cells and their face neighbors. The
correction adds opposite half jumps to the two traces. The rim
path applies this modification only on faces whose centroids
lie at transverse distance
0.2375 ≤ R < 0.3625 from the translated tube axis, with Drift
on all other faces. The selection at the beginning of each
common interval stays fixed through both fine steps and both
stages of every step.

At each stage the [observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common/zones/rim/coupled.rs)
reconstructs the gas from that trajectory's current conserved
quantities and magnetic field. The two sides of each face share
one Riemann solve with the original signal-weighted completion
and HLLD weight of one. The solver retains its internal HLL
admissibility fallback. Each stage checks the five fluid flux
components and three completed induction components against
the full Drift and Local alternatives evaluated on that same
state. Only the chosen eight-component row drives the stage.

The ordinary stationary Euler and Heun sweeps update gas and
induction targets, and the original two screened passes correct
the potential. The gas closure recovers pressure using the curl
of that potential. This is a test-only driver. It restages
the next opening flux from the accepted state and checks the
CFL limit at every applied stage.

## Conservation and shared face checks

For each of the 36 applied stages, the observer verifies the
integrated flux on every face and scatters it again with
opposite signs to its two owners using an independent sum. The exchange error below is
the largest reconstructed mismatch in a gas density component
or an induction target divided by 0.001. The other five columns
are the largest absolute normalized deviations from the original
seed totals on that path at either stage, using the solver's
ordinary accumulation in cell order. Mass is scaled by M,
momentum components by √(2ME) and energy by E.

| Grid and rule | Mass | Momentum x | Momentum y | Momentum z | Total energy | Max exchange error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 Drift | 7.7716 × 10⁻¹⁵ | 3.2567 × 10⁻¹⁵ | 2.3685 × 10⁻¹⁵ | 5.7732 × 10⁻¹⁵ | 1.0461 × 10⁻¹⁴ | 5.2736 × 10⁻¹⁶ |
| 16 Local | 1.3767 × 10⁻¹⁴ | 1.8504 × 10⁻¹⁵ | 2.1464 × 10⁻¹⁵ | 3.7007 × 10⁻¹⁵ | 7.5002 × 10⁻¹⁵ | 5.2736 × 10⁻¹⁶ |
| 16 Local on rim | 9.1038 × 10⁻¹⁵ | 1.6653 × 10⁻¹⁵ | 1.2953 × 10⁻¹⁵ | 5.6251 × 10⁻¹⁵ | 1.2434 × 10⁻¹⁴ | 5.2736 × 10⁻¹⁶ |
| 32 Drift | 3.1863 × 10⁻¹⁴ | 1.2360 × 10⁻¹⁴ | 9.0298 × 10⁻¹⁵ | 1.4359 × 10⁻¹⁴ | 3.1777 × 10⁻¹⁴ | 5.2736 × 10⁻¹⁶ |
| 32 Local | 4.7296 × 10⁻¹⁴ | 1.3286 × 10⁻¹⁴ | 1.7097 × 10⁻¹⁴ | 2.9754 × 10⁻¹⁴ | 5.0527 × 10⁻¹⁴ | 5.2736 × 10⁻¹⁶ |
| 32 Local on rim | 2.7867 × 10⁻¹⁴ | 1.5839 × 10⁻¹⁴ | 1.3693 × 10⁻¹⁴ | 2.8496 × 10⁻¹⁴ | 4.2633 × 10⁻¹⁴ | 5.2736 × 10⁻¹⁶ |

All 5,013,504 selected rows matched their respective full-rule
fluxes bit for bit. No reconstruction fallback or geometric
conservation defect occurred. The largest CFL fraction was
0.820103. The largest solve residual was 1.282 × 10⁻¹³ and
the maximum stage mean field was 1.429 × 10⁻¹⁶ of field scale.
Minimum stage density and pressure were 0.9999999490 and
0.9999999154.

The initial pressure changes from inserting the Local field at
fixed total energy reached 7.162 × 10⁻⁹ and 1.258 × 10⁻⁸ on
the coarse and fine grids. The [independent reader](states.py)
recovered the saved pressures within 1.222 × 10⁻¹⁵ from mass,
momentum, total energy and the curl. Its more accurate summation
of each saved frame gave zero change in all five global integrals
at the recorded precision.

## Computation

Counts include both stages and every native step. The changed
gas fluxes are selected faces where at least one of the five
gas components differs bitwise from the Drift rule **evaluated
on the same state**. This measures changes to the fluxes applied
to the gas. It excludes differences accumulated earlier.

The observer time covers the Rust test, including rebuilding
the grid and evaluating the alternatives to audit the selected
fluxes. The workflow command adds the independent frame reader
and compression. Receipts record whole seconds and exclude
queueing and transfer. Each trajectory requested four CPUs,
four Rayon workers and 16 GiB. The receipts report one processor.
One timing per case with extra diagnostic work cannot establish
a speed or scaling advantage.

| Grid and rule | Steps | Local selections | Changed gas fluxes | Observer (s) | Workflow command (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16 Drift | 2 | 0 | 0 | 6.88 | 8 |
| 16 Local | 2 | 98304 | 97762 | 6.26 | 7 |
| 16 Local on rim | 2 | 25920 | 25920 | 6.94 | 7 |
| 32 Drift | 4 | 0 | 0 | 78.09 | 85 |
| 32 Local | 4 | 1572864 | 1429763 | 81.80 | 87 |
| 32 Local on rim | 4 | 414080 | 414080 | 78.10 | 83 |

## Reproduction

The [protocol](PROTOCOL.md) preceded the coupled runs. Both small
controls passed, including identity with the ordinary solver on
an 8 × 8 × 16 grid. The two Drift runs recovered all six archived
endpoints byte for byte, including gas, pressure, potential,
cleaning scalar, curl and the three divergence operators.
Only then did the four treatment jobs start.

The [workflow manifest](runs.json), [measurements](measurements.json)
and [independent comparison](report.json) retain the run commands,
receipts and results. The [replay guide](REPLAY.md) explains how
to reproduce the comparison and verify individual vectors.

All nine REANA workflows passed, including the independent final
comparison. One fine-grid Drift download was incomplete. A retry
from the same workflow recovered the exact compressed archive.
All six archived vectors matched their digests. CPython 3.11
reproduced every saved frame summary and the full comparison.
An earlier replay on CPython 3.14 differed by 1.11 × 10⁻¹⁶ in
the maximum pressure recovery error for one N = 16 Local frame.
The saved vector bytes were identical.

## Limits of this result

The initial gas is from Drift. The two treatments begin with
the same Local magnetic field at tick 11. Neither has a coupled
Local history before that time. The comparison with a prescribed
gas includes the small initial pressure adjustment as well as
subsequent coupled evolution.

The published traces are clipped here. Two short windows on
fixed grids and a radius supplied from the known solution cannot
qualify a general treatment. [Figure 15 agreement](../../FIGURE15.md)
remains open, along with the earlier failed limits. No production
defaults or numerical thresholds changed.
