# Disc milestones 1–3 · independent evidence

**Hydro fails three of five Q comparisons at 256². Magnetized comparisons are
blocked. Dust in the wide box has a heavier vertical tail, and its
energy budget still fails.** This report concerns the registered
[comparisons](PROTOCOL.md) only. [Reproduction, builds and data
requirements](REPLAY.md) cover the REANA receipts and external archives.
No solver defaults or acceptance thresholds changed.

## 1 · Seeded hydrodynamic saturation

The [square radial study](../sheet-onset/balanced/square/README.md)
ends with a narrow ring at Ωt = 18. The [seeded study](../sheet-turbulence/PROTOCOL.md)
tests a different problem. It requires ten complete trajectories,
four samples per unit time and all five pairs across grids.
[Independent reduction and input hashes](sheet.json) use copies
of the active series. All rows at the original 23:38 UTC cutoff
on 29 December 2026 (commit f284eb287) are unchanged in the later
archive. Times here are Ωt. The first complete required history was
**γ = 5/3, τ = 50, 256², seed 1**. On 200–600 its mean Q is
**2.45588872**, 0.09411 below the lower limit of 2.55.
The production judge gives the same Q and α. Its per-run table
can print a dash for failed checks because Q is judged separately.

| Diagnostic | Measurement | Limit | Result |
|---|---:|---:|---|
| Q | 2.455889 | 2.55–3.45 | fail |
| α, ratio of integrated stress and pressure times 2/(3γ) | 0.00834974 | within 10% of 0.008 | pass |
| Stored change / cooling | +6.491% | magnitude ≤10% | pass |
| Gap, whole / worst quarter | −2.119% / −3.005% | magnitude ≤10% | pass |
| Largest budget per area | 7.28×10⁻¹³ | ≤10⁻¹⁰ | pass |
| Halvings / steps | 4,940 / 169,535 = 2.914% | ≤5% | pass |

The mean Q rises through successive quarters, 2.0715, 2.3761,
2.6093 and 2.7667. Changes in storage span −15.15% to +30.17%
of cooling in those quarters. The 10% storage criterion is for
the whole interval only. Late values alone cannot replace it.
[All 17 maps](map_q.json) pass the [independent cell check](MAP_CHECK.md).
Averaging √(γP/Σ) over equal-area cells and dividing by 0.2π times
mean Σ reproduces simultaneous Q to 5.56×10⁻¹⁰ relative. The
25-unit cadence yields mean 2.45664. This supports a real drift
in the simulated state. It leaves the source of the drift open.

### Additional histories

These are the observed endpoints on 30 December 2026. The 512²
cutoff is 01:07 UTC. The last two original 256² histories were
collected at 01:23 UTC. The two 512² columns are independent
histories. All five replacements
now cover the entire superseded prefix, so lack of overlap can
no longer affect the replay verdict.

| γ, τ, seed 1 | Original 256² end | Superseded 512² end | Fast 512² end |
|---|---:|---:|---:|
| 2, 10 | 600 | 116.25 | 117.75 |
| 2, 20 | 600 | 117 | 150.25 |
| 2, 50 | 600 | 129.75 | 228.25 |
| 5/3, 20 | 600 | 138.25 | 168.5 |
| 5/3, 50 | 600 | 128.5 | 240.25 |

The completed original 256² seed-1 histories give the following
measures over 200–600. Storage and gaps are fractions of cooling.
The last gap column selects the signed quarter of largest magnitude.

| γ, τ | α | α₀ | Q | Stored | Gap | Worst quarter | Repeated |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2, 10 | 0.021852 | 0.022222 | **2.562330** | +0.23% | −1.90% | −2.02% | 2.63% |
| 2, 20 | 0.011153 | 0.011111 | 2.566194 | +2.30% | −1.93% | −2.06% | 2.90% |
| 2, 50 | 0.004561 | 0.004444 | 2.568419 | +4.24% | −1.63% | −2.20% | 2.91% |
| 5/3, 20 | 0.019403 | 0.020000 | **2.340097** | −0.47% | −2.52% | −2.67% | 2.88% |
| 5/3, 50 | 0.008350 | 0.008000 | **2.455889** | +6.49% | −2.12% | −3.00% | 2.91% |

All five pass the individual stress, storage, gap, budget and
repetition limits. The maximum open budget per area is 1.82×10⁻¹².
The original judge agrees on every verdict. The largest absolute
difference in common whole-interval measures across all seven
complete histories is 4.45×10⁻¹⁶ or less. Three Q failures remain.

* At γ = 2, τ = 10, Q is **0.26233 above** the upper limit of 2.30.
* Both τ = 20 cases must lie between 2.562330 and 2.568419, the
  γ = 2 values at 10 and 50. Only γ = 2 does. The 5/3 result
  is **0.22223 below** that interval.
* At τ = 50, γ = 2 clears 2.55 by 0.01842 and 5/3 misses as
  measured above.

At γ = 2, τ = 20 the three 256² seeds over 200–600 give
Q = 2.566194, 3.038798 and 3.007473 with α = 0.011153,
0.011042 and 0.011038. Their Q spread of 0.473 exceeds the
0.00609 range across the three cooling times for seed 1.
This is descriptive scatter within this grid and clock.
For 300–400 the three Q values are 2.624, 3.501 and 3.147.
The extra seeds have no limit. The γ = 5/3, τ = 10 comparison
twice stopped on the primitive-state positivity/finite check at
111.18452196, cell 40902. The repeated history goes from 111
back to 107.25. It is rejected by the cadence check. This gives
**no fragmentation classification**. No densest-cell value or
numerical rejection establishes a bound clump.

The [solver note](guard/OWNER.md) records the first integer clock
differences in all five fast replacements, before the cooling time
switches to the requested value at 10.
All five are **ineligible as replays**. Keep the 256² result separate
and review the clock choice before combining builds.
The [decision probe](guard/PROTOCOL.md) isolates the
guard on a uniform state. At dt = 1/8 the conditional build accepts
zero φ and the unconditional guard rejects on the cleaning bound.
Both accept 1/16 at zero φ and reject 1/8 with φ = 0.001.

In the [four seeded controls](guard/comparison.json) changing just
this guard is **sufficient to reproduce both historical clock
splits**. The variants agree in every printed quantity except
elapsed wall time before the split. At γ = 2 they then take
5,547 versus 5,580 steps, and at 5/3, 4,949 versus 5,027. The
[solver note](guard/OWNER.md) includes the later external protocol
change, individual IDs, residual discrepancies and the original
three runtime stops. All four targets were verified after the
[owner's runtime extension](guard/EXTENSION.md).

The next decision is whether to investigate Q sensitivity to
realization and mesh before any new saturation study. Keep the
original failures and judge any additional runs under their own
registered design. None of the five grid pairs is complete here.
The [five-case read-only audit](guard/FIVE.md) supports separate
restored histories. No full restored runs were launched here.

These are read-only copies of work already running outside this
thread. External Slurm jobs 613752/613753 covered the first four
256² rows, 613754/613755 the fifth and the controls (12 threads
per case). The superseded 512² job pairs in table order were
613756/57, 613766/67, 613761/62, 613771/72 and 613776/77. The
replacement 48-thread jobs were 613853, 613850, 613856, 613859
and 613862. No continuation of these jobs was submitted here.
The failed-control and completed-run stdout/stderr SHA-256 values
at inspection were respectively
`496174b16516c401899a3959f7b2a69e6a6de8a8fe23b087fc502e8f6537aa8a`
and `2fe9f7622ff8bdac771699a6649e11d77defa5d7e6d6e73fd9bf966476eec48b`.

## 2 · Ideal, resistive and zero-net-flux sheets

The [magnetic audit](MAGNETIC.md) lists the published targets,
existing pilot jobs, restart failures and exact source requirements.
The failed Q gate alone blocks escalation. Wait for a qualified
hydrodynamic parent. The resistive sequence then needs saturated
ideal parents at By₀ = 0.05 and 0.1. In particular, adding
resistivity at the same time as the first field skips that phase.
The long-wave zero-flux case requires both removing the old mean
and adding the sinusoid while preserving existing fluctuations.
The external driver's single wave event leaves the old mean.
A joint switch and measured event ledger need solver-owner review.
No magnetized series was run or credited here.

## 3 · Stratified gas and dust

### A width difference in the wings of the layer

[Reconstructed archived profiles](pictures.json.gz) agree with
the original five layer measurements per box to 3.20×10⁻⁶
relative or better. The 26 equally weighted pictures in each box
span 50–100. The nominal resolution is five cells per initial
scale height H₀ in both, with 130,346 and 518,424 gas cells.
The 60-bin RMS uses pooled masses. The other height estimate
uses the two-sided dust density crossing and Gaussian gas fit
of the [61-bin observer](../dust-flux/PROTOCOL.md) at the same times.

| Quantity | D, width 20 | W, width 40 | W/D − 1 |
|---|---:|---:|---:|
| Gas RMS | 0.57487 | 0.67396 | +17.24% |
| Dust RMS | 0.25205 | 0.33432 | +32.64% |
| Dust / gas RMS | 0.43845 | 0.49606 | +13.14% |
| Mean fitted Hg | 0.48233 | 0.56140 | +16.39% |
| Mean crossing Hd | 0.17165 | 0.21041 | +22.58% |
| Mean instantaneous Hd/Hg | 0.35678 | 0.37458 | +4.99% |
| Sound speed | 0.97267 | 1.08066 | +11.10% |
| Mean square vertical gas speed | 0.09679 | 0.14612 | +50.97% |

Both original RMS limits of 15% fail. The dust widths span only
1.56 and 1.93 dust-weighted cell sizes against the required 1.5.
The ratio of mean crossing to mean fitted width is 0.35587 and
0.37479. Taking the heights from the mean profiles gives 0.34981
and 0.35651 instead. Fitting or changing bins cannot resolve a cell.

The log increase in dust RMS is 0.28248. Of that, 0.15903 (56%)
is the gas increase and 0.12345 is the dust-to-gas height change.
The gas term splits into 0.10528 in sound and 0.05375 in Hg/sound.
These are multiplicative identities. They cannot assign causes.

The [height cuts](tails.json) localize the excess. Dust above
|z| = 0.5 H₀ increases from 5.94% to 13.12% of the dust mass and
accounts for **90.99%** of the added dust second moment. Between
0.5 and 1 H₀ alone the share is 66.97%. In (Hd/Hg)² the contribution
from above 0.5 is 140.74% of the net change because the inner layer
partly offsets it. Above one H₀ lies 83.22% of the added gas second
moment. Displacements of individual 1 × 1 columns account for
just 5.92% of the added unbinned dust second moment and 0.66%
for gas. Those fractions decrease at sides 2 and 5. Within-column
spread dominates on all three scales.

![Dust second moment by distance and the five signed energy intervals](width.png)

The left panel folds the layer about the midplane and divides
each bin's mass by the full dust mass before multiplying by z².
At right, triangles show a separate estimate of gravity outside
the walls. The circles retain the original in-box stress.

### Energy still fails in the wide box

The stress/pressure ratio changes from 0.09262 to 0.09512
(+2.70%, limit 20%). This agreement does not close the budget.
[Signed residuals](results.json) include owed gravitational energy,
added heat, cooling and integrated shear work. Printed mass drift
is zero. Over 50–100 W stores 0.06156 per area while D releases
0.31524. The short final segment alone overstates the width effect.

| Window | D residual / cooling | W residual / cooling | W/D − 1, centroid dust RMS |
|---|---:|---:|---:|
| Original, 20–200 D and 20–100 W | +3.29% | **+5.60%** | — |
| 20–50 | +3.08% | +5.65% | +22.96% |
| 50–100 | +3.17% | +5.56% | +32.36% |
| 50–60 | +3.03% | +4.63% | +24.35% |
| 60–70 | +4.40% | +6.12% | +25.29% |
| 70–80 | +3.62% | +5.99% | +23.85% |
| 80–90 | +2.12% | +4.08% | +27.16% |
| 90–100 | +2.63% | +6.94% | +67.05% |

The 5% original energy limit is unchanged. The matched subwindows
are diagnostic. W already misses 5% before 50 and again during
the measurements. No clean box-size inference is possible from
these two histories.

### A possible source of missing work

The [driver](../../../crates/galaxy-sim/examples/disc.rs) sums
gₓgᵧ/(4πG) over the gas cells. The [gravity solver](../../../crates/galaxy-sim/src/layer.rs)
assumes a vacuum beyond the walls, where nonuniform modes still
have a horizontal field. The [registered estimate](EXTERIOR.md)
integrates that exterior field analytically from each archived
mass distribution. Long modes decay slowly with distance from
the wall. At wavelengths ≥20 the narrow box has only axis modes
with zero cross stress, while the wide box has oblique modes.

| 50–100, as percent of recorded cooling | D | W | W − D, points |
|---|---:|---:|---:|
| In-box gravitational work | 57.628 | 73.085 | +15.458 |
| Reynolds work | 34.976 | 22.019 | −12.957 |
| Registered residual on this window | 3.166 | 5.557 | +2.391 |
| Exterior work, λ ≥ 20 | 0.000 | 1.607 | +1.607 |
| Exterior work, λ ≥ 10 | 0.504 | 3.828 | +3.323 |
| Exterior work, λ ≥ 5 | 0.801 | 4.462 | +3.661 |
| Residual minus λ ≥ 5 estimate | 2.365 | 1.095 | −1.270 |

The cuts are cumulative. The estimated exterior work at λ ≥ 5
exceeds the W minus D residual difference in every ten-unit block.
In W alone it accounts algebraically for 80% of the matched
residual. [The interval estimates](exterior.json) suggest a
specific measurement to request from the solver owner, simultaneous
in-box and vacuum stresses at the full history cadence.

At spacing 0.1, changing the stress integral to Simpson's rule
moves either matched residual by less than 0.003 percentage points.
On the original W interval 20–100 it gives 5.601% against 5.604%.
Left and right sums still give 5.546% and 5.662%. But the exterior
estimate has only [26 frames](modes.json). Using that same coarse
spacing of 2 even for the known interior terms changes the matched
residual to 5.987% and 6.561% for D and W. These errors are large.
The exterior estimate also omits softening and shorter modes.
It cannot establish that the budget closes or account for all
changes in the simulated gas.

### What the grain velocities add

At 100 the sealed native dust momenta and picture geometry recover
one simultaneous profile in each box. The earlier pictures have no
dust velocity. Four new rows per box from those states measure the
next 0.4. The D continuation repeats **every printed physical column**
of the original continuation over those rows. This interval covers
4% of one cooling time. It cannot replace flux sampling over 50–100.

| 100–100.4 | D | W |
|---|---:|---:|
| Mean crossing Hd | 0.16079 | 0.25240 |
| Mean fitted Hg | 0.43271 | 0.57507 |
| Mean instantaneous Hd/Hg | 0.37159 | 0.43915 |
| Outward signed covariance C | 0.0006493 | 0.0012920 |
| Outward gas-density-weighted gradient K | −0.014655 | −0.007803 |
| Slope from fitting C = −Dᶻ K | 0.03175 | 0.12024 |
| Relative RMS fit residual | 44.24% | 52.89% |
| Signed energy residual / cooling | +2.15% | +2.89% |

C uses the grain velocity and its **volume** mean. K differentiates
the dust/gas ratio at adjacent bins. Each of the 20 off-centre
bins inside |z| ≤ 1 has C opposing K on all five frames per box.
The covariance almost doubles and the gradient magnitude falls
by 47% in W. A single fitted slope leaves large residuals and
changes in time. W falls from 0.12655 to 0.10705 between the two
endpoints. These dimensional-code slopes (H₀²Ω) do not measure
a steady α_z or establish a turbulent diffusion law.

### Resolution control at startup

The same model starts at both widths with two physical resolutions.
Centroid RMS here is from trapezoidal mass-weighted histories,
while Hd/Hg is the mean of simultaneous density measurements.

| 0–0.4, width and cells/H₀ | Gas RMS | Dust RMS | Hd/Hg | Slope | Energy residual |
|---|---:|---:|---:|---:|---:|
| 20, 5 | 0.58755 | 0.55627 | 0.90361 | 0.07664 | +0.535% |
| 40, 5 | 0.58754 | 0.55626 | 0.90258 | 0.07542 | +0.482% |
| 20, 7 | 0.58744 | 0.55533 | 0.89465 | 0.06706 | +0.261% |
| 40, 7 | 0.58744 | 0.55531 | 0.89421 | 0.06585 | +0.218% |

At fixed resolution the initial width effect on dust RMS is below
0.003%. Refinement reduces the fitted slope by about 13% in both
boxes. Initial concentration is uniform by construction. The four
runs have 12–16 exact zero gradients in the selected bins and a
roundoff-sensitive initial slope. No physical meaning attaches
to the initial quotient. Altogether the six bounded runs have
maximum mass drift 1.12×10⁻¹⁵, maximum per-area mass discrepancy
4.62×10⁻¹¹ and full 61-bin coverage. All new binary64 profiles
recover total volume at printed precision. The reconstructed first
endpoint volume errors are below 2.42×10⁻¹¹.

**Next decision.** Measure the exterior stress at full cadence
alongside the original budget before a longer or finer campaign. Retain all
grain velocities at the common cadence and distinguish changes in
the tail from changes of the fitted central width. The [earlier
gas-only A/B sound-speed failure](../gravitoturbulence/README.md)
of 26.4% against 10% stands. Startup resolution does not qualify
settled resolution. The [published comparison](../riols-comparison/README.md)
uses other cooling, loading and Stokes numbers. These measurements
cannot validate Riols et al. (2017, 2020) or the pending paper II.
