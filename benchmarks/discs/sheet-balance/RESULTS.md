# The first duration pair stopped at Ωt = 4 for γ = 2

**Stage 5 failed.** The γ = 2 run stopped after step 256 when the
energy residual in [3,4] reached **10.0937% of cooling**. The
[registered limit](PROTOCOL.md) is strictly below 10%. The γ = 5/3
run completed 320 steps to Ωt = 5. Both cases must pass for the next
pair to start. Neither 10 nor 20 was released. Saturation, fragmentation
and the magnetised comparison remain open.

The [REANA receipts](rows/provenance.json) record the same executable
from revision `402e7473` for both runs. The [γ = 2 log](rows/g2-5.txt)
ends at the rejected window with status 1. Its 65 samples and five
earlier windows pass their checks. In [2,3] the signed residual was
only 0.6134% of cooling. There are no endpoint cells for γ = 2.

## The failed interval

The following rates per unit area come from the 17 saved samples in
[3,4]. Storage is the sum of the four signed energy changes per unit
time. The residual is storage plus measured cooling minus shear power.

| Quantity | γ = 2 | γ = 5/3 |
| --- | ---: | ---: |
| Thermal energy rate | −0.03428304 | −0.05229657 |
| Peculiar kinetic energy rate | +0.00742008 | +0.00997840 |
| Magnetic energy rate | 0 | 0 |
| Potential energy rate | +0.02099748 | +0.01878178 |
| Total storage rate | −0.00586548 | −0.02353639 |
| Cooling C | 0.02271786 | 0.03929169 |
| Shear power S T̄ | 0.01455931 | 0.01425158 |
| Residual | +0.00229307 | +0.00150372 |
| Residual / C | +10.0937% | +3.8271% |

For γ = 2 the positive residual exceeds 0.1 C by 2.12857 × 10⁻⁵.
Potential energy became less negative and contributed the largest
positive change. Kinetic energy also rose while thermal energy fell.
The data do **not** isolate an error in any single component. The
cooling law differs from C by only −7.90 × 10⁻⁶ in relative terms.
The change in the [gravity work balance](../../../crates/mhd-vector-pot/src/shearing.rs)
per area and time was +8.16 × 10⁻⁸, and the maximum integrated budget
error per area in this interval was 1.78 × 10⁻¹⁵. Neither accounts for
the observed excess.

Two post-hoc checks use only the saved rows. The middle half of the
interval [3.25,3.75] contributes 67.0% of the integrated residual.
Recomputing shear work with every other sample gives 10.2159% for
residual/C. Composite Simpson quadrature on all 17 samples gives
10.0530%. Both keep the same cooling and endpoint storage. These
sensitivity checks leave the original trapezoidal verdict unchanged.
They cannot recover the work between samples. A separate investigation
could record the actual face flux of azimuthal momentum in the local
shearing frame and the gravity shear power at each Runge–Kutta stage,
then compare their weighted integrals with the sampled stresses.

## Completed γ = 5/3 transient

All 81 samples and nine windows in the [complete log](../../RAW_OUTPUTS.md)
pass. Reconstructing the endpoint from all 1024 cells, including the
direct Fourier sum, gives a maximum absolute difference of
5.56 × 10⁻¹⁷ or less across the checked observables. Both cases agree
with their respective [earlier pilots](../sheet-stress/RESULTS.md)
through Ωt = 2 within the registered 10⁻¹¹ absolute limit.

| Window | Mean Q | Weighted α | Storage / C | Residual / C |
| --- | ---: | ---: | ---: | ---: |
| 0–2.5 | 1.54465 | 0.002924 | −85.35% | +0.033% |
| 2.5–5 | 1.46195 | 0.005344 | −71.09% | +2.194% |
| 0–5 | 1.50330 | 0.004079 | −78.54% | +1.064% |

Between the two halves, pressure fell by 9.08% and Q by 5.50% of their
full means. The change in weighted α was +12.10% of α_eq = 0.02.
Stored energy still supplied most of the cooling over the full
quarter cooling time.

## Reproduce the analysis

Run `python3 -B failure.py` in this directory. The [post-hoc reader](failure.py)
checks the receipts, archived controls and both histories. It requires
the [original reader](check.py) to reject the failed window and then
recomputes every field of that window independently. The JSON includes
the complete γ = 5/3 reduction, the γ = 2 prefix, component rates and
quadrature comparisons. Successful replay confirms the recorded stop.
It provides no release arguments and leaves the original gate unchanged.

## Stage-by-stage replay through Ωt = 4

The [replay](STAGES.md) identifies the largest term in the failed
window. For γ = 2, the contrast-dependent blend of the Riemann flux
with the more diffusive flux contributed **61.0%** of the original
residual. All four face terms together contributed 99.59%. Finer
sampling of cell-centred stress alone would miss almost all of the
difference. The table gives signed contributions per unit area and
time, with the original residual on the last line.

| Contribution in [3,4] | γ = 2 | γ = 5/3 |
| --- | ---: | ---: |
| Limited advective traces minus cell Reynolds power | +3.73085e−4 | +4.02758e−4 |
| Oblique pressure flux | −2.74379e−5 | −1.92239e−5 |
| Riemann flux minus both trace terms | +5.38239e−4 | +5.48263e−4 |
| Applied flux minus Riemann flux | +1.39981e−3 | +5.61798e−4 |
| Reynolds time sampling | +8.70448e−6 | +1.01176e−5 |
| Viscous time sampling | −1.27886e−7 | −1.19258e−7 |
| Gravity time sampling | +7.16734e−7 | +5.20229e−8 |
| Change in gravity work defect | +8.15962e−8 | +7.37576e−8 |
| Residual | +2.29307e−3 | +1.50372e−3 |

Both [REANA runs](stages/provenance.json) used revision `8c164c8b93`.
All 1,536 stage identities held. The largest single-step energy
residual after accounting for the actual flux was 3.36 × 10⁻¹⁶ or
less. The observer and the uninstrumented stepper produced identical
native bytes after each of 256 steps per case. Every one of the
65 saved stress rows per case matched the earlier run exactly.

**The registered cross-build checkpoint comparison failed** for both
cases. I specified an invalid expectation in the diagnostic plan.
The [checkpoint writer](../../../crates/mhd-vector-pot/src/shearing/checkpoint.rs)
includes the executable fingerprint in the image. The old and new
binaries differ. Agreement of the printed samples cannot prove that
every unprinted state word agreed across builds. The [reader](stages.py)
retains this failure, emits the [complete signed ledger](stages/summary.json)
and exits 1. Run `python3 -B stages.py stages` from this directory.
The physical stress criterion remains failed. The observed face
contribution cannot be counted as physical turbulent stress.

## Short grid and clock comparison

The [eight new runs](grid/provenance.json) reproduced the γ = 2
failure on 32² cells at both smaller timesteps. Refining to 64²
reduced its [3,4] residual from **10.094% to 1.755% of cooling**.
The blend contribution fell from 6.162% to 0.487% of cooling.
At either resolution, halving Δt from 1/128 to 1/256 changed the
residual by less than 0.0001 percentage points. The sensitivity is
primarily spatial on these two grids.

The table reports mean Q and instantaneous α averaged by trapezoids
over [3,4]. Residual and blend columns give percentages of measured
cooling. The blend is part of the residual.

| γ | Cells | Steps per Ω⁻¹ | Q | Mean α | Residual | Blend |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 32² | 128 | 1.48524 | 0.00717419 | 10.09385% | 6.16191% |
| 2 | 32² | 256 | 1.48524 | 0.00717419 | 10.09394% | 6.16193% |
| 2 | 64² | 128 | 1.48241 | 0.00762980 | 1.75520% | 0.48726% |
| 2 | 64² | 256 | 1.48241 | 0.00762980 | 1.75522% | 0.48727% |
| 5/3 | 32² | 128 | 1.46740 | 0.00729936 | 3.82706% | 1.42987% |
| 5/3 | 32² | 256 | 1.46740 | 0.00729936 | 3.82710% | 1.42988% |
| 5/3 | 64² | 128 | 1.46536 | 0.00771311 | 0.85784% | 0.08622% |
| 5/3 | 64² | 256 | 1.46536 | 0.00771311 | 0.85784% | 0.08622% |

The [registered replay](GRID.md) preserved all 32 window decisions.
Two windows failed stress balance. All cooling-law checks passed, with
largest relative error 2.45 × 10⁻⁵ or less. All 18,432 stage records
passed the power identities and no observer changed a native checkpoint.
The largest single-step energy closure error was 4.44 × 10⁻¹⁶.
Run `python3 -B grid.py grid` here for the [report](grid/summary.json).
Exit 1 retains the two failures. This short comparison does not
demonstrate saturation or release a longer duration.

## Contact-resolving low-order flux

The [opt-in comparison](CONTACT.md) reduced the original γ = 2,
32² residual from **10.094% to 7.866%** of cooling. The blend
contribution fell from 6.162% to 3.847%. All 16 new unit windows
met the existing stress and cooling limits. The four simultaneous
[default runs](control/provenance.json) reproduced every earlier
sample, stage and step boundary, including the failed window.

The table reports trapezoid means and signed powers over [3,4].
Every run used 128 steps per unit time. Percentages divide by
each run's own measured cooling.

| γ | Cells | Default residual | Contact residual | Contact blend | Contact mean Q | Contact mean α |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 32² | 10.0939% | 7.8656% | 3.8466% | 1.48480 | 0.00718543 |
| 2 | 64² | 1.7552% | 1.6249% | 0.3532% | 1.48240 | 0.00762870 |
| 5/3 | 32² | 3.8271% | 3.3822% | 0.9607% | 1.46727 | 0.00730336 |
| 5/3 | 64² | 0.8578% | 0.8450% | 0.0728% | 1.46535 | 0.00771260 |

The [REANA archive](contact/provenance.json) includes nine controls
and the four contact runs on revision `7812052761`. Across both rules
all 12,288 stage checks passed. Turning the observer on preserved the
native checkpoint bytes in every step. The largest one-step energy
closure error was below 3.97 × 10⁻¹⁶ and the largest relative cooling
error below 2.43 × 10⁻⁵. Run `python3 -B contact.py control contact`
here for the [paired report](contact/summary.json).

The change acts only on cell-average fluxes at nonzero sensor weights.
It alters subsequent states and fluxes. The new blend power cannot
be subtracted as a correction to the original trajectory. The new
option has not been qualified for general shocks or magnetic runs.
The original duration ladder remains stopped.

## Quarter cooling time with the contact flux

Both [registered 32² runs](CONTACT_DURATION.md) reached Ωt = 5 in
640 steps. All 18 windows passed. Turning down the excess shear
work did not produce a stationary state. Through time 5, stored
energy supplied **61.08% of cooling for γ = 2 and 78.68% for γ = 5/3**.
The pressure-weighted α reached only 37.00% and 20.41% respectively
of the equilibrium prediction when averaged over the full interval.

| γ | Interval | Mean Q | Pressure-weighted α | Storage / cooling | Residual / cooling |
| --- | --- | ---: | ---: | ---: | ---: |
| 2 | 0–2.5 | 1.54691 | 0.00309825 | −72.05% | +0.065% |
| 2 | 2.5–5 | 1.48163 | 0.00518575 | −49.44% | +3.887% |
| 2 | 0–5 | 1.51427 | 0.00411140 | −61.08% | +1.920% |
| 5/3 | 0–2.5 | 1.54465 | 0.00292375 | −85.35% | +0.033% |
| 5/3 | 2.5–5 | 1.46177 | 0.00534909 | −71.37% | +1.883% |
| 5/3 | 0–5 | 1.50321 | 0.00408128 | −78.68% | +0.916% |

The second-half pressure fell by 5.86% and 9.09% of the respective
full means. Both trajectories matched all 65 previously recorded
samples through Ωt = 4 within 10⁻¹¹. Independent reconstruction of
the endpoint cells gave a maximum absolute error below 5.56 × 10⁻¹⁷.

The [receipts](duration/provenance.json) include nine unit controls
and two histories on revision `2d3be3f555`. From this directory use
`python3 -B duration.py duration` for the [full reduction](duration/summary.json).
This comparison ends at a quarter cooling time. It does not release
the original failed ladder or establish saturated transport.

## Contact cooling-time ladder

**Cooling still draws mainly on stored energy.** Over one cooling
time it supplied 77.42% of the losses for γ = 2 and 86.95% for
γ = 5/3. Its contribution grew in the second half for both gases.
The pressure-weighted stress parameter α reached only 21.92%
and 12.74% of the respective equilibrium predictions over the full
duration. Neither trajectory represents saturated gravitoturbulence.

| γ | Interval in Ωt | Mean Q | Pressure-weighted α | Storage / cooling | Residual / cooling |
| --- | --- | ---: | ---: | ---: | ---: |
| 2 | 0–10 | 1.45629 | 0.00287457 | −73.04% | +1.0855% |
| 2 | 10–20 | 1.19269 | 0.00177494 | −84.03% | +0.0003% |
| 2 | 0–20 | 1.32449 | 0.00243586 | −77.42% | +0.6525% |
| 5/3 | 0–10 | 1.43325 | 0.00295890 | −84.70% | +0.5068% |
| 5/3 | 10–20 | 1.15083 | 0.00190683 | −90.46% | +0.0011% |
| 5/3 | 0–20 | 1.29204 | 0.00254829 | −86.95% | +0.3094% |

Between halves, pressure declined by 40.41% and 43.89% of the
respective full means. Q fell by 19.90% and 21.86%. Reynolds and
gravitational stresses both declined. In the second half, almost
all shear work came from the explicit viscosity.

The [registered stages](CONTACT_LADDER.md) ran in pairs on REANA.
Nine unit checks passed on revision `bde1644966`. Both 640-step
repeats matched all earlier rows, windows and endpoint cells exactly.
The 1,280-step and 2,560-step runs reproduced all common histories,
including the checkpoint digests from this build. All 28 windows per
full trajectory passed. The largest absolute energy residual was
7.866% of cooling and the largest relative cooling-law error was
below 1.325 × 10⁻⁵. Across the six endpoints the largest absolute
reconstruction error was below 8.89 × 10⁻¹⁶.

See the [receipts](ladder/provenance.json) and the reductions through
[5](ladder/through-5.json), [10](ladder/through-10.json) and
[20](ladder/through-20.json). From this directory use
`python3 -B duration.py ladder --through 20`. The 32² contact-flux
study ends here. The default flux retains its failed interval.
