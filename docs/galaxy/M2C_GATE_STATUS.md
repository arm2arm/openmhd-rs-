# M2c gate status, 7 December 2026

This page lists every registered M2c gate with its current verdict and the
evidence behind it. It adds no new thresholds and changes none. The gate
definitions come from the fixture table in
[MESH_3D_SPEC §9](MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies)
(M01, M02, F01, F02, C01, C02, B01, C03), the stage packets in
[MOVING_MHD_STAGE_SPEC §11](MOVING_MHD_STAGE_SPEC.md) and the M2 checklist in the
[roadmap](../ROADMAP.md#m2--full-3d-moving-voronoi-mesh-48-weeks). The status covers the
periodic prescribed-motion scope only. Nothing here claims AREPO equivalence or
machine-precision magnetic divergence.

## Summary

M2c is not complete. M01, M02, S-CENTROID, S-CDOT, C01, restart and the uniform
midpoint slab passed. F01 and F02 hold scoped qualifications for named profiles,
and the strict F01 verdict stays open. C02, B01 and C03 are open. C02 has
passing four-resolution ladders for 6 of its 12 mesh and motion families, but no
single named solver configuration has passed all 12 yet.

## Gate table

| Gate | Registered criterion (abridged) | Status | Measured against threshold | Evidence |
| --- | --- | --- | --- | --- |
| S-CENTROID | Smooth derivative error decreases at second order, ≤1e-7 scaled at the finest level | Passed | All 50 independent REANA cases passed | [Centroid rates](M2C_CENTROID_RATES.md#measured-reana-results) |
| S-CDOT | Derivative error decreases at second order to roundoff, ≤1e-7 scaled | Passed | Finest derivative error 1.21e-9 against 1e-7 | [Moving curl](M2C_MOVING_CURL_RESULTS.md) |
| M01 | Rigid volume, area and centroid drift ≤1e-10; second-order volume derivative, ≤1e-7 finest | Passed | All 26 workflows passed; rigid translations conserved total volume exactly | [Motion references](../../benchmarks/m2/motion/README.md#m01-motion-references) |
| M02 | Shared GCL ≤1e-12; uniform state ≤1e-10; E1–E5 transient-face coverage and exchange | Passed | Six shear trajectories and 54 transient-face paths passed | [M02 record](../../tests/reference/m2_prescribed_motion/20261129-m02.json) |
| F01 | Smooth B L1 order ≥1.8, finest ≤0.1, divergence RMS decreases | Scoped qualification (owner decision, 1 Dec 2026); strict gate open | 20 strict ladders passed; the four Cartesian fixed or rigid families failed strict divergence decrease and passed the separately registered roundoff diagnostic | [F01 qualification](../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/f01-qualification.json) · [Scope](../../benchmarks/m2/advection/LOW_DISSIPATION_POINT.md#scoped-f01-qualification) |
| F02 | Smooth bump order ≥1.8; nonsmooth errors decrease; rigid drift ≤1e-10 | Scoped qualification for `openmhd-f02-periodic-kinematic-characteristic-v1` | All 144 crossings and 48 ladders passed; sphere orders 3.008–3.183 | [F02 qualification](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-qualification.json) |
| C01 | Gas budgets and uniform-state drift ≤1e-10; exact per-face antisymmetry | Passed (scoped C01 suite) | Six smooth trajectories, the 319-interval topology trajectory and six oblique permutations passed; maximum uniform-state drift 2.97e-15 | [C01 qualification](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-uniform-qualification.json) · [Stage review](M2C_C01_STAGE_REVIEW.md#scoped-c01-qualification) |
| C02 | Finest-three B L1 order ≥1.8; finest B error / 0.1 ≤ 0.02; budgets ≤1e-10; positive states. Two waves × regular/jitter × fixed/rigid/deforming at N=8–64 | **Open** | 6 of 12 families have a passing ladder, using three different named reconstructions; the matrix below lists each family | [C02 matrix](#c02-family-matrix) |
| B01 | Smooth boost differences ≤1e-8 (amplitude and fixed-state normalization); mean field ≤1e-9; budgets ≤1e-10 | **Open** | All 16 fixed and rigid 8³ wave pairs passed, the largest difference 3.51e-13. The deforming 8³ pairs have archived passing evidence for windows 1–15 of 128 (largest 2.31e-12); the automatic controller has advanced to windows 29–30, which are running. Other B01 fixtures not started | [Fixed and rigid pairs](../../benchmarks/m2/alfven/README.md#joint-fluid-and-mesh-boosts) · [Deforming windows](../../tests/reference/m2c_oblique_wave/c02-b01-rounded-window15-20261207/window15-and-continuation.json) |
| C03 | Benchmark-specific limits frozen before execution; positivity, budget, boost and GCL gates apply | **Not started as a gate** | Initial conditions, independent constrained-transport references and native controls exist. The gate depends on C02 and B01, and its limits are not yet frozen | [C03 preparation](../../benchmarks/m2/c03/README.md) |
| S-ORDER | Temporal order ≥1.8 above spatial and solve floors on nonrigid meshes; physical B spatial order ≥1.8 | Partly measured | All 24 fitted predictor and final temporal orders exceeded 1.8 at fixed 4³ and 6³. The labelled old-endpoint comparison and branch-history review are open | [Temporal reference](M2C_TEMPORAL_REFERENCE.md#measured-temporal-convergence) |
| Shared-face cell-average curl | Moving-MHD qualification of the named curl, including strict three-operator divergence decrease | Open | 16³–64³ orders 2.084 and 2.056; cell least-squares and arithmetic-face divergence increased on the first refinement | [Shared-face validation](M2C_SHARED_FACE_VALIDATION.md#finer-grid-diagnostic) |
| Advective gauge and mean field on moving cells | Mean ≤1e-9 B scale | Open | Constant gauge and harmonic mean passed on 768 jittered rigid stages (largest drift 2.32e-15); deforming flows and nonconstant gauge transport not yet validated | [Gauge audit](../../tests/reference/m2c_oblique_wave/c02-rigid-standing-gauge-audit-20261206/verification.json) |
| Coupled fluxes through topology changes | Refinement comparisons ≤1e-4 scaled | Open | 69-cell nonlinear trajectory passed both refinement pairs (largest 1.70e-8); further paths and field transport open | [Coupled trajectory](../../benchmarks/m2/events/COUPLED.md#complete-nonlinear-trajectory) |
| Restart | Fresh-process restart reproduces every cell and stage | Passed | Four restarts reproduced every word on one- and two-thread layouts | [Restart](M2C_SMOOTH_RESTART.md#measured-results) |
| Midpoint-frozen motion, uniform slab | Lower temporal order ≥1.8 | Passed | Minimum lower order 1.99958; finest endpoint error ≤4.34e-12 | [Slab ladder](../../tests/reference/m2c_oblique_wave/c02-midpoint-rounded-ladder-20261203/verification.json) |
| State-dependent motion and bounded U1–U4 | Required before long C03, gravity or merger coupling | Not started | Prescribed-path success does not replace these | [Stage spec](MOVING_MHD_STAGE_SPEC.md) |

## C02 family matrix

Each row is one registered C02 family at cap $T/(16N)$. A passing family needs
finest-three order ≥1.8 and finest magnetic error ≤2% of the wave amplitude on
one executable at $N=8,16,32,64$.

| Wave | Mesh | Motion | Named reconstruction | 64³ error | Finest-three order | Verdict | Evidence |
| --- | --- | --- | --- | ---: | ---: | --- | --- |
| Travelling | regular | fixed | `compact-cell-averages-residual-correction-v1` | 1.658% | 2.444 | Pass | [Ladder](../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/regular-fixed-travelling-ladder/verification.json) |
| Travelling | regular | fixed | original compact | 2.254% | 2.243 | Fail (retained) | [Ladder](../../tests/reference/m2c_oblique_wave/c02-fixed-travelling-four-resolutions-20261203/verification.json) |
| Standing | regular | fixed | `compact-cell-averages-residual-correction-v1` | 2.102% | 1.560 | Fail (retained) | [Ladder](../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/regular-fixed-standing-ladder/verification.json) |
| Standing | regular | fixed | `compact-cell-averages-mesh-scaled-residual-v1` | 0.2318% | 3.098 | Pass | [Ladder](../../tests/reference/m2c_oblique_wave/c02-slurm-regular-standing-ladder-20261205/verification.json) |
| Standing | regular | fixed | `compact-cell-averages-projected-initial-v1` | 0.1691% | 2.907 | Pass | [Ladders](../../tests/reference/m2c_oblique_wave/c02-regular-fixed-projected-20261208/verification.json) |
| Travelling | regular | fixed | `compact-cell-averages-projected-initial-v1` | 0.9909% | 2.702 | Pass | [Ladders](../../tests/reference/m2c_oblique_wave/c02-regular-fixed-projected-20261208/verification.json) |
| Standing | regular | rigid | `compact-cell-averages-projected-initial-v1` | 0.748% | 2.738 | Pass | [Ladders](../../tests/reference/m2c_oblique_wave/c02-regular-rigid-full-period-ladders-20261206/verification.json) |
| Travelling | regular | rigid | `compact-cell-averages-projected-initial-v1` | 1.423% | 2.613 | Pass | [Ladders](../../tests/reference/m2c_oblique_wave/c02-regular-rigid-full-period-ladders-20261206/verification.json) |
| Standing | jitter | fixed | `compact-cell-averages-residual-correction-v1` | 1.164% | 2.465 | Pass | [Ladders](../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-period-recovery-20261206/common-binary-ladders.json) |
| Travelling | jitter | fixed | `compact-cell-averages-residual-correction-v1` | 1.719% | 2.652 | Pass | [Ladders](../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-period-recovery-20261206/common-binary-ladders.json) |
| Standing | jitter | rigid | `compact-cell-averages-projected-initial-v1` | running | — | Open: 8³–32³ reviewed (16³ 48.48%, 32³ 9.29%); 64³ period running | [32³ period](../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/averaged-screen-n32-standing-period.json) · [64³ launch](../../tests/reference/m2c_oblique_wave/c02-rigid-jitter64-averaged-period-20261207/release.json) |
| Travelling | jitter | rigid | `compact-cell-averages-projected-initial-v1` | running | — | Open: 8³–32³ reviewed (16³ 64.70%, 32³ 14.58%); 64³ period running | [32³ period](../../tests/reference/m2c_oblique_wave/c02-rigid-jitter32-averaged-full-period-20261207/verification.json) · [64³ launch](../../tests/reference/m2c_oblique_wave/c02-rigid-jitter64-averaged-period-20261207/release.json) |
| Standing | regular, jitter | deforming | — | — | — | Not started as ladders. The regular 8³ three-level temporal windows passed through window 6 of 128; window 7 was preflighted and is not running | [Sixth window](../../tests/reference/m2c_oblique_wave/c02-standing-sixth-complete-20261206/verification.json) |
| Travelling | regular, jitter | deforming | — | — | — | Not started as ladders. The regular 8³ three-level temporal windows passed through window 4 of 128; window 5 passed its lower pair and its finest comparison is unrecorded | [Fourth and fifth windows](../../tests/reference/m2c_oblique_wave/c02-slurm-travelling-fourth-finer-20261206/verification.json) |

The residual-correction profile fails the regular fixed standing family, so it
cannot qualify C02 alone. The mesh-scaled profile has one passing family. The
projected-initial profile uses the mesh-scaled evolution with a projected
initial field. It passes the two regular rigid families and, since 8 December
2026, the two regular fixed families. No ladder with it has failed. The
jittered fixed families are being rerun with it.

## Jobs running on 7 December 2026

| Purpose | Location | Jobs | Expected native time |
| --- | --- | --- | --- |
| C02 jittered rigid travelling, 64³ full period | Newton, `c02-rigid-jitter64-averaged-period-20261207/travelling` in the project scratch root | seed 1427 passed; segment 1 is job 1428 and each segment submits the next | 119.6 h estimate, 38 steps per segment |
| C02 jittered rigid standing, 64³ full period | same root, `standing` | seed 1430 passed; segment 1 is job 1431 | 146.5 h estimate, 31 steps per segment |
| B01 deforming 8³, windows 29–30 of 128 | Newton, `b01-rounded-chart-window10-20261206` in the same root | 1413, 1419–1421, with dependent comparisons 1414 and 1422 | about 1–2.5 h per window |

The two 64³ chains reuse the averaged-screen executable, case and checkpoints of
the independently reviewed two-step calibrations (jobs 1150 and 1152). Each
segment rechecks the gas budget, mean field, GCL, projection residual,
positivity and fallback count before it submits the next segment. The final
segment submits the independent full-period review. The native budget was
revised prospectively from the calibration, as §9 permits. The final time,
cap and thresholds are unchanged.

## What is left

1. **Rerun the fixed C02 families with the chosen configuration.** On 7
   December 2026 the owner chose `compact-cell-averages-projected-initial-v1`
   as the single C02 configuration. The regular and jittered fixed families
   must be rerun with it at 8³–64³. The regular fixed families use the exact
   Fourier projection and do not depend on the preconditioner. They were
   run on Newton on 8 December 2026 (jobs 1436–1453) with the executable of
   the passing regular rigid ladders, and both passed: 64³ errors 0.169%
   standing and 0.991% travelling, finest-three orders 2.91 and 2.70. Item 4
   found no resolution-independent preconditioner. The jittered fixed families
   therefore use the averaged-screen executable of the jittered rigid
   ladders. They were launched on 8 December 2026: 8³ and 16³ as single
   periods (jobs 1458–1465), and 32³ and 64³ as checkpointed chains on 16
   workers after an 8³ fixed-frame restart control (job 1466; calibrations
   1467–1470 start the chains). At its measured cost each jittered fixed 64³
   period takes about 4–6 days.
2. **Finish the jittered rigid 64³ periods.** The chains above produce the
   finest-grid verdicts. From the 16³–32³ ratios, the standing wave is projected
   to land near 1.3–1.8% and the travelling wave near 2.1–3.3%. The
   travelling family could fail. Amplitude damping dominates the 32³ error
   (85.10% of the analytic amplitude retained). A failure would point to the
   advective dissipation of the compact reconstruction under a uniform flow of
   speed 2.29 through the jittered mesh, rather than to the initialization.
3. **Deforming C02 families.** The certified event clock
   resolves every topology event. At 8³ one period needs 128 checkpointed
   windows of 256–1,024 intervals, and the deforming chains have reached
   windows 4–6 (three-level temporal check) and 29–30 (B01). The cost grows with the
   number of faces and events, so the registered 16³–64³ deforming ladders are
   out of reach with the current geometry path and Newton allocation. The
   owner chose a faster certified event path (7 December 2026). It must keep
   every certified check: GCL, budgets, projection residual, positivity and
   fallbacks. This page does not change the gate. The first part (8 December)
   shares minors across the exact enumeration, isolates roots on the
   start-root cofactor and stores short dyadics inline. One deforming $8^3$
   step gives byte-identical output in about one fifth of the time
   ([local evidence](../../tests/reference/m2c_oblique_wave/c02-event-path-speed-20261208/local-8cubed.json)).
   On Newton, B01 window 1 took 627 s instead of 1,170 s on both waves, with
   identical output apart from the checkpoint line
   ([Newton comparison](../../tests/reference/m2c_oblique_wave/c02-event-path-speed-20261208/newton-comparison.json)). The second
   part reuses exact hull predicates during re-tessellation. Locally, B01
   window 1 then takes about 147 s on four threads, down from 359 s, with
   identical output apart from the checkpoint line
   ([local evidence](../../tests/reference/m2c_oblique_wave/c02-event-path-speed-20261208/local-8cubed-hull.json)).
4. **Projection cost.** The screened projection takes 92–94% of each jittered
   64³ step, and its iteration count roughly doubles per grid halving (about 850
   per solve at 32³, 1,603 at 64³). Three cheaper preconditioner trials missed
   the 10% calibration gate. On 7 December 2026 the owner made a
   resolution-independent preconditioner the next engineering priority. The
   study on 8 December 2026 tested Fourier, Schwarz (patches up to 343
   cells), gradient auxiliary-space and algebraic multigrid variants at
   8³–32³. Every variant grew by 1.8–2.2 times per doubling of N. The jittered
   quadratic shared-face curl has no exact discrete gradient, and its
   near-kernel of about N³ high-frequency modes differs from the averaged
   operator's kernel. A resolution-independent solver needs a research coarse
   space or a curl with an exact discrete gradient, which would change the
   method. On 8 December 2026 the owner closed this item with the study and
   moved engineering to the faster certified event path (item 3). Neither
   option will be pursued.
   [Study](../../tests/reference/m2c_oblique_wave/c02-screen-preconditioner-study-20261208/study.json)
5. **B01.** Finish the 128 deforming 8³ windows and run the remaining
   fixtures (uniform mean field, rigid prescribed loop, coupled nonsmooth
   loop, rotations and permutations, restart pairs). The B01 deforming branch
   was reconciled with the consolidated C02 work on 7 December 2026 (owner
   decision); its window evidence through window 15 is now in this tree.
6. **C03.** After C02 and B01, freeze the blast and vortex limits from the
   existing reference-uncertainty studies before execution.
7. **Remaining stage packets.** S-ORDER's labelled endpoint comparison,
   S-PARTITION, the nonconstant advective gauge on deforming meshes, the strict
   shared-face divergence requirement, coupled flux validation on further
   topology paths, state-dependent motion and bounded U1–U4.
