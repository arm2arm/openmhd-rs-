# C03 recovery experiments, 12 December 2026 UTC

These runs test new methods against the [registered physical limits](freeze_v1.json).
Keep the original [failed verdicts](RESULTS.md). No change to benchmark initial
conditions, cap, target, ladder, boost, units or equation of state is permitted.

[Final Drift matrix and limits](#drift-28-case-review)

## Short controls

Use the [verified full HLLD executable](HLLD_CONTROL.md) from 90a45ad6 with
the fixed and rigid-rest vortex and blast. Run the full 8³ cases and first
four steps of each 64³ case on REANA. Record all predictor and corrector
minima, projection and geometry residuals, conservation and wall time.
These are independent cost and stability diagnostics. A stopped prefix
cannot pass the endpoint criteria. Each case has a separate workflow.

## Cartesian adaptive HLLD candidate

Use `--projected-initial-v1 --cartesian-adaptive-hlld-v1` with
`--features moving-mesh/large-geometry-budget`. The two-step controls missed
late failures. The full 8³ blast in each frame and the rigid-rest 8³ vortex
lost pressure under full HLLD. The 64³ prefixes hit a build capacity limit.
Keep both failures as evidence. First preflight this replacement and repeat
the small stability controls. Test both 8³, 16³ and 32³ advection ladders and
the two boosts of each fixed 16³ case. Check 16³ and 32³ blast and vortex
staging in both frames before escalating to 64³.

At each oriented face, integrate the degree-eight polynomial that matches
nine consecutive cell averages along the normal. Its value at the face is
the transverse average. Use the reflected stencil for the opposite state.
Reconstruct all eight conserved and magnetic channels. Weight this trace
by the smallest smoothness weight across all nine adjacent pairs of the
ten-cell union. The sensor is the maximum of the relative density and
pressure jumps, the component velocity jump divided by sqrt(min P/min rho)
and the component field jump divided by sqrt(min P). Clip 2 minus 32 times
this sensor to [0,1]. Use the compact trace for the remaining weight.

Let r be the smallest pressure ratio across faces incident on either owner.
Clip 4r−1 and 8r−1 to [0,1] to obtain the high-order primitive trace fraction
and HLLD flux fraction respectively. Complement with limited linear traces
and HLL. If either conserved trace is inadmissible use both limited traces.
The thresholds are experimental method parameters. They apply to every
fixture and frame. No pressure floor, entropy injection, or oracle field is
used. GCL, curl, gauge, projection and timestep are unchanged. Compute one
oriented Riemann flux per face. The new reconstruction is restricted to
regular cubes. It makes no claim about general moving Voronoi stencils.

## Mass-frame control

The first adaptive profile retained 92.3% of the magnetic energy after
one fixed 16³ sphere crossing but increased the normalized L1 error to
0.1894, compared with 0.1049 in the old run. The two resolutions available
at design time (8³ and 16³) do not decide the three-level gate. Preserve
the full first series including the original REANA midpoint tables.

Test `--projected-initial-v1 --cartesian-mass-frame-v1` with the same
adaptive face reconstruction. Use the existing model's constant induction
reference velocity U equal to the initial integrated momentum divided by
the total mass in the evolved chart. This is the box flow plus the chart
shift for both transported fields and just the chart shift for the two
zero-momentum shock problems. Require the initial gas integrals to recover
these values in the four charts. The face target is now
`area * (flux.induction + B_n U)`. Changing U shifts the discrete target
rate by a constant vector times the negative discrete divergence of the
Riemann normal field. It removes that source for uniform advection in the
continuum bulk frame. Both incidences still use one flux, the gas equations
are unchanged, and the guide-field term uses the same reference. This is
an engineering control. It does not impose a translated terminal solution.

Use the original Newton target files after verifying them against each
archived case digest. The freshly generated REANA sphere targets differ
from those midpoints by up to 1.04e−17 in code units. The tube files are
byte-identical. Use independent F02 enclosures in both series. Repeat the
two complete ladders and their boosts. Verify that the two shock methods
have identical scientific output under both frame options at short times.
Retain the original staging, pressure, conservation, divergence, spectral,
common-grid, clock, and boost requirements for any full qualification.

## Reproducing the reference arithmetic

[REANA control review](../../../tests/reference/m2_c03_recovery/bfb699b518/prerequisites.json)
for Rust source `bfb699b518` records 8/8 exact C02 wave outputs and 16/16
exact C03 initial and frozen-profile controls. For each fixture and chart
at 8³ the mass-frame driver also reproduced the four steps as 1+3 including
a change of thread count, with an identical checkpoint. Switching profiles
at the join was rejected. Across 128 predictor or corrector records the
minimum pressure was 0.132574, the maximum gas budget error was 2.89e−15,
and the smallest CFL to timestep ratio was 1.3839. These are short controls.

The initial REANA build using glibc 2.35 missed all eight C02 native hashes.
The same initial exports matched in the 16 short C03 cases but all 16
baseline traces differed. A loader-only substitution failed at startup.
Use Rust 1.85.1, the committed lock file and the x86-64 glibc 2.34 math
library from the archived environment. Its SHA-256 is in the control
review. Put `libm.so.6` and a `libm.so` symlink in a job-private directory.
Set `RUSTFLAGS=-Lnative=<directory>` for the release build of both examples
with `moving-mesh/large-geometry-budget`, and `LD_LIBRARY_PATH=<directory>`
for the driver processes. Confirm the path with `ldd` and the older
`hypot` symbol with `objdump -T`. No system library is installed or replaced.
The library itself is excluded from the repository.

Each [work item](recovery/run_case.py) uses one Rayon worker per requested
core with OMP, MKL and OpenBLAS limited to one. The [control verifier](recovery/prerequisites.py)
and [physical reducer](recovery/reduce.py) consume the per-workflow staging
directories, REANA input and terminal receipts, and downloaded artifacts.
Use the following commands at the repository root for read-only reductions
of completed results. The CT directory has one subdirectory per fixture
with the three registered compressed tables. Partial sets list the missing
rows and cannot pass. A four-step 64³ cost probe has a separate name and
can never stand in for the endpoint.

```sh
export PYTHONPATH=benchmarks/m2/c03:benchmarks/m2/c03/athena:benchmarks/m2/alfven:benchmarks/m2/advection:scripts:reana
python3 -B benchmarks/m2/c03/recovery/prerequisites.py "$CAMPAIGN"
python3 -B benchmarks/m2/c03/recovery/reduce.py "$CAMPAIGN" --ct-root "$CT_ROOT"
python3 -B benchmarks/m2/c03/recovery/compare_staging.py "$CAMPAIGN" "$CT_ROOT"
```

## Low thermal energy experiment

The [32³ adaptive diagnostic](../../../tests/reference/m2_c03_recovery/7feecce51d/diagnostic-blast.json)
uses the first REANA arithmetic environment and the same conservative remap
as C03. At fixed 32³ the pressure and magnetic-vector differences to CT128
are 0.17037 and 0.04268. The respective correlations with CT128 minus CT64
are 0.934 and 0.931, compared with 0.927 and 0.917 in the rigid-rest run.
This supports testing a more dissipative reconstruction in magnetically
dominated shocks. These 32³ measurements have no accuracy verdict.

Test a separate opt-in control. Weight the first-order HLL contribution
using the smaller cell thermal-to-magnetic energy ratio on a face and the
same pressure sensor as the adaptive method. The cold limit is the existing
0.1 thermal fraction, using magnetic energy alone to preserve invariance
under uniform boosts. Reduce reconstruction towards the cell value and
HLLD towards HLL with the same bounded weight. Keep the conserved energy,
magnetic target, stage clocks and other method choices. Compare against
the original adaptive profile on the shock problems and check that
weak-field transport is unchanged. Record the results before considering
a full campaign.

For `--cartesian-cold-hlld-v1`, set the cell weight to zero if magnetic
energy density M vanishes. Otherwise use max(0, 1 − P/((γ−1) 0.1 M)).
Take the maximum of the two cell weights and multiply by min(1, 8(1−r)).
Use this fraction of the piecewise-constant cell primitive in each trace.
Multiply the adaptive HLLD weight by the complementary fraction and use the
same single Riemann problem for the shared gas and magnetic flux. The
switch reads no bulk velocity. It is unrelated to the entropy update.

## Tube regression and distinct periodic stencils

[The mass-frame tube run](../../../tests/reference/m2_c03_recovery/bfb699b518/tube-stop.json)
failed the 8³ to 16³ decrease in both frames. In units of the field scale,
the fixed errors were 0.06672 and 0.06859 and the rigid errors were 0.06478
and 0.06691. All four remaining tube workflows stopped and their partial
outputs are retained. The 64³ accuracy phase is blocked for this method.
The independent fixed 16³ sphere measurement was 0.05753. The cold switch
does not act on these fields, so no additional full tube ladder is needed
for the cold-only control.

Test `--cartesian-resolved-hlld-v1` with the mass-frame and cold treatment.
Instead of reusing an owner in a wrapped line, choose the largest available
union of 4, 8, 10 or 16 distinct cells on that axis. Use the compact trace if
there are fewer than four. For width W, each side reconstructs from W−1
means through polynomial degree W−2. Reversing the orientation exchanges
the two stencils. The coefficients differentiate the polynomial interpolating
the cumulative cell integrals at their edges. The pressure and smoothness
sensors, geometric assumptions, clocks, targets and criteria stay fixed.
Check for distinct cells and polynomial exactness, repeat both coarse
tube pairs and the sphere controls, and keep each method's evidence separate.

## Resource checks and segmented evolution

The [eight-cell-per-axis restart controls](../../../tests/reference/m2_c03_recovery/bfb699b518/restarts.json)
compare the entire uninterrupted native output with two successive two-step
segments on both shock problems in each chart. All four traces and final
checkpoint hashes match. The [four-step 64³ probes](../../../tests/reference/m2_c03_recovery/bfb699b518/probes.json)
include initialization and checkpoint I/O. Wall times ranged from 34.7 to
168.4 seconds under changing load. Peak driver RSS was below 10 GiB. They
are insufficient to claim an end-to-end time or the 64³ pressure result.

For long runs set `segment_steps` in the input case. The [segment runner](recovery/segments.py)
writes a checkpoint per block in the same REANA workflow. It compares
the binary checkpoint digest to the solver receipt and checks the parent,
clock, accepted step and predictor/corrector budgets before continuing.
It joins native streams without inserting or deleting rows. The offline
review repeats the clock and budget checks over the joined output, checks
each block's byte count and hash, then passes the snapshot to the original
accuracy and divergence readers. Cost probes and short chains are reviewed
separately with `recovery/probes.py` and `recovery/restart_review.py`.

## Comparison of two shock controls at 32³

[Full 11-case diagnostic reduction](../../../tests/reference/m2_c03_recovery/d05a3c2540/diagnostics.json.gz)
and [32³ common-grid comparison](../../../tests/reference/m2_c03_recovery/d05a3c2540/diagnostic-blast.json)
for `d05a3c2540`. The initial batch of cold restart metadata reused the
previous source label. The verifier rejected it before any dependent
simulation. Preserve those workflows separately. The [replacement set](../../../tests/reference/m2_c03_recovery/d05a3c2540/prerequisites.json)
uses the correct immutable revision. All 11 diagnostic trajectories reached
their endpoints with positive pressure and the two blast boost errors
were below 1.38e−12. No comparison at 32³ can award the 64³ accuracy gate.

| 32³ blast | Minimum pressure | Minimum CFL / dt | Density L1 to CT128 | Pressure L1 | Magnetic vector L1 | Total energy L1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Adaptive, fixed | 0.68451 | 1.7176 | 0.00814 | 0.17037 | 0.04268 | 0.45163 |
| Cold, fixed | 0.77514 | 1.7174 | 0.00626 | 0.16635 | 0.03834 | 0.37470 |
| Adaptive, rigid rest | 0.67128 | 1.7164 | 0.00652 | 0.15634 | 0.03667 | 0.39919 |
| Cold, rigid rest | 0.76797 | 1.7162 | 0.00569 | 0.15671 | 0.03744 | 0.37159 |

The change reduces the fixed blast errors above. The rigid magnetic and
pressure errors rise slightly. The first series used the unpinned REANA
math library. Both sets are exploratory.

## Replaying a case

[The input preparer](recovery/prepare_cases.py) verifies the matching wave
and restart controls, writes the job files and emits one resource manifest
per independent REANA workflow. Point it at a downloaded build and control
directory. Provide the original midpoint files as `sphere-N.txt` and
`tube_z-N.txt`. A separate output directory is required per invocation.

```sh
python3 -B benchmarks/m2/c03/recovery/prepare_cases.py "$CAMPAIGN" staging "$STAGE" --targets "$TARGETS"
python3 -B benchmarks/m2/c03/recovery/prepare_cases.py "$CAMPAIGN" probes "$PROBES"
python3 -B benchmarks/m2/c03/recovery/prepare_cases.py "$CAMPAIGN" timing "$TIMING"
python3 -B benchmarks/m2/c03/recovery/probes.py "$CAMPAIGN" --steps 32
python3 -B benchmarks/m2/c03/recovery/prepare_cases.py "$CAMPAIGN" accuracy "$ACCURACY"
```

Preparation does not submit jobs. The accuracy preparation first rechecks
all 24 staging rows, four ladders, eight boosts and both CFL margins. Use a
separate REANA workflow for each case and preserve the declared CPU and
memory. The command for segmented runs includes the packaged native readers.

## Solver selected for the accuracy comparison

[The selection record](recovery/selection.json) was made during staging and
before any 64³ accuracy trajectory. It binds the existing limits and
reviewers to the release at `ae975aa17c`. Keep the exploratory results,
including the tube regression, separate from this series. The command
prefix is `--projected-initial-v1 --cartesian-resolved-hlld-v1`. Every
case uses total energy and the same face policy. All tests are in the
original nondimensional box with the registered ideal gas, γ = 5/3 and
binary64 states. No retrospective change to the original C03 decision
is implied.

The [release build and workspace](../../../tests/reference/m2_c03_recovery/ae975aa17c/builds.json)
passed formatting, strict Clippy and 819 workspace tests on REANA. The test
profile used optimization level 1 with overflow checks and debug assertions
enabled. The [ten release mesh tests and debug restart](../../../tests/reference/m2_c03_recovery/ae975aa17c/mesh-tests.json)
passed separately. The [24 prerequisites](../../../tests/reference/m2_c03_recovery/ae975aa17c/prerequisites.json)
and [four additional restart pairs](../../../tests/reference/m2_c03_recovery/ae975aa17c/restarts.json)
passed. The [timing probes](../../../tests/reference/m2_c03_recovery/ae975aa17c/probes.json)
include four steps each. No probe counts toward the four accuracy cases.

## Selected staging results

The [independent reduction of 24 REANA workflows](../../../tests/reference/m2_c03_recovery/ae975aa17c/diagnostics.json.gz)
includes UUIDs, artifact hashes and full error enclosures. The table shows
rounded upper bounds on the **unscaled** cell-average magnetic L1 error.
Order is reported as the lower end of the fitted interval. Both sphere
orders exceed 1.8. Both tube ladders meet their strict decrease requirement.

| Fixture and motion | 8³ | 16³ | 32³ | Order |
| --- | ---: | ---: | ---: | ---: |
| Sphere, fixed | 1.48859e−4 | 3.65150e−5 | 2.76257e−6 | 2.87590 |
| Sphere, rigid rest | 1.62605e−4 | 3.59780e−5 | 2.74883e−6 | 2.94321 |
| Tube, fixed | 9.33978e−5 | 4.78418e−5 | 3.10874e−5 | 0.79351 |
| Tube, rigid rest | 8.38210e−5 | 4.68532e−5 | 3.11874e−5 | 0.71315 |

All eight 16³ boost pairs passed. The largest normalized discrepancy was
2.014e−12. Over 54,798 stage records the minimum density was 0.03199 and
minimum pressure 0.005325. Maxima were 6.262e−14 for the gas budgets,
1.869e−14 for the mean field, 2.762e−13 for the GCL residual and 1.000e−11
for projection. The 32³ minimum CFL to step ratios were 1.7174 for the
blast and 1.6026 for the vortex, both above 1.25. This meets the staging
requirements for the four separate 64³ comparisons.

## Cost estimate and accuracy run inventory

After the 24 staging rows passed, four independent [32-step probes](../../../tests/reference/m2_c03_recovery/ae975aa17c/timing.json)
reproduced the four-step prefixes byte for byte. Estimates below multiply
the elapsed seconds (including initialization and one checkpoint) by the
ratio of nominal to sampled steps. Queue time, node placement and changes in
solver cost remain sources of uncertainty. Each accuracy row uses a new
REANA workflow with 8 CPU cores, 32 GiB and an 85,800 s time limit. No
probe state is used to initialize the physical comparison.

| Case | Sample seconds | Estimated hours | Full REANA workflow |
| --- | ---: | ---: | --- |
| blast-n64-fixed | 204.45 | 1.82 | `e7d14de4-b525-4b66-8138-a4b43339a1e0` |
| blast-n64-rigid | 81.27 | 0.72 | `6bd89f9a-0345-47db-bad3-7c52024e124b` |
| vortex-n64-fixed | 199.85 | 10.66 | `f3f12550-ea64-4942-848a-9c99e786ab5e` |
| vortex-n64-rigid | 72.55 | 3.87 | `950a1c7c-2d63-42a0-85eb-402b5f6384f3` |

## Why the first two options were rejected

| Experiment | Fixed sphere order lower bound | Rigid sphere order lower bound | Tube | Decision |
| --- | ---: | ---: | --- | --- |
| [Adaptive](../../../tests/reference/m2_c03_recovery/7feecce51d/diagnostics.json.gz) | 1.55157 | 1.57562 | Both ladders decreased | Failed both sphere orders and the wave identity prerequisite |
| [Mass frame](../../../tests/reference/m2_c03_recovery/bfb699b518/diagnostics.json.gz) | 2.53051 | 2.63160 | Both coarse pairs increased | Failed tube transport |

These reductions include the case UUIDs, commands, native hashes, stage
budgets, enclosed transport errors, independently measured divergence and
available boost pairs. In the first experiment, the slower vortex B1
diagnostic could no longer finish within its time budget and was stopped
after both sphere failures and the successful B1 run on the pinned build.
Four tube workflows were stopped in the mass-frame series. The incomplete
sets do not confer C03 acceptance.

### Independent divergence check

For compact field transport the native limited-face divergence is reported
alongside the cell least-squares and face-mean estimates. Use the same
volume-weighted RMS of `r div B / (|B| + 1e-12 B_scale)` as the original
stage reader, with `r=(3V/(4π))^(1/3)`. The additional diagnostic splits
integrals between cells intersecting the translated analytic support and
those wholly outside it. Use the nearest periodic displacement from the
field centre to the closed cell box, ignoring the axial direction for a
tube. Keep all cells in the reported RMS. This calculation changes no gate.

On the selected 32³ rigid sphere the limited-face RMS is 0.4954. The
exterior accounts for 95.51% of the volume, 95.25% of the squared normalized
integral, 0.77% of the unnormalized squared divergence integral and 0.00474%
of the magnetic energy. Even cells intersecting the analytic support have
normalized RMS 0.5092. Accurate transport alone does not establish a small
independent divergence. The 0.1 threshold applies only to the 64³ blast
and vortex endpoints.

## Rigid blast result and guide field experiment

The [rigid 64³ blast](../../../tests/reference/m2_c03_recovery/ae975aa17c/blast-n64-rigid.json.gz)
completed 1,025 steps on the resolved profile. The minimum pressure was
0.72221 and maximum normalized gas budget error 5.091e−14. The limited-face
divergence RMS was 0.000292. Inversion and the magnetic spectrum passed
(0.02067 versus 0.02469). Five fields failed. Errors relative to the limit
were 1.114 for density, 1.080 and 1.076 for x and z momentum, 1.383 for
pressure and 1.439 for gas energy. This rules out the resolved profile
for adoption. Keep the independent fixed and vortex measurements.

The [fixed blast](../../../tests/reference/m2_c03_recovery/ae975aa17c/blast-n64-fixed.json.gz)
also took 1,025 steps. Minimum pressure was 0.72457 and maximum budget
error 8.085e−14. Inversion, the spectrum (0.02240) and the limited-face
divergence RMS (0.000296) passed. The same five fields failed. Both rows
used the complete restart chain and reproduced the 32-step prefixes.

| Failed comparison | Registered limit | Fixed error | Rigid-rest error |
| --- | ---: | ---: | ---: |
| Density | 0.006151 | 0.007350 | 0.006854 |
| Momentum x | 0.024415 | 0.028124 | 0.026366 |
| Momentum z | 0.024415 | 0.028124 | 0.026262 |
| Pressure | 0.149288 | 0.212274 | 0.206394 |
| Gas energy | 0.235860 | 0.350807 | 0.339425 |

The CT128 hot cavity accounts for 68.5% of the pressure difference and
76.5% of the density difference. Pressure residuals correlate at 0.839
with the last CT refinement increment and project onto it with coefficient
1.411. Pressure and density in this region respond weakly to the previous
cold treatment. Its weight is zero when thermal energy exceeds one tenth
of magnetic energy.

Test a separate `--cartesian-guide-hlld-v1` profile. The hypothesis is
that a coherent magnetic field needs a dissipative contribution across
strong pressure gradients including the hot side. At each canonical face
let G be the squared periodic mean field, P the lower of the two pressures,
r the existing minimum incident pressure ratio and c the old cold fraction.
The added donor fraction is

    w = 0.5 (1 − c) G / (G + γ P) clip(8 (1 − r), 0, 1).

The magnetic factor compares the squared guide Alfvén speed with its sum
with the squared sound speed at the same density. It is an engineering
choice. The one-half cap and cold complement limit additional dissipation.
Use a convex combination of the resolved flux and the piecewise-constant
HLL flux, with weight w on HLL. Combine the gas flux, induction flux,
face magnetic field and electromotive term with that same weight. Use
the larger speed bound. Evaluate both Riemann problems on the same
moving face only when w is positive, then scatter a single signed flux.
This adds no source of heat or magnetic field. The correction vanishes
for a uniform pressure or zero mean field. Require exact agreement on
the zero-mean controls and a distinct restart format. Keep the same
staging, comparison, and independent divergence rules.

### Guide field preflight

[Second selection](recovery/selection-guide.json) fixes the executable,
tools and original physical rules before the first staging row for
`f9395b2ddf`. The [build and workspace](../../../tests/reference/m2_c03_recovery/f9395b2ddf/builds.json)
passed formatting, strict Clippy, seven focused release tests and 820
workspace tests on REANA. All [ten ignored cases and the debug restart](../../../tests/reference/m2_c03_recovery/f9395b2ddf/mesh-tests.json)
passed separately. The [compatibility controls](../../../tests/reference/m2_c03_recovery/f9395b2ddf/prerequisites.json)
reproduced the eight archived waves on the companion wave executable
and all sixteen original short C03 controls on the new binary. The four
blast traces changed under the new option. The twelve zero-mean traces
matched the resolved profile exactly after stripping the schema name.
All [two-block restart checks](../../../tests/reference/m2_c03_recovery/f9395b2ddf/restarts.json)
and [four-step prefixes](../../../tests/reference/m2_c03_recovery/f9395b2ddf/probes.json)
completed. Use a fresh 24-row staging series on this release.

### Guide field staging

The [new reduction](../../../tests/reference/m2_c03_recovery/f9395b2ddf/diagnostics.json.gz)
passed all 24 rows, eight boost pairs and four ladders. The 54,798 stage
records had positive density and pressure. The maximum gas budget error
was 6.262e−14. At 32³ the minimum CFL to step ratios were 1.7249 for the
blast and 1.6026 for the vortex. Both blast boost comparisons stayed
below 5.45e−13. [Comparing all 24 native streams](../../../tests/reference/m2_c03_recovery/f9395b2ddf/compare-staging.json)
after the first ASCII space confirmed byte equality for all 20 zero-mean
runs, including the two sphere orders. All four blast runs changed.

The fixed 32³ blast on the 16³ comparison grid shows a tradeoff. This
diagnostic does not apply the 64³ limits. Numbers are L1 differences
against the pinned CT128 tables.

| Profile | Density | Pressure | x momentum | Magnetic vector | Magnetic energy | Total energy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Resolved](../../../tests/reference/m2_c03_recovery/ae975aa17c/staging-blast.json) | 0.00627 | 0.16636 | 0.02484 | 0.03834 | 0.30177 | 0.37472 |
| [Guide](../../../tests/reference/m2_c03_recovery/f9395b2ddf/staging-blast.json) | 0.00609 | 0.10559 | 0.02528 | 0.04163 | 0.32952 | 0.37248 |

The [32-step probes](../../../tests/reference/m2_c03_recovery/f9395b2ddf/timing.json)
again reproduced the earlier four-step prefixes. Each full case starts
from its own initial data, with the same 512-step block size, eight CPU
cores, 32 GiB and 85,800 s time limit as the first selection.

| Case | Estimated hours | Full REANA workflow |
| --- | ---: | --- |
| blast-n64-fixed | 1.34 | `88fc19aa-e087-4442-b5ba-415dd01e8b45` |
| blast-n64-rigid | 1.94 | `f52b0097-9666-44f8-9534-2d6e420fa88f` |
| vortex-n64-fixed | 11.18 | `06ebad0f-f698-49f5-8a7b-fab847d7419b` |
| vortex-n64-rigid | 3.76 | `a2d36bdc-c0af-4823-91e1-4d7fbd30e729` |

### Guide field blast endpoints

Both [fixed](../../../tests/reference/m2_c03_recovery/f9395b2ddf/blast-n64-fixed.json.gz)
and [rigid-rest](../../../tests/reference/m2_c03_recovery/f9395b2ddf/blast-n64-rigid.json.gz)
64³ cases passed. The table shows rounded L1 errors on the registered
16³ comparison grid relative to CT128. The spectral row is the L1
difference of the magnetic energy in resolved shells. Decisions use the
full precision values.

| Quantity | Fixed | Rigid rest | Limit |
| --- | ---: | ---: | ---: |
| Density | 0.001346 | 0.001192 | 0.006151 |
| Momentum x | 0.006747 | 0.006417 | 0.024415 |
| Momentum y | 0.006003 | 0.005434 | 0.022741 |
| Momentum z | 0.006747 | 0.006403 | 0.024415 |
| Total energy | 0.097571 | 0.094270 | 0.349573 |
| Gas pressure | 0.069669 | 0.067079 | 0.149288 |
| B x | 0.006781 | 0.006286 | 0.023907 |
| B y | 0.003721 | 0.003440 | 0.012106 |
| B z | 0.006781 | 0.006299 | 0.023907 |
| Magnetic energy | 0.083777 | 0.076988 | 0.319314 |
| Gas energy | 0.108885 | 0.104646 | 0.235860 |
| Magnetic vector | 0.011677 | 0.010837 | 0.039715 |
| Spectrum | 0.008671 | 0.007405 | 0.024694 |

| Stage or endpoint diagnostic | Fixed | Rigid rest |
| --- | ---: | ---: |
| Predictor and corrector records | 2050 | 2050 |
| Minimum density | 0.247512 | 0.243931 |
| Minimum pressure | 0.757884 | 0.751987 |
| Minimum CFL / dt | 1.72235 | 1.72179 |
| Maximum gas budget error | 1.10086e-13 | 4.4631e-14 |
| Maximum mean field error | 6.00846e-14 | 3.78345e-14 |
| Maximum GCL residual | 0 | 0 |
| Maximum projection residual | 4.30932e-13 | 4.24812e-13 |
| Cell least-squares divergence RMS | 3.70826e-05 | 3.71459e-05 |
| Face mean divergence RMS | 3.70826e-05 | 3.71459e-05 |
| Limited face divergence RMS | 3.9025e-05 | 3.83907e-05 |

All inversion checks passed. The largest inversion residual divided by
its limit was 6.65e−12 on the fixed grid and 0.0526 in the rigid-rest
frame. Pressure was closest to its limit in both frames at 46.7% and
44.9%. This is agreement with the frozen finite-resolution donor-cell
CT reference. It does not measure error against a continuum solution.

### Rigid vortex residual

The [resolved rigid vortex](../../../tests/reference/m2_c03_recovery/ae975aa17c/vortex-n64-rigid.json.gz)
reached the endpoint after 6,145 steps, including the final clock remainder.
At step 1,092 the predictor and corrector minima were 0.021807. Over the
whole run the minimum pressure was 0.004467 and the maximum budget error
6.351e−14. The limited-face divergence RMS was 0.022647. Positivity recovered
but the full accuracy criterion failed.

| Missed check | Error | Frozen limit |
| --- | ---: | ---: |
| x momentum | 0.016081 | 0.014969 |
| Total energy | 0.018306 | 0.018041 |
| B x | 0.032798 | 0.032285 |
| Magnetic spectrum | 0.003434 | 0.003334 |

The [guide fixed vortex](../../../tests/reference/m2_c03_recovery/f9395b2ddf/vortex-n64-fixed.json.gz)
passed the twelve fields and the spectrum (0.001423), with minimum pressure
0.004477 and limited-face divergence RMS 0.025684. The guide term vanishes
for this zero-mean fixture. Keep each release and motion separate until
the corresponding complete outputs have been checked.

### Newton execution check

After the owner added the two Newton nodes on 12 December, Slurm jobs
1664 and 1665 ran [these two layouts](recovery/slurm/prefix.sbatch) with the
unmodified REANA guide executable. Each job used 32 GiB with BLAS and
OpenMP limited to one thread. Use the driver, `reference.json` (the
REANA timing run's `run.json`), its trace as `reference.gz` and both
scripts in a case directory with an input SHA-256 manifest. The
[worker](recovery/slurm/prefix.py) checks driver and math-library identity and
compares against the original 8-thread 32-step vortex prefix. Only the
thread count in the native header can differ. The solver receipt,
checkpoint digest and all 64 stage lines must be byte-identical.

All [four comparisons](../../../tests/reference/m2_c03_recovery/f9395b2ddf/newton.json)
passed. Fixed took 111.24 and 113.89 s at 32 and 48 threads. Rigid rest
took 115.65 and 113.50 s. Use 32 threads for additional independent
Newton diagnostics. Keep the 8-thread registered cases on REANA.
This placement check does not establish a general scaling result.

### Bulk transport across the mesh

On the 16³ common grid the resolved rigid vortex has 0.042564 resolved
magnetic energy compared with CT128's 0.043530 and CT64's 0.041158.
Its second shell carries 0.01317 compared with CT128's 0.01445. Test
whether improving advection across the mesh reduces smoothing of the
field and momentum without compromising the accepted stage budgets.

Use `--cartesian-slip-hlld-v1` with the same guide-field and shock
treatments. Define the relative speed as the absolute difference between
the normal component of the initial mass-frame velocity and the shared
normal mesh speed. Divide by the larger of the two cell bounds
`sqrt((γ P + |B|²)/ρ)`. For the compact part of a trace, mix in the
fifth-order finite-volume trace with weight bounded by twice that ratio
and by `clip(2 − 4 J, 0, 1)` for every scaled jump J on the six-cell
line. Use it only with six distinct owners. The one-sided coefficients
are (2, −13, 47, 27, −3) / 60 with the opposite side reflected.
Use identical blending on all conserved and field components. The
original wider smooth trace takes priority. The change vanishes with
the relative speed or at an unresolved jump. It uses no fixture,
laboratory boost or target data. Its higher-order contribution concerns
the face averages only. Time integration and the independent divergence
review remain unchanged. Preserve both older releases as controls.

[The third selection](recovery/selection-slip.json) binds the release at
`fbe4515eb7` before the first staging or accuracy run. Its [REANA
builds](../../../tests/reference/m2_c03_recovery/fbe4515eb7/builds.json)
passed formatting, strict Clippy, eight focused release tests and 821
workspace tests. The [ten release-only motion cases and debug restart](../../../tests/reference/m2_c03_recovery/fbe4515eb7/mesh-tests.json),
[24 compatibility checks](../../../tests/reference/m2_c03_recovery/fbe4515eb7/prerequisites.json),
[four restart chains](../../../tests/reference/m2_c03_recovery/fbe4515eb7/restarts.json)
and [four timing probes](../../../tests/reference/m2_c03_recovery/fbe4515eb7/probes.json)
completed. Only the two rigid-rest shock cases changed on the 8³ short
comparisons with the guide profile. Run the entire staging matrix.
Use a [separate 32³ rigid-rest vortex](recovery/slurm/rigid.sbatch)
on each Newton node to measure the change in the CT128 differences.
The [reader](recovery/slurm/review_rigid.py) checks the authenticated
data, the native stage budgets and the conservative comparison grid.
These additional trajectories have no accuracy gate.

### Newton comparison at 32³

[Job 1666, guide](../../../tests/reference/m2_c03_recovery/f9395b2ddf/newton-rigid32.json)
and [job 1667, slip](../../../tests/reference/m2_c03_recovery/fbe4515eb7/newton-rigid32.json)
used 32 threads each on separate nodes. Driver times were 816 and 812
seconds. Both reached time 1 with positive pressure and all native stage
checks passing. On the common grid, x momentum improved by 0.69%, while
the spectrum error grew by 0.71%. There is no 32³ accuracy criterion.

| Profile | x momentum | Total energy | B x | Magnetic spectrum | Limited-face RMS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Guide | 0.030933 | 0.035971 | 0.065884 | 0.010018 | 0.031481 |
| Slip | 0.030721 | 0.035998 | 0.065453 | 0.010089 | 0.031064 |

To reproduce these diagnostics, use the corresponding release's
`driver.gz`, `runtime.gz` and [worker](recovery/run_case.py). Write the
receipt's `case` object to `case.json`, keep its name, full precision
and exact build pins, and include the Slurm script in the input SHA-256
manifest. Set the working directory to that folder. Request one task
with 32 CPUs, 24 GiB and 150 minutes. Pass the absolute directory as
the first script argument and store the allocation ID in `jobid`.
Pass the case directory, pinned CT root and release prerequisites file
to [the diagnostic reader](recovery/slurm/review_rigid.py).

### Controlled reduction of the reconstructed jump

The 32³ slip diagnostic changed x momentum and the magnetic vector by
less than one percent. Test whether the residual difference is sensitive
to the dissipation from the upwind jump. Keep the third selection fixed
for its own campaign. This additional control uses a separate checkpoint
and the opt-in `--cartesian-centered-hlld-v1` profile.

Given the normal speed weight s from the slip experiment and incident
pressure ratio r, use the fraction `f = 0.25 s clip(4 r − 2, 0, 1)`.
For the compact and narrow part of a trace pair L and R, use
`L + f (R − L)` and `R + f (L − R)` on all eight conserved channels.
This preserves the pair mean and retains at least half the jump. The
correction vanishes for equal mesh and bulk normal speed and when an
incident pressure ratio is at most one half. Keep the original wide
smooth trace, admissibility fallback, shared solve and guide treatment.
Measure positivity and all common-grid differences before considering
the large cases. This is a separate engineering hypothesis.

### Separating clock error from face dissipation

The [slip staging series](../../../tests/reference/m2_c03_recovery/fbe4515eb7/diagnostics.json.gz)
passed all 24 rows. Initial outputs and native evolution records after
the schema were identical to the guide selection throughout this
staging set. The only rigid-rest rows in staging are the sphere and
tube ladders. Rigid shock evolution still requires its own test.

[Newton job 1668](../../../tests/reference/m2_c03_recovery/fbe4515eb7/newton-half.json)
repeated job 1667 with cap 1/6144 instead of 1/3072. Use the same
reader with `--half-step`. All 12 L1 errors against CT128 changed by
less than 0.005% relative to the original errors. The spectral error
changed from 0.01008909 to 0.01008924. This single comparison indicates
low sensitivity to the timestep at this resolution.

The [fourth selection](recovery/selection-centered.json) at `cb0f4e90f5`
was recorded before staging. REANA completed the [release checks and
822 workspace tests](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/builds.json),
[ten release cases and debug restart](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/mesh-tests.json),
[24 controls](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/prerequisites.json),
[four restart checks](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/restarts.json)
and [four timing probes](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/probes.json).
A rigid-blast restart creation request timed out. Three queries showed
that no such workflow was present before retrying the original inputs.

[Newton job 1669](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/newton-rigid32.json)
then measured the reduced jump at the same 1/3072 cap. Against CT128
the x momentum, total energy, B x and spectrum errors were 0.029926,
0.035304, 0.064413 and 0.009834 respectively. The limited-face divergence
RMS increased from the guide control's 0.031481 to 0.038524 and the z
momentum error increased 0.10%. The minimum pressure was 0.005208.
Retain all checks for the registered 64³ cases.

### Paired full-resolution Newton readback

The owner approved longer 64³ vortex runs after staging on 12 December
with the same checkpoint and failure stops. The [Slurm job](recovery/slurm/rigid64.sbatch)
is a separate 32-thread diagnostic for each new rigid-rest release.
The registered eight-thread REANA row remains required.

In a fresh `newton-rigid64` directory under the downloaded campaign, use
the files staged for `rec-vortex-n64-rigid`. In `case.json` change only
`threads` to 32 and `name` to `rigid64-slip`, `rigid64-centered` or `rigid64-drift`.
Include `prefix.py`, `rigid64.sbatch` and the matching 32-step REANA
timing workflow's `run.json` and `trace.gz` as `reference.json` and
`reference.gz`. Create `inputs.sha256` for exactly these nine files.
Use one task with 32 cores and 32 GiB on one of the two allocated nodes.
Pass the absolute working directory as the first argument and save the
allocation ID in `jobid`.

A mismatch in the 32-step trace, receipt or restart digest stops the
job before the full run. During evolution, each 512-step segment must
pass the same stage and checkpoint reader as the corresponding REANA
workflow before the next segment begins. Keep all checkpoint files.
After collection, run the [reader](recovery/slurm/review_rigid64.py)
with the campaign directory containing the original timing and build
receipts and all four registered case directories.

```sh
python3 -B benchmarks/m2/c03/recovery/slurm/review_rigid64.py \
    "$CAMPAIGN/newton-rigid64" "$CT_ROOT" "$CAMPAIGN/prerequisites.json"
```

The report separates the native headers from the payload digests so that
the complete trajectory can be compared across thread counts. A passing
prefix alone establishes agreement for the first 32 steps only.

### Combined REANA decisions

Use [the recovery reducer](recovery/reduce.py) first. It reads the
workflow receipts, traces, checkpoint chains and CT tables. The
[outcome reader](recovery/outcome.py) compares that complete reduction
with the separately archived 24-row staging report and four endpoint
reports. All 28 matrix identifiers and all 28 workflow identifiers must
be distinct. Each release has its own six-case summary. A failed
physical comparison is an outcome of the review and is retained.

```sh
python3 -B benchmarks/m2/c03/recovery/reduce.py "$CAMPAIGN" --ct-root "$CT_ROOT" > combined.json
python3 -B benchmarks/m2/c03/recovery/outcome.py combined.json "$RELEASE_ARCHIVE"
```

[Resolved release, ae975aa17c](../../../tests/reference/m2_c03_recovery/ae975aa17c/outcome.json)
recovered both sphere orders and the [fixed vortex](../../../tests/reference/m2_c03_recovery/ae975aa17c/vortex-n64-fixed.json.gz).
Both blasts and the rigid vortex failed accuracy. The four independent
endpoint reports agree with the combined reduction. The complete fixed
vortex trace including all 12,290 stages and the snapshot is identical
to the guide release after removing the first schema token and one
space. SHA-256 of those remaining bytes is
`389924512493d8c4b72cbbf21cebf7a182b0c1689258ccfd08787d3ee0c644b2`.

### Centered staging

All [24 staging rows](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/diagnostics.json.gz),
four refinement comparisons and eight boost pairs passed on `cb0f4e90f5`.
Each initial state and each trace after the first schema token matched
the guide release in these rows. The minimum pressure was 0.00532537,
the minimum CFL to step ratio 1.38387 and the maximum gas budget error
6.262e−14. The maximum mean-field, GCL and projection errors were
2.045e−14, 2.761e−13 and 9.999e−12. The largest normalized boost
difference was 2.014e−12. These staging rows contain no rigid-rest shock
endpoint. [All four 32-step timing checks](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/timing.json)
passed before submission of the four independent 64³ workflows.

The [slip profile's fixed blast](../../../tests/reference/m2_c03_recovery/fbe4515eb7/blast-n64-fixed.json.gz)
also passed the independent full review. Its minimum pressure was 0.75788,
the maximum gas budget residual 1.101e−13 and the limited-face divergence
RMS 3.903e−5. The spectral error was 0.008671 against 0.024694.

### Rigid vortex Fourier diagnostics

[Common-grid comparisons](../../../tests/reference/m2_c03_recovery/vortex-modes-initial.json)
use the archived REANA endpoints and the three Newton diagnostics at 32³.
[The reader](recovery/vortex_modes.py) first reproduces all twelve original
L1 differences against the CT128 reference. It then uses a forward-normalized
FFT of each 16³ comparison field. For each numerical mode u and reference
mode v, the squared difference is the sum of

- the squared negative part of `|u| − |v|` (amplitude deficit),
- the squared positive part (amplitude excess), and
- `2 (|u| |v| − Re(u conj(v)))` (phase).

The terms sum over all modes to the mean squared error in real space.
The table reports their percentages of that error, rounded. This is a
diagnostic decomposition. All registered decisions still use the
original L1 and resolved spectrum tests.

| Resolved 64³ | Amplitude deficit | Amplitude excess | Phase |
| --- | ---: | ---: | ---: |
| Fixed x momentum | 28.64 | 49.74 | 21.62 |
| Rigid x momentum | 26.89 | 49.18 | 23.93 |
| Rigid total energy | 26.58 | 41.23 | 32.19 |
| Rigid B x | 43.15 | 18.42 | 38.42 |

At 32³, reducing the trace jump lowered rigid x momentum mean squared
error from 0.001687 (guide) to 0.001619 (centered). The contribution
from excess amplitudes increased. At 64³, x momentum mean squared error
nearly doubles from fixed to rigid. Its amplitude deficit explains only
about one quarter of the rigid error. Simply removing diffusion in all
channels is therefore poorly motivated. Field errors also involve phase.
These measurements do not identify a unique cause.

### Riemann sampling and relative motion

An independent short control on the slip reconstruction tests the
effect of sampling different parts of a Riemann fan as the bulk
translation changes. The test is an engineering choice on a regular
mesh, with the same ideal-gas total-energy evolution and wave, restart
and physical controls. Use the opt-in `--cartesian-drift-hlld-v1`.

Let n be the shared normal, w the face velocity, and d the normal
component of the initial mass-frame velocity minus w. Bound d in
magnitude by half the lower cell sound speed. Multiply that result by
`(1 − smooth_weight) clip(4 r − 2, 0, 1) (1 − cold)` using the existing
two-cell jump, incident pressure ratio r and cold-gas fraction. Call
the result δ. A common boost leaves this scalar unchanged. The change
vanishes on smooth traces, at strong shocks and in the absence of
relative normal motion.

Evaluate HLLD at w + δ n. Return to the true face by adding δ times
the average of the two reconstructed conserved traces. Use the shared
normal field when computing the two energies. Add δ times the mean
trace field to the induction flux. For the returned completion field
B and mean trace field H, add δ n × (H − B) to the electromotive
term. This preserves the tangential induction relation in the true
face frame. Increase the wave speed bound by |δ|. The guide-field
donor contribution still uses w. Scatter one shared rate with opposite
signs. Compare uniform states, normal reversal, boosts, energy, sign
and CFL before measuring any change on the vortex. No timestep,
mesh velocity, freeze or reference data changes.

### Rigid 32³ screen before promotion

For `c91fe98cb9` REANA completed the [build and 825 workspace tests](../../../tests/reference/m2_c03_recovery/c91fe98cb9/builds.json),
[ten release motion cases and the debug restart](../../../tests/reference/m2_c03_recovery/c91fe98cb9/mesh-tests.json),
[wave and chart controls](../../../tests/reference/m2_c03_recovery/c91fe98cb9/prerequisites.json),
[exact two-segment restarts](../../../tests/reference/m2_c03_recovery/c91fe98cb9/restarts.json)
and [four-step probes](../../../tests/reference/m2_c03_recovery/c91fe98cb9/probes.json).
Two additional eight-thread REANA workers then ran the rigid blast
and vortex concurrently at 32³. Their [readback](../../../tests/reference/m2_c03_recovery/c91fe98cb9/rigid32.json)
uses the [same initial and stage checks and conservative remap](recovery/rigid_diagnostics.py).
They have no registered accuracy verdict.

| Rigid vortex | x momentum | Energy | B x | Spectrum | Limited-face RMS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Guide | 0.030933 | 0.035971 | 0.065884 | 0.010018 | 0.031481 |
| Centered | 0.029926 | 0.035304 | 0.064413 | 0.009834 | 0.038524 |
| Drift | 0.029280 | 0.034464 | 0.061584 | 0.009562 | 0.034695 |

The drift control reduced all twelve field differences and the
spectrum difference relative to each previous rigid 32³ control.
Relative to guide, x momentum improved by 5.35%, total energy by
4.19%, B x by 6.53% and the spectrum by 4.55%. Limited-face RMS
increased from guide. The minimum pressure was 0.005161 and the
maximum gas budget residual 2.69e−14. On the blast the minimum
pressure was 0.76832, spectrum error 0.01826 and limited-face RMS
0.00011144. These data justify testing the candidate at 64³ after
the required staging. They cannot establish a full-resolution result.

### Rigid blast and vortex midplanes

The guide-field correction reduced the registered rigid blast density
error from 0.006854 to 0.001192 (limit 0.006151) and the pressure error
from 0.206394 to 0.067079 (limit 0.149288). The signed differences show
where the blast front and central pressure changed.
[Resolved](../../../tests/reference/m2_c03_recovery/ae975aa17c/blast-n64-rigid.json.gz)
and [Guide](../../../tests/reference/m2_c03_recovery/f9395b2ddf/blast-n64-rigid.json.gz)
used the same initial conditions, integration time and CT128 target.

![Rigid blast density, pressure and x magnetic field, both candidates and signed errors](../../../docs/images/c03_recovery_20261212/blast.png)

The rigid vortex shows stronger local differences in x momentum and
the magnetic field than the fixed run, especially near the centre of
this plane. Both columns use the [Resolved build](../../../tests/reference/m2_c03_recovery/ae975aa17c/outcome.json).

![Fixed and rigid vortex on the resolved profile with matching reference and signed errors](../../../docs/images/c03_recovery_20261212/vortex.png)

The [comparison reader](recovery/plot_comparison.py) checks the initial
state, terminal snapshot, 16³ remap and CT table against each archived
receipt. It reconstructs the laboratory-frame conserved fields on 64³
and verifies all twelve archived L1 differences on the original 16³
comparison grid. The displayed planes average the central two layers
of each 64³ field, including the restricted CT128 target. The last two
columns share a symmetric error scale within each row. The resolution
and slice choices here are for display only.

Run from the repository root with the collected REANA reduction
directories and frozen CT tables under `results/`. The first step needs
the C03 review environment. The second needs NumPy and Matplotlib.

```sh
python3 -B benchmarks/m2/c03/recovery/plot_comparison.py extract results results/c03-planes.npz
python3 -B benchmarks/m2/c03/recovery/plot_comparison.py plot results/c03-planes.npz docs/images/c03_recovery_20261212
```

The [Slip rigid blast](../../../tests/reference/m2_c03_recovery/fbe4515eb7/blast-n64-rigid.json.gz)
also passed all twelve fields, the spectrum (0.007403 ≤ 0.024694),
inversion, divergence and all 2,050 stages. Minimum pressure was
0.752176 and maximum normalized gas budget error was 5.152e−14.

### Drift selection on 12 December

[Selection five](recovery/selection-drift.json) fixes the optimized build
`bdeda42e1f` for `--projected-initial-v1 --cartesian-drift-hlld-v1`.
The original rules, readers, comparison tables and 512-step checkpoint
interval remain pinned. Use 24 fresh REANA staging cases, four
refinement comparisons, eight boosts and four timing prefixes before
the four full 64³ endpoints.

The [build and workspace suite](../../../tests/reference/m2_c03_recovery/bdeda42e1f/builds.json)
passed formatting, strict Clippy and 827 tests. The
[ten release motion cases and debug restart](../../../tests/reference/m2_c03_recovery/bdeda42e1f/mesh-tests.json),
[eight waves and sixteen controls](../../../tests/reference/m2_c03_recovery/bdeda42e1f/prerequisites.json),
[four restart chains](../../../tests/reference/m2_c03_recovery/bdeda42e1f/restarts.json)
and [four cost probes](../../../tests/reference/m2_c03_recovery/bdeda42e1f/probes.json)
passed. The workspace path in the two binary inspection commands is
represented by `$REANA_WORKSPACE`.

The [stream digests](../../../tests/reference/m2_c03_recovery/bdeda42e1f/parity.json)
match before and after the two performance changes. These include the
initial state, each stage and the complete endpoint. The 16³ fixed blast
and vortex used Centered (514 and 3,074 stages). The 32³ rigid blast
and vortex used Drift (1,026 and 6,144 stages). The
[second 32³ comparison](../../../tests/reference/m2_c03_recovery/bdeda42e1f/rigid32.json)
reproduced the previous physical diagnostics, conservative remap,
all twelve errors and magnetic spectrum exactly. These runs precede
the registered matrix and supply no 64³ verdict.

### Guide decision and the next comparisons

The [Guide decision](../../../tests/reference/m2_c03_recovery/f9395b2ddf/outcome.json)
reconciles all 28 rows, four ladders and eight boosts with their
independent reviews. Five of the six cases passed. The rigid vortex
reached time 1 with minimum pressure 0.00446719 and normalized
limited-face divergence RMS 0.022647. The x momentum, total energy,
x magnetic field and magnetic spectrum errors exceeded their limits
by 7.43%, 1.47%, 1.59% and 2.99%. The mean field is zero on this
fixture. The full Resolved and Guide rigid vortex traces, after the
first schema token, have the same SHA-256
`5cb2d256dc8e26db124ffed4c06bc7f1cf090d1bdadc82a1169dbe85cc741513`.
These runs agree through every one of the 12,290 stages and the final
snapshot. The pressure failure is resolved on this build. The C03
decision remains failed.

The [Centered rigid blast](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/blast-n64-rigid.json.gz)
passed its independent endpoint review with spectrum error 0.007400,
limited-face divergence RMS 3.854e−5 and minimum pressure 0.752129.

The [Drift staging review](../../../tests/reference/m2_c03_recovery/bdeda42e1f/diagnostics.json.gz)
passed all 24 fresh cases, four refinement comparisons and eight boosts.
The sphere order lower bounds were 2.875897 and 2.943206 and both tube
ladders decreased strictly. The minimum pressure was 0.00532537 and
the minimum CFL to step ratio was 1.38387. Maximum budget, mean field,
geometric conservation, projection and normalized boost differences
were 6.262e−14, 2.045e−14, 2.761e−13, 9.999e−12 and 2.014e−12.
All 24 initial conditions and full stage streams after the first
schema token agreed with Guide. The registered staging matrix contains
no rigid shock endpoints.

The [progress plot](../../../docs/images/c03_recovery_20261212/progress.png)
reads the original verdicts and each release's own archived reviews.
To refresh it after adding a new endpoint, run
`python3 benchmarks/m2/c03/recovery/plot_progress.py docs/images/c03_recovery_20261212/progress.png`.
The two lower charts use different denominators. The left shows how
each completed run compares with the registered 64³ limits. The right compares
the 32³ errors against Guide at the same resolution.

### Drift accuracy submission

All four [32-step workflows](../../../tests/reference/m2_c03_recovery/bdeda42e1f/timing.json)
matched their four-step probes and returned identified checkpoints.
The estimates including startup were 0.70 and 2.21 hours for fixed
and rigid blasts and 12.63 and 12.84 hours for fixed and rigid
vortices. Four independent workflows started at 13:44 UTC on
12 December. Each uses eight threads, the selected binary, the
registered limits, 512-step checkpoints and the original failure stops.
No prefix counts as a passed endpoint.

### Centered rigid vortex on 12 December

The [independent 64³ review](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/vortex-n64-rigid.json.gz)
covers the REANA evolution to time 1. The step cap was 1/6,144.
Reaching the exact end time required 6,145 accepted steps including
the final short interval, giving 12,290 stage records. The physical checks
passed, including a limited-face normalized divergence RMS of 0.02723.
Eleven of twelve field errors passed. The x-momentum error of 0.0154492
exceeded 0.0149689 by 3.21%. Total energy and B x now have margins of
4.78% and 3.06% below their limits and the spectrum error is 0.00326251
against 0.00333395. This endpoint fails the original joint criterion.
The two rigid-blast archives for Slip and Centered also now include the
spatial breakdown computed after the endpoint checks. Their verdicts
and all prior measurements are unchanged.

### Newton Slip diagnostic on 12 December

[Slurm job 1670](../../../tests/reference/m2_c03_recovery/fbe4515eb7/newton-rigid64.json.gz)
reached time 1 on 32 threads. The paired prefix and checkpoint matched
the registered eight-thread REANA timing probe. Across all 12,290 stages,
pressure stayed above 0.00451 and the maximum budget residual was
6.08e−14. Limited-face normalized divergence RMS was 0.02599.
The x-momentum error of 0.0157414 and spectrum error of 0.00335070
missed the limits by 5.16% and 0.50%, respectively. Keep the independent
REANA row and the thread comparison separate.

### Drift blast endpoints on 12 December

Both the [fixed](../../../tests/reference/m2_c03_recovery/bdeda42e1f/blast-n64-fixed.json.gz)
and [rigid](../../../tests/reference/m2_c03_recovery/bdeda42e1f/blast-n64-rigid.json.gz)
64³ REANA cases passed. On the rigid grid the largest fraction of a
field limit was 44.93% for pressure, the spectrum error was 0.007403
against 0.024694 and limited-face normalized divergence RMS was
3.85e−5. Minimum pressure was 0.75223 and the maximum conservation
residual was 5.26e−14 over 2,050 stages.

### Centered cross-cluster comparison

The [32-thread Newton review](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/newton-rigid64.json.gz)
and the eight-thread REANA endpoint agree. Their
[complete stream and checkpoint comparison](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/thread-parity.json)
matched all 13 checkpoint digests, the initial and evolution payloads
after their thread-count headers, the stage diagnostics and all
reference errors. Both missed the same x-momentum limit by 3.21%.
The segmented evolutions took 15,965 s on Newton and 12,398 s on
this REANA allocation. Queue time, prefix checks and initial-state
generation are excluded. Timings on other REANA workers vary widely.

Run the comparison on the collected campaign after storing the Newton
review in `newton-rigid64.json` and the registered review in
`rec-vortex-n64-rigid/endpoint.json`.

```sh
python3 -B benchmarks/m2/c03/recovery/slurm/compare_threads.py results/cb0f4e90f5
```

### Slip cross-cluster comparison

The [eight-thread REANA review](../../../tests/reference/m2_c03_recovery/fbe4515eb7/vortex-n64-rigid.json.gz)
confirmed both misses from Newton job 1670. Its
[thread comparison](../../../tests/reference/m2_c03_recovery/fbe4515eb7/thread-parity.json)
matched the two payloads, all 13 checkpoints, stage diagnostics and
accuracy measurements. The segmented runs took 29,985 s on this REANA
worker and 16,166 s on Newton. The timing order was reversed on the
Centered pair. These runs differ in host and thread count, so they
do not establish a general scaling factor.

### Centered 28-case review

The [fixed vortex](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/vortex-n64-fixed.json.gz)
passed its independent REANA review with a spectrum error of 0.00142332
and limited-face normalized RMS of 0.02568. The [full matrix](../../../tests/reference/m2_c03_recovery/cb0f4e90f5/outcome.json)
agreed with all four independent endpoint reviews and the 24 staging
cases, including all four ladders and eight boost pairs. The single
rigid-vortex x-momentum miss keeps this release at five of six.

### Drift full-resolution comparison on Newton

[Slurm job 1672](../../../tests/reference/m2_c03_recovery/bdeda42e1f/newton-rigid64.json.gz)
passed the independent rigid-rest vortex diagnostic. The 32-thread run
used the same Drift executable and first reproduced the 32-step REANA
prefix and checkpoint. The full evolution took 15,831 s. All 12 fields
passed against CT128 on the conservative 16³ comparison grid. The
smallest margin was 1.91% on x momentum (0.01468371 versus 0.01496891).
The spectrum error was 0.00305937 versus 0.00333395. The independent
normalized RMS values for cell least squares, face mean and limited face
were 0.0258022, 0.0258022 and 0.0270363. Across the 12,290 stages,
minimum pressure was 0.00453327, maximum budget error was 6.08e−14
and maximum true projection residual was 1.01e−12. This is a separate
thread-count comparison. The REANA matrix uses its own eight-thread
endpoint.

### Slip 28-case review

The [fixed vortex](../../../tests/reference/m2_c03_recovery/fbe4515eb7/vortex-n64-fixed.json.gz)
passed all 12 field checks and the spectrum comparison at time 1.
The spectrum error was 0.00142332 and the limited-face normalized RMS
was 0.02568. The [combined reduction](../../../tests/reference/m2_c03_recovery/fbe4515eb7/outcome.json)
matched the individual reviews, all four refinement ladders and all
eight boost pairs. The two rigid-vortex misses leave Slip at five of six.

### Drift 28-case review

The [aggregate reduction](../../../tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json)
passed all six recovery gates on `bdeda42e1f` using one executable and
the thresholds frozen in [selection five](recovery/selection-drift.json).
The 24 staging rows matched the preliminary review. Both sphere orders,
both tube orders and all eight boost comparisons passed. Both blasts
also passed the inversion checks. Each of the four independent endpoint
reviews passed its 12 field comparisons, spectrum and physical checks.

| REANA 64³ case | Stages | Minimum pressure | Maximum normalized budget error | Spectrum error / limit | Cell LS RMS | Face mean RMS | Limited face RMS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Blast fixed](../../../tests/reference/m2_c03_recovery/bdeda42e1f/blast-n64-fixed.json.gz) | 2,050 | 0.757884 | 1.1e-13 | 0.00867076 / 0.0246937 | 3.70826e-05 | 3.70826e-05 | 3.9025e-05 |
| [Blast rigid](../../../tests/reference/m2_c03_recovery/bdeda42e1f/blast-n64-rigid.json.gz) | 2,050 | 0.752228 | 5.26e-14 | 0.00740258 / 0.0246937 | 3.71813e-05 | 3.71813e-05 | 3.84804e-05 |
| [Vortex fixed](../../../tests/reference/m2_c03_recovery/bdeda42e1f/vortex-n64-fixed.json.gz) | 12,290 | 0.00447694 | 8.19e-14 | 0.00142332 / 0.00333395 | 0.0219246 | 0.0219246 | 0.0256836 |
| [Vortex rigid](../../../tests/reference/m2_c03_recovery/bdeda42e1f/vortex-n64-rigid.json.gz) | 12,290 | 0.00453327 | 6.08e-14 | 0.00305937 / 0.00333395 | 0.0258022 | 0.0258022 | 0.0270363 |

The last three columns use the independently evaluated dimensionless
magnetic divergence RMS for the cell least-squares, face-mean and
limited-face operators. The rigid vortex reached t = 1 with x-momentum
error 0.01468371 against 0.01496891. Its
[thread comparison](../../../tests/reference/m2_c03_recovery/bdeda42e1f/thread-parity.json)
matched both scientific payloads, stage diagnostics, accuracy and all
13 checkpoint digests. The measured elapsed times were
30,829 seconds on REANA at eight threads and
15,831 seconds on Newton at 32 threads. Machine and thread count changed
together. The original 9 December failures remain in the record. These
results cover only regular periodic fixed and rigid-rest charts using
global timesteps, the projected initialization and the Drift face method.

### Same-release figure check

The revised [blast](../../../docs/images/c03_recovery_20261212/drift/blast.png)
and [vortex](../../../docs/images/c03_recovery_20261212/drift/vortex.png)
figures use the fixed and rigid-rest 64³ endpoints of `bdeda42e1f`.
Extraction reproduced all 48 archived field errors against the reference
on the common 16³ grid before saving the
[display planes](../../../docs/images/c03_recovery_20261212/drift/planes.npz).
Pass `--drift` to `recovery/plot_comparison.py extract` to select this
release. The plot command reads the selection from the archive.
The earlier comparisons retain their original profiles.
