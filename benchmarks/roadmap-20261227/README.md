# Roadmap evidence for 27 December 2026

The [roadmap](../../docs/ROADMAP.md) records 130 of 142 items checked.
Since the 26 December count, three sheet items, three stratified disc
items, three dark matter items and the gas sampling measurement have
been checked. Scoped engineering
decisions can coexist with failed physical criteria. The original C03
failures, evolving gauge and nonlinear limitations, high-contrast
collapse failures and replicated M3 state remain on record.

## Three open issues

The matched power and halo limits of issue 66 [passed later that day](../cosmology/nonlinear-clock/MATCHED.md)
with adaptive steps.

Issue 15 was [closed later that day](../gravity/ISSUE_15.md) on a magnetized slab.
Its open part moved to [issue 492](https://github.com/arm2arm/openmhd-rs-/issues/492).

| Issue | What the data show | What remains unresolved |
| --- | --- | --- |
| [#9 · 3D MHD](https://github.com/arm2arm/openmhd-rs-/issues/9) | In the [recovered maps](../mhd-archive/README.md#comparison-with-the-published-images), the vortex magnetic energy differs from CT by 15.70% fixed and 20.47% rigid on the displayed slab. [Three full crossings](../m2/inclined-tube/RESULTS.md#one-full-crossing) pass the engineering checks. None of the [six profiles](../m2/inclined-tube/faces/RESULTS.md#half-a-box-crossing) matched both Figure 15 measurements. | The 64³ maps resolve less structure than the published 256³ examples. The [discrete tube](../m2/inclined-tube/rectangular/RESULTS.md) starts with 84.95% and 93.59% of the continuum energy at N = 16 and 32. At N = 32 both fixed-grid ratios still lie outside the published stroke ranges. Agreement on a deforming grid remains open. |
| [#15 · self-gravity](https://github.com/arm2arm/openmhd-rs-/issues/15) | [Adding the guide field](../gravity/blob-surface/field/RESULTS.md) reduces the change in specific angular momentum by 0.569 and 0.225 percentage points on 8³ and 16³ with periodic gravity. With [isolated gravity and periodic gas faces](../gravity/blob-surface/isolated/RESULTS.md), signed face work closed the total energy budget within 5.50 × 10⁻¹². | Both positive-spin magnetic face runs lost entropy on every step. The short fixed grids cannot establish an escaping wind or high-contrast cloud collapse. |
| [#66 · matched cosmology](https://github.com/arm2arm/openmhd-rs-/issues/66) | [Six original histories](../cosmology/nonlinear-clock/HISTORY.md) retain their measured halo and power differences. At one late epoch [holding the split fixed](../cosmology/nonlinear-clock/late-force/physical/RESULTS.md) reduces force errors by about eightfold per mesh doubling. | A short [late restart](../cosmology/nonlinear-clock/LATE.md) passes all six adaptive cases. The coarse shared step misses both particle error limits. The full matched power and halo criteria still fail. |

For the isolated low-contrast gas, a [bound on all convex face splits](../gravity/blob-surface/isolated/entropy/RESULTS.md)
excludes nonnegative entropy change in 220 of 256 complete steps
at fixed transfers. The other 36 have a feasible split at the
recorded state. No modified trajectory was evolved.

The separate unmagnetized [initial cloud](../gravity/collapse-initial/README.md)
passed all nine static field and mass checks. All 18 [radial reference
runs](../gravity/collapse-radial/RESULTS.md) reached t = 1.25, including
half-step, larger-domain and lower-ambient controls. The 256 to 512
grid change passed the profile limits and failed the shock-location
requirements at every softening.
At ε = 0.025 the [1,024-grid follow-up](../gravity/collapse-radial/finer/RESULTS.md)
agreed on the measured radius at 0.80 but differed by one fine face
at both surrounding times. The discrete middle-epoch check passed.
At [2,048 cells per radius](../gravity/collapse-radial/resolution/RESULTS.md)
both the grid shift and the fine spacing met the 0.5% budget at
all three times. The largest profile change was 0.0541% or less.
This result covers one softening in spherical, unmagnetized gas.

## The twelve unchecked items

**M6a and M6b · three items.** The [transport](../discs/sheet-transport/RESULTS.md)
and [linear instability](../discs/sheet-instability/RESULTS.md) controls
pass. The [sheet energy records](../discs/sheet-balance/RESULTS.md)
isolate work from the low-order flux. After [one cooling time](../discs/sheet-balance/RESULTS.md#contact-cooling-time-ladder)
the contact-flux runs still draw 77–87% of cooling from stored energy.
In the [cooled radial wave study](../discs/sheet-cooled/RESULTS.md#short-linear-response-on-the-finer-ladder)
the final density errors fell from 7.26% and 9.30% on 64² to 1.29%
and 1.67% on 128². The four laminar controls show why matching α
alone cannot establish gravitational transport. Four [finite-amplitude
runs](../discs/sheet-onset/RESULTS.md) reached the face CFL limit before
Ωt = 6. The [stage records](../discs/sheet-onset/limits/RESULTS.md)
show that wave speeds and diffusion used up the combined allowance
in the second stage. Both radial controls passed. With [step halving
after rejection](../discs/sheet-onset/dyadic/RESULTS.md), all twelve
runs reached six, but 16 of 84 windows failed the energy limit.
All [four quadratures](../discs/sheet-onset/dyadic/SAMPLING.md#results)
retain these energy discrepancies. The [face-trace sensor](../discs/sheet-onset/trace/RESULTS.md)
passed all 84 energy checks. Both starting steps and both leading
waves failed the pressure check for γ = 2 between 4 and 5. The
largest discrepancy was 0.00110824 against 0.001. [Finer sampling](../discs/sheet-onset/cadence/RESULTS.md)
on identical trajectories passed all 84 windows at both 32 and 64
intervals per unit. The original 16-interval failures reproduced.
The [six-unit replay](../discs/sheet-onset/extended/RESULTS.md)
reproduced all 32,882 accepted steps before the next release.
The [twelve-unit histories](../discs/sheet-onset/extended/RESULTS.md#through-ωt--12)
passed all 180 windows at both finer sampling rates. In [6,12]
the leading waves exceeded the radial and viscous stresses and
released energy from storage. [Through 18](../discs/sheet-onset/extended/RESULTS.md#through-ωt--18)
all 32 transport comparisons passed. The group failed overall
because the four radial controls missed the energy limit in 22
windows at both finer sampling rates. The worst discrepancy was
3.498 times cooling. The [integrated stage powers](../discs/sheet-onset/extended/stages/RESULTS.md)
reproduced the discrepancies. Of 16 failed unit windows, 14 had
their largest contribution from the difference between high-order
Riemann and mean trace fluxes. Blending led in the remaining two.
[Stored energy](../discs/sheet-onset/extended/DRIFT.md)
continued to supply cooling in the leading waves, with substantial
changes in their stress between the halves of each six-unit interval.
The [pressure-supported calculation](../discs/sheet-onset/balanced/RESULTS.md#through-ωt--18)
passed all 276 windows through Ωt = 18 at both finer sampling rates,
including the late radial checks. Its two radial ridges are less
than four columns wide at half peak. A [repeated four-row strip](../discs/sheet-onset/balanced/strip/RESULTS.md)
cannot reproduce the conserved cells at γ = 5/3 for either cap.
The [full-width comparison](../discs/sheet-onset/balanced/square/README.md)
has 12 first-stage submissions and no resolution verdict yet.
Stored energy still contributes
about 65% of late cooling for the unshifted γ = 2 wave at cap 1/512.
Saturated stress and the magnetised run series remain open.
The [joint vertical tests](../discs/joint-vertical/RESULTS.md) support
the coupled force calculation. [Riols comparisons](../discs/riols-comparison/README.md)
still miss resolution and width limits. The [four endpoint dust maps](../discs/riols-comparison/profiles/RESULTS.md)
yield two-sided widths. The [matched centroid histories](../discs/riols-comparison/sampling/RESULTS.md)
show that the final D ratio is 0.0663 below its long-window value.
In the [short dust histories](../discs/dust-flux/RESULTS.md)
the concentration gradient is initially too small to infer a reliable
diffusion coefficient. The [two-stream experiment](../discs/dust-flux/lanes/RESULTS.md)
recovered the predicted sign reversal on both grids in a controlled
flow with a measurable concentration gradient.

**C1 · three items.** Two of them were [closed later that day](../cosmology/nonlinear-clock/MATCHED.md).
Force and clock convergence on the matched
conditions, adaptive evolution over the full history and the
power and halo comparison are separate requirements. Keep the
[50.37% softening response](../cosmology/nonlinear-clock/softening/RESULTS.md)
in view when changing the grid. Over a = 1 to 1.0048 the [same change
in softening](../cosmology/nonlinear-clock/softening/trajectories/RESULTS.md)
changed velocities by 9.70 km/s RMS. All three time comparisons
passed. The halo counts stayed fixed even as membership changed.
At all three evolved epochs,
[tightening the opening](../cosmology/nonlinear-clock/opening/RESULTS.md)
reduced force errors for both multipole orders. The initial walk
accepted no groups. The [shared-clock opening comparison](../cosmology/nonlinear-clock/opening/trajectories/PROTOCOL.md)
uses six early controls and ten late restarts on the two finer clocks.
Its [launch record](../cosmology/nonlinear-clock/opening/trajectories/launch.json)
binds all 16 commands to those starting states. The [active import study](../cosmology/treepm/distributed/active-imports/RESULTS.md)
measures transferred particle counts on simulated ranks. It provides
no cluster timing. The [stricter inventory checks](../cosmology/nonlinear-clock/HISTORY.md#inventory-controls-on-27-december-2026-utc)
preserve the original power and halo decisions. All five
[high-redshift starts](../cosmology/nonlinear-clock/ADAPTIVE.md#early-controls-and-full-history-launch-on-27-december-2026-utc)
passed. The five full histories started at 02:22 UTC. The [coarse
clock](../cosmology/nonlinear-clock/CLOCKS.md) reached a = 1 with
976 mixed intervals and 82,866,635,843 scheduled pair kicks. The
local run reached the same endpoint with 1,230 mixed intervals
and 161,628,005,017 pair kicks. The 256³ mesh run finished 3,328 steps
with 1,953 mixed intervals. The fine PM512 clock reached a = 1
with 1,896 mixed steps and 88,103,004,142 kicks. These four compact records are
separate from the five-history release. The [individual particle
comparison](../cosmology/nonlinear-clock/particle-clocks/RESULTS.md)
shows that the largest 1% accounted for about 69% of the squared
displacement at the first saved epoch and 31% at the last. The [outer softening
checks](../cosmology/nonlinear-clock/softening/histories/SHORT.md) at
0.005 and 0.020 passed all 32 late power comparisons and preserved
every retained particle pair over a = 1 to 1.0048. Full history
sensitivity to softening remains unmeasured.

**C2 · four items.** The [face records](../cosmology/coupled-box/entropy-faces/RESULTS.md)
locate entropy losses. An [explicit dissipative exchange](../cosmology/coupled-box/common-viscosity/RESULTS.md)
passes short common-epoch budgets while adding excess heat. In the
[24-case follow-up](../cosmology/coupled-box/common-viscosity/refinement/README.md)
both methods added less heat with grid refinement. The 16³ limited-linear
case failed the clock criterion. On the [finer clocks](../cosmology/coupled-box/common-viscosity/tail/README.md)
both methods passed at 16³. Plane budgets reproduce the earlier loss
of cancellation and the rising linear excess over local deficits.
The [work discrepancy](../cosmology/coupled-box/common-viscosity/source-split/README.md)
persists after time refinement. The [initial force comparison](../cosmology/coupled-box/common-viscosity/covariance/RESULTS.md)
shows that matching face work with a reflected correction worsens
the force on all three grids. In a separate [smooth material sheet](../cosmology/coupled-box/material/RESULTS.md)
all 45 intervals satisfied the work checks. On the finest clock the
maximum density difference grew from 4.49 × 10⁻⁸ to 6.03 × 10⁻⁸
with grid refinement. The second difference fell to 1.38 × 10⁻⁸
when measured on [the same 16 mass intervals](../cosmology/coupled-box/material/RESULTS.md#why-the-largest-density-difference-grows).
All six [longer material histories](../cosmology/coupled-box/material/precursor/RESULTS.md)
reached a = 0.3990756424 with their layer order intact. At 32 layers
on the finer clock they contained 1.17% less heat than the fixed
Drift run and 1.86% less than limited linear. Motion within the
fixed slabs carried 12.52% of the moving layers’ heat in kinetic
energy. Mixing this into the heat would reverse both comparisons.
The [isolated collision](../cosmology/coupled-box/material/collision/RESULTS.md)
added a compression-only pressure. On 256 layers the shock speed
was 0.87499 versus 0.875. The total log entropy change at the
finer time step differed from the analytic value by 0.191%.
All three profile errors fell with grid refinement. Time refinement
increased the density and pressure errors on the two finer grids.
In the [expanding sheet](../cosmology/coupled-box/material/crossing/RESULTS.md)
the quadratic pressure produced heat before particle reversal.
On the finer clock the first central reversal moved from a = 0.44639
to 0.43443 as the layer count rose from 16 to 64. On 64 layers
all 90 samples after the cold fold through the second release met
the independent jump checks. [Accounting for entropy](../cosmology/coupled-box/material/crossing/jump/RESULTS.md)
excluded a common ideal jump in each. The 64-layer run at 192
stopped at step 173. Its [pressure response](../cosmology/coupled-box/material/crossing/iteration/RESULTS.md)
at the last accepted step was over twice as large as on the
finer clock. The calculation excludes gravitational derivatives.
[Smaller trial gas corrections](../cosmology/coupled-box/material/crossing/relaxed/RESULTS.md)
recovered the endpoint within the same iteration limit. They
increased the iteration count over the common histories. None of
the 282 samples after the fold supported a common jump.
At [128 layers](../cosmology/coupled-box/material/crossing/refine/RESULTS.md)
the heat excess before the fold fell from 8.95% to 2.49%. No common
jump survived the 563 post-fold frames. When each grid selected
its own flanks the entropy shortfall decreased on refinement. It
increased at all 36 comparable times with the same physical intervals.
The [finite-width balance](../cosmology/coupled-box/material/crossing/budget/RESULTS.md)
locates 89% of the post-fold entropy production in the two layers
omitted by the 128-layer flank measurement. An isolated collision
recovers a speed of 0.874957 against 0.875 at 256 layers and rate 32.
All 751 original post-fold boundaries per side still failed the
joint jump screen in the expanding sheet.
[Exact compression work](../cosmology/coupled-box/material/crossing/budget/affine/RESULTS.md)
on the recorded paths changed none of those decisions. At 128/768,
merging pairs of layers before computing the compression source
increased the post-fold change in K/K₀ from 0.620 to 1.845. Using
the actual coarser trajectory brought it back to 0.664.
The [paired pressure experiment](../cosmology/coupled-box/material/crossing/paired/RESULTS.md)
kept 128 live layers and 128 particles. At both clocks, pre-fold
excess heat increased from 2.49% to 8.91%. The change of trajectory
offset 9.73% of the direct increase in the mass-weighted K source.
After the fold that offset rose to 99.5%. The [flank comparison](../cosmology/coupled-box/material/crossing/paired/support.png)
shows why the shock measurement remains open. Both clocks admitted
overlaps on their own grid cells. None of the 188 shared physical
samples per side admitted a common jump.
The [power comparison](../cosmology/coupled-box/material/POWER.md)
uses 30 earlier fixed-cell records and retains the differences
between signed and absolute sums.
The [pre-crossing profiles](../cosmology/coupled-box/shock-profile/README.md)
do not resolve the shock. [Rebuilding volume weights](../m4/adaptation/volume/stream/RESULTS.md)
bounds temporary gas weights. [Moving-face entropy estimates](../m4/adaptation/volume/work/entropy/RESULTS.md)
preserved all twelve synchronized states. The number of negative
local residuals changed from 40 to 112 per 256 updates with the
choice of interpolation. The [deforming gas control](../cosmology/volume-expansion/RESULTS.md)
combines expansion with reciprocal short forces on 27 cells and
27 particles. Both restarts matched. The signed defect in the
expanding 30³ case fell by only 0.025% on halving the step.
The [independent PM reconstruction](../cosmology/volume-expansion/ASSIGNMENT.md)
agrees with the stored binding changes. Changing the cell widths
contributed 56.1% of the [signed gas motion term](../cosmology/volume-expansion/SHAPE.md#results)
in the expanding four-step 30³ case. An [independent frozen-force
check](../cosmology/volume-expansion/adjoint/RESULTS.md) balanced power
at the price of a 34.72% RMS change in gas acceleration for its
Gaussian kernel. With [live gas quadrature](../cosmology/volume-expansion/sites/RESULTS.md)
the peak dark matter RMS acceleration error in expansion was 10.49
times larger with retained sites than with regenerated sites at
the finest sampling. The comparison covers continuous deformation.
Split and merge during expansion need a separate measurement.
In the [magnetic expansion study](../cosmology/magnetic-expansion/RESULTS.md)
absolute limits pass while the original refinement test fails. The
[native harmonic update](../cosmology/magnetic-expansion/HARMONIC.md)
and [time-splitting analysis](../cosmology/magnetic-expansion/TIME_SPLIT.md)
explain separate numerical sensitivities. In the [static strip
comparison](../cosmology/magnetic-expansion/screen/RESULTS.md) the
screen scale accounts for 98.95% of the signed initial change with
width. The [longest-side screen](../cosmology/magnetic-expansion/extent/RESULTS.md)
passed all six joint refinement comparisons. At N = 32 it brought
the signed change in the final magnetic amplitude on doubling the
width below 1.55 × 10⁻⁹ on both clocks. The original volume
correction failed three comparisons. [In-place expansion](../cosmology/magnetic-expansion/extent/live/RESULTS.md)
preserved all eight final waveforms exactly. All 272 resumed
checkpoint images matched.
The [source review](../cosmology/magnetic-expansion/CONVENTIONS.md)
records the differences between the printed equations and the
variables used in the code. In [two homogeneous boxes with joint gravity](../cosmology/magnetic-expansion/joint/RESULTS.md)
the final physical density, pressure and nonzero field ratios were
0.512, 0.32768 and 0.64. All 34 restart states agreed. [All eight
perturbed boxes](../cosmology/magnetic-expansion/growth/RESULTS.md)
passed the linear growth, phase and clock checks. With the transverse
field, the gas error fell from 0.391% to 0.138% as the particle
error rose from 0.048% to 0.144%. The raw work defect persisted
under time refinement. The [moving magnetic expansion cases](../cosmology/volume-expansion/magnetic/RESULTS.md)
passed 32 intervals and four restart comparisons. The expanding
offset defect with the guide field fell from 1.30430 × 10⁻¹⁰ to
1.30394 × 10⁻¹⁰ in code units when the time step was halved.
The matched AREPO comparison remains open.

**C3 · two items.** Existing isolated source and expanding gas tests
do not establish a validated cosmological MHD model with cooling,
star formation and feedback. Galaxy populations and zoom comparisons
depend on those outstanding requirements.

## Verify the archive

From the repository root, use Python 3.9 or later for the packet
check and the compact matched-box replay.
First [download the large raw outputs](../RAW_OUTPUTS.md), which are kept
outside Git.

    python3 -B benchmarks/roadmap-20261227/verify.py
    python3 -B benchmarks/roadmap-20261227/replay_recent.py
    python3 -B benchmarks/cosmology/replay_matched_boxes.py --source bundle --json
    python3 -B benchmarks/cosmology/nonlinear-clock/history.py tests/reference/c1_nonlinear_clock/matched-history.json
    python3 -B benchmarks/m4/adaptation/volume/stream/inspect_stream.py benchmarks/m4/adaptation/volume/stream/rows

[The inventory](inventory.json) covers **2,457 REANA outputs in 167 manifests**
and 90 additional files tied to individual runs. Fifteen processes exited
with status 1. One was the [original γ = 2 balance stop](../discs/sheet-balance/RESULTS.md).
Four [fine clock attempts](../cosmology/coupled-box/common-viscosity/tail-attempt/README.md)
stopped at the input parser, before the first physical step.
Four [leading-wave histories](../discs/sheet-onset/RESULTS.md)
stopped at their original timestep bound.
The first [path-order test](../cosmology/volume-expansion/SHAPE.md#correction-to-the-path-order-control-before-reduction)
incorrectly expected a nonzero interaction on a symmetric path.
The corrected check retains that cancellation and requires the
analytic result on an asymmetric path.
The [first synthetic sheet replay](../discs/sheet-onset/extended/first-controls/README.md)
omitted a source residual. The corrected example and all its peers passed.
The [first square receipt](../discs/sheet-onset/balanced/square/PROTOCOL.md#synthetic-receipt-correction-before-any-trajectory)
incorrectly declared an extra newline after the completion digest.
The reader rejected the fixture before any new history ran.
The [expanding material solve](../cosmology/coupled-box/material/crossing/RESULTS.md#the-final-group-stopped-at-the-iteration-limit)
exhausted its 32 iterations on the 64-layer coarse clock.
The [strain-dependent pressure](../cosmology/coupled-box/material/collision/strain/RESULTS.md)
also reached its iteration limit at 256 layers and rate 16. The replay
checks the 1,257 accepted intervals and the five completed histories.
The [calibration controls](../cosmology/coupled-box/material/crossing/budget/versioned-controls/provenance.json)
verify the localization routines after separating the digest-pinned
original collision reader from the new strain calculation.
The [original N = 32 tube seed](../m2/inclined-tube/rectangular/RESULTS.md)
exceeded the default geometry capacity. The larger-capacity build
reproduced the coarse seed byte for byte and passed both seed checks.
Other physical comparisons can fail even when the executable exits
successfully.
[The verifier](verify.py) checks unique workflow names, recorded
resources, solver fingerprints, packet digests, gzip decoding,
recorded newline removal and identified sidecars. It checks the
16 inputs to the historical reduction, the four maps, two
signed Ewald sample archives, both original [Figure 15 panels](../m2/inclined-tube/figure-15/README.md)
and all 495 digitized path vertices. Ten early Python test records lack
an exit field. The verifier checks the named method and single-test
success for every archived Python unittest and exact Rust test with
a successful log, including those ten records. It also checks the
registered campaign inventories and their harnesses. The [three reader
controls](controls/provenance.json) include zero selected tests,
wrong methods and missing cases.

The [recent replay](replay_recent.py) runs the receipt audit and
recomputes the original and finer cooled-wave decisions, both
historical matched-box verdicts, the high-redshift receipt inventory
and both gas-heating ladders. It also checks the four face CFL stops,
the signed dust tests, four opening sweeps and the direction of the
gas force error on all three grids. It reproduces the signed spin
budgets, all twelve moving-face entropy comparisons and the exact
stage of all four rejected sheet steps. It replays the twelve dyadic
histories, the fourteen trace and control histories, their time
sampling, all twelve finer-sampling histories, three magnetic strip
measurements, both sets of homogeneous boxes, eight perturbed boxes,
twelve material sheets, the density and initial power comparisons
and all [six tube profiles](../m2/inclined-tube/faces/RESULTS.md) at
both lengths. The [stage replay](../m2/inclined-tube/faces/induction/RESULTS.md)
checks 768 predictor and corrector records and reconstructs the six
complete native outputs at 64 steps. Compact lost 2.64% of its initial
energy almost entirely in the face update. Screened lost 2.54% almost
entirely in field recovery. The rectangular replay checks both seeds, the three
coarse trajectories against the earlier solver and all three fine
trajectories through t = 1/16. The [full-crossing launch](../m2/inclined-tube/rectangular/full/launch.json)
replay binds all 23 controls to the prior short release, the solver hash,
the three workflow identities and their resource requests. The
[fixed N = 32 replay](../m2/inclined-tube/rectangular/full/FIXED.md)
checks 4,096 stages and all ten readings against Figure 15. The
three-motion verdict remains unset until all histories are available.
The extension replay checks all twelve histories
at lengths 6, 12 and 18. It preserves the 22 energy failures
and recomputes 72 stress and drift records. It also checks the
18 integrated work records in each radial history against the
original samples at all three cadences. The [radial pressure support
experiment](../discs/sheet-onset/balanced/RESULTS.md) passed the
276 numerical windows through 18 at both finer rates. Its replay checks
all three release manifests, integrated work and radial concentration
with both equations of state. The cloud replay checks eight matched field
pairs, all four gravity contrasts and the original guide records.
It also verifies the isolated work and field pairs, the 256 stored
entropy brackets, the static projections, all original radial pilots
and full trajectories, their failed reference decisions and both
five-case grid doublings. Recomputing the bounds from individual
face transfers requires the [native streams](../gravity/blob-surface/isolated/entropy/RESULTS.md#reproduction).
The magnetic replay checks the initial rates, both length scales,
the in-place expansion source and all 272 resumed intervals.
For the [pre-fold comparison](../cosmology/coupled-box/material/precursor/RESULTS.md)
it checks all three releases and recomputes eight fixed-volume pairs.
Add `--material-paths` to reconstruct the gravitational loads and
pressure work for all 1,323 recorded intervals, including repeated
prefixes.
The gas collision replay checks all 21,504 step summaries and
reconstructs the pressure and entropy updates for 198 stored
transitions. It also checks the position and jump comparisons
at 32 times in each run. The crossing replay checks both completed
releases, all six final histories and the original stop. It recomputes
the joint entropy comparisons and all 1,708 pressure responses.
With `--material-paths` it reconstructs the loads and work over
2,034 intervals through the first two releases and 1,708 in the
final group, including the incomplete history.
The relaxed solver replay checks 960 intervals, including repeated
prefixes. It compares all 940 shared steps with the original solver
and remeasures the entropy intervals on both sides. The same option
reconstructs all four relaxed histories from their native records.
For the refined grid the default recomputes 376 fixed-interval
measurements, including both sides. With NumPy and one BLAS thread,
`--material-paths` additionally reconstructs both quadrature rules
over the 3,096 refined intervals, including repeated prefixes.
The default replay checks all six entropy calibrations and the
pressure, work and layer exchanges over 187 matched intervals on
each side of three expanding sheets.
The same replay reconstructs the exact K source on all 1,536
drifts and checks the four combinations of space and time sampling
against the archived fixed-interval screens.
The volume replay checks eight histories, the gas work account,
five frozen samples and the five independent transverse probes. The site replay
checks all 14 histories, 112 kicks and both sampling policies.
The expanding magnetic replay checks all 12 histories, including
both source records per interval and all four restart comparisons.
The default checks the recorded PM reductions. With NumPy, SciPy and h5py installed,
add `--volume-fft` to recompute the gas assignment, deformation
work and the [120 site force comparisons](../cosmology/volume-expansion/sites/SPLIT.md).
The same option refits the four time-mean gas profiles and remaps
the two [matched blast seeds and six 8³ and 16³ endpoints](../m2/c03/live-blast/RESULTS.md).
It also compares the [five matched CT tables](../m2/c03/live-blast/clocks/RESULTS.md)
at two linear reconstruction timesteps and with an 8³ donor-cell control.
The [three 512-step histories](../m2/c03/live-blast/clocks/RESULTS.md#halving-the-openmhd-rs-step)
passed the same restart and boost checks. Motion reduced the vector
distance to both 16³ references by about 3.74% while increasing the
raw limited-face RMS divergence by 8.16%.
It also recomputes the [late clock decisions](../cosmology/nonlinear-clock/softening/histories/SHORT.md)
from their signed shell statistics and verifies the eight launch records. The
standard-library replay checks the dust crossings independently and
compares six matched sampling windows. It checks the short softening
report against its endpoint records. Recomputing its Fourier modes
and group memberships requires the [native packets](../cosmology/nonlinear-clock/softening/trajectories/PROTOCOL.md#replay-from-the-native-files).
The replay requires the recorded failures to recur. It returned the
same decisions with CPython 3.9.6 and 3.12.13. Reconstructing the
guide box's final maximum speed differed by one floating-point step
(1.93 × 10⁻³⁴), breaking a tie with the initial sample. Each replay
checks the reported peak against both endpoints before comparing
the error magnitudes. The compact clock replay reads the coarse, local,
fine and mesh ledgers and verifies their four receipts separately from the manifest inventory.
Full native gravity
packets need a separate [particle replay](../cosmology/nonlinear-clock/ADAPTIVE.md).
The compact check also binds the [three-history particle differences](../cosmology/nonlinear-clock/particle-clocks/RESULTS.md)
to the hashes of all nine output catalogues and verifies the 16
opening commands. Recomputing the percentiles requires native files.
The static cloud's difference between two quadrature estimates
changed by up to 4.45 × 10⁻¹⁶ between Python versions. The archive
comparison allows two floating-point steps at unity for this
subtraction. Each reader independently applies the original 10⁻⁹
quadrature bound before comparison. Eight differences of gas or
particle growth amplitude ratios in the moving magnetic cases
changed by 2.22 × 10⁻¹⁶ across the same two Python versions.
These subtractions use the same two-step comparison allowance
as the earlier growth differences. No decision limit changed.

A byte match reproduces an archived observation. Physical verdicts
come from the corresponding readers. For example, from
[the sheet directory](../discs/sheet-balance/), `python3 -B failure.py`
must confirm the old rejected interval. The commands
`python3 -B stages.py stages` and `python3 -B grid.py grid` return
status 1 for the recorded cross-build checkpoint mismatches and two
failed stress windows. The [paired contact reader](../discs/sheet-balance/contact.py)
keeps the failed default window and separately reports the alternative.
Run `python3 -B duration.py ladder --through 20` in the same directory
to replay all three subsequent pairs. The [tube replay](../m2/inclined-tube/RESULTS.md#one-full-crossing)
reads all 51 saved frames from the three full crossings and the
independently generated seed.

The workspace passed `cargo fmt --all -- --check` and strict Clippy
with all targets and features. A locked offline
`cargo test --workspace --no-run` compiled 96 test executables. This
was a build check. Individual new tests and evolutions ran on REANA
under the [owner execution policy](../../docs/REANA.md). The separate
MPI examples passed the locked Linux compilation check on revision
`3b0b4da755` with Open MPI 4.1.1 and again at `1c5c028799`
and `3a8edee14d`.
The macOS linker warned that the library test harness
exceeded the compact unwind table size. No new MPI speed measurement
is implied.

The archive contains reduced evidence. Original C03 states, the
full cosmological force catalogues, native histories and large
per-face ledgers may require the separately retained inputs described
in each protocol. Solver source revisions identify builds. Input
hashes in the individual receipts identify the readers staged with
them, which sometimes changed independently. No receipt proves
all earlier binaries can be rebuilt bit for bit from a shallow clone.
