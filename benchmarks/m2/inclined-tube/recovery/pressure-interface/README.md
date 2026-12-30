# A two-sided jump delays the reversal but misses the Figure 15 trajectories

The new **Interface** rule held the published axial ordering
for 20 of the 33 common visible times. Each tick spans 1/1024
of a crossing. Its fine-grid axial ratio
first fell below the coarse value at tick 52. With the earlier
one-sided Pressure rule that happened at tick 8. Interface
reached both printed ranges at N = 32 on ticks 58–63, **after**
the ordering reversed. At N = 16 it never reached both. No
tested method reproduced the trajectory on both grids.

The [registered comparison](PROTOCOL.md) evolved gas and magnetic
fields together from the discrete seed through 1/16 of a box
crossing. The two-sided rule marks both cells sharing a face where
magnetic pressure drops sharply from a nearby peak. It uses no
tube position, radius, axis or reference value.

![Magnetic energy and axial ratios from the original seed on each grid, with Figure 15 readings and the measured stroke ranges](curves.png)

## Comparison with Figure 15

The published values come from the [archived source panels](../../figure-15/README.md)
of Springel, Mayer & Pakmor (2026), [Figure 15](https://arxiv.org/abs/2609.35989v1),
adapted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The [earlier calibration](../phase/README.md) interpolates magnetic
energy linearly and axial field in log ordinate. Half a stroke
in either direction gives a reading range. These are correlated
samples from a drawing. They measure neither simulation uncertainty
nor the number of independent data points in the source run.

The table reports mean squared magnetic field as a percentage
of each grid's own discrete seed value. Axial entries are 1000
times the mean absolute component along (−1,0,2)/√5 divided by
the grid's own initial RMS field. This normalization removes the
initial energy scale from the comparison. A [measured seed deficit](../../FIGURE15.md#the-fixed-mesh-crossing-differs-from-the-published-curve)
remains at N = 16.

| N and method | Energy 1/32 | Energy 3/64 | Energy 1/16 | Axial 1/32 | Axial 3/64 | Axial 1/16 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 Figure 15 | 98.011869 | 97.360589 | 96.745298 | 0.204689 | 0.555843 | 0.951721 |
| 16 Drift | 99.988595 | 99.983332 | 99.978295 | 0.295218 | 0.411721 | 0.510385 |
| 16 Local | 98.625221 | 98.007323 | 97.422346 | 0.607394 | 0.796470 | 0.921151 |
| 16 Pressure | 99.282472 | 98.924093 | 98.646308 | 1.447654 | 1.637859 | 1.780443 |
| 16 Interface | 98.736966 | 98.168516 | 97.643141 | 0.896938 | 1.020454 | 1.164019 |
| 32 Figure 15 | 98.984708 | 98.658161 | 98.391597 | 0.456634 | 0.854113 | 1.116967 |
| 32 Drift | 99.992262 | 99.988993 | 99.985975 | 0.332496 | 0.433976 | 0.517633 |
| 32 Local | 99.086266 | 98.722918 | 98.398773 | 0.527091 | 0.624474 | 0.695252 |
| 32 Pressure | 99.524986 | 99.331512 | 99.154536 | 1.104130 | 1.173072 | 1.160825 |
| 32 Interface | 99.117250 | 98.754503 | 98.426654 | 0.926115 | 1.029788 | 1.059933 |

At 1/16, Interface retained 98.426654% of the magnetic
energy at N = 32, inside the printed range. Its axial ratio
of 0.001059933 fell below the lower stroke edge of 0.001073658.
At N = 16 both values were above the printed ranges.

## Errors across the measured curves

The energy scores use all 64 positive common samples in this
interval. The first mutually visible axial sample occurs at
1/32, leaving 33 common samples through 1/16. The [matched
table](matched.csv) includes the discrete seed and leaves earlier
axial readings empty. Native-step values and each [individual
error comparison](report.json) are retained.

Mean absolute error (MAE), signed mean error (bias) and maximum
absolute error (Max) are relative to the center of the printed
stroke. The energy columns use percentage points. The axial
columns use ratios multiplied by 1000. “In” counts values
within the stroke range for each observable. “Both” counts
common times satisfying both ranges on that grid.

| N and method | Energy MAE | Bias | Max | In 64 | Axial MAE | Bias | Max | In 33 | Both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 Drift | 1.867972 | +1.867972 | 3.232997 | 2 | 0.170991 | −0.136641 | 0.441336 | 7 | 0 |
| 16 Local | 0.512724 | +0.512724 | 0.677047 | 8 | 0.238318 | +0.236039 | 0.404380 | 6 | 0 |
| 16 Pressure | 1.164921 | +1.164921 | 1.901010 | 4 | 1.087468 | +1.087468 | 1.248727 | 0 | 0 |
| 16 Interface | 0.625188 | +0.625188 | 0.897843 | 7 | 0.474273 | +0.474273 | 0.692248 | 0 | 0 |
| 32 Drift | 0.955492 | +0.955492 | 1.594378 | 2 | 0.374632 | −0.374632 | 0.599334 | 0 | 0 |
| 32 Local | 0.073572 | +0.073572 | 0.143871 | 37 | 0.202730 | −0.186074 | 0.421715 | 5 | 0 |
| 32 Pressure | 0.499354 | +0.499354 | 0.762939 | 4 | 0.349775 | +0.349775 | 0.647496 | 0 | 0 |
| 32 Interface | 0.099710 | +0.099710 | 0.167887 | 21 | 0.215462 | +0.207425 | 0.469481 | 6 | 6 |

Relative to Pressure, Interface reduced the mean absolute energy
error by 46.3% on the coarse grid and 80.0% on the fine grid.
The axial reductions were 56.4% and 38.4%. It improved every
energy reading and every axial reading except the last fine-grid
sample. There Pressure exceeded the printed center by 0.00004386
and Interface fell below by 0.00005703.

**Local retained the smaller mean absolute error in both
observables on both grids.** Compared with Local, Interface
increased the mean energy error by 21.9% and 35.5% and the mean
axial error by 99.0% and 6.3%. Its energy discrepancy was larger
at every positive tick. Its axial discrepancy was larger for
all 33 coarse samples and fine samples 32–47. Drift gave the
smallest mean axial error at N = 16.

In a separate check against the [older prescribed-gas
Local trajectory](../phase/README.md), advancing Local's gas
with its own fluxes changed the energy ratio by at most
3.14 × 10⁻⁹ and the axial ratio by at most 1.90 × 10⁻¹⁰ over
both grids and all 65 common times. Gas feedback alone does
not explain Local's mismatch in this weak field.

## Does the sign survive refinement?

Subtract the N = 16 axial ratio from the N = 32 ratio and
multiply by 1000. “First negative tick” uses every positive
common time, including the time before both printed lines are
visible. One tick is 1/1024 of a crossing. Counts use only the
33 mutually visible times.

| Rule | At 1/32 | At 3/64 | At 1/16 | First negative tick | Positive out of 33 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Figure 15 | +0.251945 | +0.298270 | +0.165246 | None visible | 33 |
| Drift | +0.037278 | +0.022255 | +0.007248 | None | 33 |
| Local | −0.080303 | −0.171996 | −0.225899 | 12 | 0 |
| Pressure | −0.343523 | −0.464787 | −0.619618 | 8 | 0 |
| Interface | +0.029177 | +0.009334 | −0.104087 | 52 | 20 |

![Signed fine-minus-coarse energy and axial ratios and the range from opposite edges of the two published strokes](ordering.png)

At 1/32 Interface gave only 12% of the observed center-to-center
axial gap. By 3/64 that fell to 3%. Drift kept the correct
sign throughout but the final gap was only 4.4% of the
printed value. The earliest reversal under Pressure depended on
its prior history. It occurred at tick 8 when advanced from the
seed and tick 13 in the separate inherited experiment.

All rules kept the larger retained energy fraction on the fine
grid throughout the 64 positive samples. The endpoint gap for
Interface was 0.783513 percentage points, compared with 1.646299
in the drawing.

## Independent translation and divergence checks

The translation error is the mean Euclidean difference of the
actual field from the discrete curl of the shifted seed divided
by 0.001. At 1/16 the displacement is an integer number of cells
on both grids. The independent reader checked this value by
permuting the stored seed vectors.

The last three columns are the endpoint RMS of the [independent
divergences](../../../../../crates/mhd-vector-pot/src/operators3.rs)
multiplied by 10⁶ in code units. They use the trace of a separate
linear least-squares fit, the outward shared-face sum of the
arithmetic midpoint field per volume and the corresponding sum
after limited reconstruction. The first two agree at the displayed
precision on these cubic cells. The reader retains each signed
column separately. The RMS uses no further scaling by
field strength or cell width.

| N and method | Translation | Linear LS | Arithmetic | Limited |
| --- | ---: | ---: | ---: | ---: |
| 16 Drift | 0.00517066 | 99.44507 | 99.44507 | 175.76101 |
| 16 Local | 0.01663055 | 81.88375 | 81.88375 | 157.39357 |
| 16 Pressure | 0.01102291 | 90.49391 | 90.49391 | 162.74048 |
| 16 Interface | 0.01355813 | 86.23386 | 86.23386 | 155.96167 |
| 32 Drift | 0.00409706 | 136.05814 | 136.05814 | 227.61924 |
| 32 Local | 0.01546894 | 95.70207 | 95.70207 | 160.79466 |
| 32 Pressure | 0.00984120 | 119.24235 | 119.24235 | 194.01739 |
| 32 Interface | 0.01158163 | 112.82773 | 112.82773 | 181.61599 |

Closer agreement with the energy stroke required more dissipation
than Pressure. Magnetic energy loss grew by 74.1% and 86.1%.
Translation error grew by 23.0% and 17.7%. All three RMS values
declined relative to Pressure, by 4.2–6.4%.

Relative to Local, Interface reduced the magnetic loss by 8.6%
and 1.7% and the translation error by 18.5% and 25.1%. The
linear and arithmetic RMS increased by 5.3% and 17.9%.
Limited-face RMS fell by 0.9% on the coarse grid and rose by
12.9% on the fine grid. Drift still gave the smallest translation
error on each grid.

## Where the selection acts

These percentages are the fractions of all shared faces receiving
the Local jump at selected opening stages on the continuous
trajectories. The [independent stencil](observe.py) recovered
each opening mask from the accepted curl. There is no opening
flux after the last saved state.

| N and method | Tick 0 | Tick 11 | Tick 12 | Tick 13 | Tick 32 | Tick 48 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 16 Pressure | 22.66% | 29.36% | 30.08% | 31.12% | 31.90% | 34.24% |
| 16 Interface | 32.03% | 30.79% | 30.73% | 30.60% | 28.26% | 30.01% |
| 32 Pressure | 12.86% | 31.56% | 31.41% | 31.46% | 37.96% | 40.06% |
| 32 Interface | 15.04% | 26.55% | 24.90% | 25.68% | 25.65% | 32.65% |

At N = 32, the median B·B/(0.001)² among cells marked by
Interface fell from 0.540744 at the seed to 0.180147 at tick
32 and 0.00003484 at tick 48. Over the same period the number
of marked cells rose from 7,552 to 15,360. At N = 16 the final
available median was 0.480528. The two-edge maximum still allows
weak fluctuations to trigger the rule far from the main field.

![Field strength and selected cells on the original seed and the measured tick 48 fields](selection.png)

## Where the axial ordering changed

The [supplementary replay](REGIONS.md) groups the accepted
Interface fields by cell center **after** evolution. The radius
uses the periodic offsets u = x + z/2 − 2t and v = y − t at
the snapshot time, with R² = 4u²/5 + v². The boundaries are
R = 1/16, 0.2375 and 0.3625. No group entered the solver.

Each entry sums the absolute axial field in that region, divided
by the full grid count and its initial RMS, then takes fine
minus coarse in millionths. The last two rows take differences
in time. Regional contributions add up to rounding.

| Tick | Axis | Interior | Rim | Exterior | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| 32 | +13.20534 | −26.46556 | +68.99311 | −26.55543 | +29.17746 |
| 48 | −2.46975 | −17.99263 | +77.16680 | −47.37082 | +9.33361 |
| 64 | −4.40603 | −32.18466 | +33.47605 | −100.97213 | −104.08677 |
| 32 to 48 | −15.67509 | +8.47294 | +8.17369 | −20.81539 | −19.84385 |
| 48 to 64 | −1.93628 | −14.19203 | −43.69075 | −53.60131 | −113.42038 |

Between ticks 48 and 64 the exterior accounted for 47.3% of
the fall and the rim for 38.5%. The fine-grid excess on the
rim shrank but remained positive. The final exterior contribution
alone was −100.97 millionths against a net −104.09 millionths.
All six group sums reproduced the independent whole-grid
measurements within 2.2 × 10⁻¹⁹ in the unscaled ratio.

At tick 32 the exterior contained 5,216 of 12,192 marked cells
on the fine grid and none of 1,680 on the coarse grid. By tick
48 those counts reached 8,192 of 15,360 and 80 of 1,792.
The masks and sums identify spatial differences. They cannot
establish which earlier face fluxes produced the reversal.
The next diagnostic would separate the finite-volume induction
target from curl recovery on those same regions between ticks
48 and 64, following the [earlier whole-grid split](../phase/README.md#where-the-axial-difference-enters).

## What changed in the solver

The earlier [one-sided Pressure rule](../pressure-contrast/README.md)
corrected the magnetic jump next to a cell when its field was
strong relative to its immediate neighbors. At N = 32 it often
selected very weak fields in the tail. The [geometric rule](../rim-coupled/README.md)
kept the axial ordering over the same two early intervals but
needed the known tube radius and position.

The new [Interface rule](../../../../../crates/mhd-vector-pot/src/moving3/stage/tube/pressure.rs)
reads only cell fields and the two owner indices of each face.
It acts on both sides of a pressure drop near a local maximum.
For each face define L and H as the lower and higher of the
two values of B·B, proportional to magnetic pressure. M is
the largest value within two face-neighbor steps of either
owner. Mark both owners if

    L < H/2 and H ≥ M/2.

Apply Local to every face incident on any marked cell. Use
Drift elsewhere. The half-peak fraction was carried forward
from Pressure. The two-neighbor reach was fixed before these
runs so the high side could be compared with the field beyond
one descending layer. The rule has no supplied magnetic scale,
orientation, boundary position, clock or reference trajectory.
It can still mark a weak fluctuation far from stronger fields.

| Rule | Magnetic input to the shared face |
| --- | --- |
| Drift | Original Cartesian magnetic traces |
| Local | Add opposite half jumps from the [field moment projection](../../../../../crates/mhd-vector-pot/src/moving3/stage/tube/moments.rs) on every face |
| Pressure | Select Local on faces incident on a strong-side mark, using the old one-neighbor rule |
| Interface | Select Local around both owners of each qualifying drop, using the two-neighbor peak |

The [observer](../../../../../crates/mhd-vector-pot/src/moving3/frozen_tube/faces/recovery/common/zones/rim/coupled.rs)
reconstructs the current material at every stage, including the
gas pressure implied by total energy and the curl of the potential.
It recomputes the masks after the predictor. Each shared face
has one selected HLLD row, with the original internal HLL
admissibility fallback. Its five gas and three induction flux
components enter both owners with opposite signs. The two
screened corrections and Heun update are unchanged. Extra
Drift and Local solves on the very same stage audit the selected
fluxes. Only the selected row advances the state.

## Initial conditions and clocks

The [inclined tube](../../PROTOCOL.md) uses binary64 and a fixed
periodic 1 × 1 × 2 domain in code units. Each grid has N × N × 2N
cubic cells. The initial density and gas pressure are 1, the
velocity is (1,1,2), γ = 5/3 and μ₀ = 1. The magnetic scale
is 0.001. The solver obtains the initial magnetic field by
applying the discrete curl to the sampled potential. The gas
energy includes that field's energy. All four trajectories use
the same initial state on each grid. Each advances its own gas
and magnetic state from there.

The step size is 1/(64 N). A common tick is 1/1024 of a box
crossing. Each trajectory takes 64 steps at N = 16 and 128
at N = 32. For a common tick i compare step i to step 2i.
At the endpoint the bulk displacement in x and y is one or two
cells on the respective grids and twice this in z.

The [separate inherited comparison](INHERITED.md) instead
starts from Drift gas combined with a Local magnetic state at
tick 11 and stops at tick 13. Interface kept the axial ratio
larger on the fine grid in both of those intervals. Its final
fine-minus-coarse difference was +10.983177 millionths, against
−3.882964 for Pressure. The reference curves are clipped at
these earlier times. Those checks use a different starting
history from the eight Figure 15 trajectories.

## Computation and checks

All solver jobs passed the checks for positive pressure and
density, no reconstruction fallback, the step bound, zero
geometric conservation defect, mean field, stage exchange,
pressure recovery, gas totals and projection residual.
The eight continuous trajectories covered 1,536 Heun stages and
213,909,504 face choices. Each selected row agreed bit for bit
with its matching complete alternative. The largest discrepancy
in the separate exchange sum was 5.28 × 10⁻¹⁶ or less. Density
and pressure remained above 0.9999997 and 0.9999995 respectively.
The largest step fraction was 0.82011 or less. The mean field
norm divided by 0.001 remained below 1.91 × 10⁻¹⁶ and the true
solve residual below 1.77 × 10⁻¹³.

The largest absolute stage errors in mass, the three momenta and
total energy were 6.61, 2.26, 2.36, 4.56 and 8.29 times 10⁻¹⁴,
respectively. The scales were initial mass M, √(2ME) and initial
total energy E. Independent accurate sums at all 56 saved states
reproduced the five initial totals exactly in binary64. The
pressure discrepancy stayed below 1.12 × 10⁻¹⁵.

Reconstructing the normalized metrics from the saved fields gave
a maximum discrepancy of 3.65 × 10⁻¹⁴ or less. Drift reproduced
the historical common samples within 7.11 × 10⁻¹⁵ and the pinned
seed and control frame digests exactly.

The next table counts Local choices across both stages of every
native step. A changed gas flux differs in at least one of the
five components from the Drift flux evaluated on the same state.
Observer time covers the Rust test, including geometry, audit
solves and vector output. The command adds compression and the
independent vector reader. Each trajectory requested four CPUs,
four Rayon workers and 16 GiB. Command times use whole seconds
excluding queue and transfers. The container reported one
available processor and no cgroup CPU quota in all eight cases.
These are timings of separate audited jobs. They
cannot measure the relative cost of the flux methods.

| N and method | Local choices | Changed gas fluxes | Observer (s) | Command (s) | Max budget error |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16 Drift | 0 | 0 | 97.45 | 98 | 2.1094 × 10⁻¹⁴ |
| 16 Local | 3,145,728 | 3,128,634 | 94.84 | 95 | 1.7208 × 10⁻¹⁴ |
| 16 Pressure | 1,005,776 | 1,004,401 | 93.76 | 95 | 1.9145 × 10⁻¹⁴ |
| 16 Interface | 965,776 | 964,929 | 93.57 | 95 | 1.7566 × 10⁻¹⁴ |
| 32 Drift | 0 | 0 | 1471.29 | 1476 | 8.2897 × 10⁻¹⁴ |
| 32 Local | 50,331,648 | 47,222,768 | 1460.13 | 1465 | 7.7173 × 10⁻¹⁴ |
| 32 Pressure | 18,336,448 | 18,209,004 | 1994.04 | 2000 | 7.3225 × 10⁻¹⁴ |
| 32 Interface | 14,388,288 | 14,233,413 | 1494.81 | 1502 | 7.0265 × 10⁻¹⁴ |

The [replay guide](REPLAY.md) covers the registered commands,
the [workflow manifest](runs.json), the [compressed raw logs](measurements.json.xz)
and how to recover and verify individual vectors. The 34 distinct
REANA workflows comprised nine Rust controls, eight reader checks (including
the two revised clock checks), four inherited trajectories,
eight continuous trajectories, one joint comparison and the
four [supplementary workflows](region-runs.json). All completed
successfully. Every recovered vector archive reproduced its
independent measurements. The joint report and both regional
reductions replayed byte for byte. Formatting, strict targeted
Clippy and the release MUSL build passed. The full workspace
test suite was not run.

A local launch helper initially shadowed an imported reader
and stopped before submitting grid cases. Resolving the import
restored the pinned reader. The [clock note](REPLAY.md#compare-the-records-without-rerunning-the-solver)
records a separate correction to exclude initial summation
roundoff from the first evolved sign change.

These results concern one orientation on two stationary grids
through 1/16 of a crossing. They cannot establish a convergence
rate or validate moving meshes. The pressure selection is
test-only. [Figure 15 agreement](../../FIGURE15.md) remains open.
All earlier failed limits remain recorded. No production default,
threshold or acceptance criterion changed.
