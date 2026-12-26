# M2c gate status and M2 close, 9 December 2026

For the subsequent full-period wave measurements see the [C4 decision](../../benchmarks/m2/deforming-ladder/c4/README.md).
The decisions and stopped chains below describe the earlier executable.

This page lists every registered M2c gate with its 9 December verdict and the
evidence behind it. It adds no new thresholds and changes none. The gate
definitions come from the fixture table in
[MESH_3D_SPEC §9](MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies)
(M01, M02, F01, F02, C01, C02, B01, C03), the stage packets in
[MOVING_MHD_STAGE_SPEC §11](MOVING_MHD_STAGE_SPEC.md) and the M2 checklist in the
[roadmap](../ROADMAP.md#m2--full-3d-moving-voronoi-mesh-48-weeks). The status covers the
periodic prescribed-motion scope only. Nothing here claims AREPO equivalence or
machine-precision magnetic divergence.

## M2 close (owner decision, 9 December 2026)

**M2 is closed as executed but not passed.** C03 failed against its frozen
limits, so the M2 physical gate is not accepted. Nothing is loosened,
reinterpreted or rerun, and no threshold changed. The source revision is
`026d6524`, the merge of the C03 results.

| Status | Items |
| --- | --- |
| Accepted or passed, unchanged | M2a and M2b acceptance. The M2c gates M01, M02, S-CENTROID, S-CDOT, C01, restart and the uniform midpoint slab. The scoped qualifications of F01, F02 and C02, and B01 scoped to the fixed and rigid pairs. The C03 checks that passed: Phase 0, stage budgets, GCL, mean field, projection, positivity in Phase 1, staging margins, uniform boosts, the `tube_z` ladder, blast divergence and inversion, and the fixed $64^3$ vortex's stages, positivity and divergence |
| Failed (C03, frozen limits) | Sphere advection order (0.642 and 0.679 against 1.8). Blast $64^3$ accuracy (1.29–1.78 times the limit) and spectrum. Fixed vortex $64^3$ accuracy (1.09–1.35 times) and spectrum. Rigid rest vortex positivity (step 1092) |
| Carried forward | A C03 rerun under a new freeze after a method change. Sphere field advection with characteristic transport. The jittered and deforming C02 families. The deforming B01 windows and other B01 fixtures. The stage packets. The strict F01 and C02 gates |

**Next.** The follow-up the owner chose is pressure robustness in
kinetic-dominated cells: a positivity-preserving limiter or a
dual-energy/entropy update, to be chosen later. It comes before the M4
per-cell MHD time steps. The gravity time bins (C1 branch) do not depend on
it and may proceed.

[M2 close record](../../tests/reference/m2_close/not-passed-20261209/m2-close.json) ·
[C03 results](../../benchmarks/m2/c03/RESULTS.md)

## Summary

On 8 December 2026 the owner closed M2c with a scoped qualification, as was
done earlier for F01, F02 and C01. The strict C02 gate cannot pass. The four
deforming families have no ladders, and their $16^3$–$64^3$ runs are out of
reach with the current certified geometry path. The jittered rigid
travelling family was projected above the 2% limit at $64^3$.

- **Passed:** M01, M02, S-CENTROID, S-CDOT, C01, restart and the uniform
  midpoint slab.
- **Scoped qualifications:** F01, F02 and C02 hold scoped qualifications for
  named profiles. Their strict verdicts stay open.
- **B01:** scoped to the fixed and rigid $8^3$ wave pairs.
- **Executed and failed:** C03 (8–9 December 2026; see the table below).
- **Carried forward as open work:** the remaining B01 fixtures, the
  jittered and deforming C02 families and the stage packets.

The close changes no threshold or gate definition.
[Scoped close record](../../tests/reference/m2c_oblique_wave/m2c-scoped-close-20261208/scoped-close.json)

## Scoped close (owner decision, 8 December 2026)

| Gate | Scoped verdict | What the scope covers | Carried forward as open |
| --- | --- | --- | --- |
| C02 | Scoped qualification `openmhd-c02-regular-fixed-rigid-projected-initial-v1`; strict gate open | `compact-cell-averages-projected-initial-v1` on one executable (source `63e37d09`, binary `8c2813ee`), regular (Cartesian) meshes, fixed and rigid motion, standing and travelling waves, $N=8$–$64$ at cap $T/(16N)$. All four families passed: finest-three orders 2.61–2.91, $64^3$ errors 0.169–1.423% | Jittered fixed (passed with `compact-cell-averages-residual-correction-v1`; the projected-initial $64^3$ periods were stopped). Jittered rigid ($64^3$ periods stopped). All four deforming families (no ladders) |
| B01 | Scoped to the fixed and rigid pairs; deforming windows and other fixtures open | All 16 fixed and rigid $8^3$ wave pairs; largest difference $3.51\times10^{-13}$. Deforming $8^3$ windows archived so far: standing 1–31 and travelling 1–32 of 128, largest difference $2.62\times10^{-12}$ | Deforming windows 32–128 (standing) and 33–128 (travelling). Uniform mean field, rigid prescribed loop, coupled nonsmooth loop, rotations and permutations, restart pairs |
| F01 | Scoped qualification (1 December 2026), unchanged | `openmhd-f01-periodic-kinematic-low-dissipation-v1` | Closed by the owner on 23 December 2026; the four Cartesian strict divergence verdicts stay failed |
| F02 | Scoped qualification, unchanged | `openmhd-f02-periodic-kinematic-characteristic-v1` | — |
| C01 | Passed (scoped C01 suite), unchanged | Six smooth trajectories, the 319-interval topology trajectory and six oblique permutations | — |
| C03 | **Executed 8–9 December 2026; failed** against the frozen limits | Scope `openmhd-c03-regular-fixed-rigid-projected-initial-v1` within the scoped C02: regular fixed and rigid meshes, `compact-cell-averages-projected-initial-v1`. Staging, budgets, boosts, `tube_z` advection, blast divergence and inversion pass. The sphere advection order, the blast and vortex $64^3$ accuracy and spectrum, and the rigid rest vortex positivity fail. The fixed $64^3$ vortex passes its physical checks. [Results](../../benchmarks/m2/c03/RESULTS.md) · [Frozen limits and run plan](../../benchmarks/m2/c03/FREEZE.md) | A method change (positivity or dual-energy update, flow-following mesh) under a new freeze; no limit changes |
| Stage packets | Carried forward | S-ORDER temporal orders measured at $4^3$ and $6^3$ | Everything listed under [Carried forward](#carried-forward) |

## Gate table

| Gate | Registered criterion (abridged) | Status | Measured against threshold | Evidence |
| --- | --- | --- | --- | --- |
| S-CENTROID | Smooth derivative error decreases at second order, ≤1e-7 scaled at the finest level | Passed | All 50 independent REANA cases passed | [Centroid rates](M2C_CENTROID_RATES.md#measured-reana-results) |
| S-CDOT | Derivative error decreases at second order to roundoff, ≤1e-7 scaled | Passed | Finest derivative error 1.21e-9 against 1e-7 | [Moving curl](M2C_MOVING_CURL_RESULTS.md) |
| M01 | Rigid volume, area and centroid drift ≤1e-10; second-order volume derivative, ≤1e-7 finest | Passed | All 26 workflows passed; rigid translations conserved total volume exactly | [Motion references](../../benchmarks/m2/motion/README.md#m01-motion-references) |
| M02 | Shared GCL ≤1e-12; uniform state ≤1e-10; E1–E5 transient-face coverage and exchange | Passed | Six shear trajectories and 54 transient-face paths passed | [M02 record](../../tests/reference/m2_prescribed_motion/20261129-m02.json) |
| F01 | Smooth B L1 order ≥1.8, finest ≤0.1, divergence RMS decreases | Closed (owner decision, 23 Dec 2026) with four failed strict verdicts on record; scoped qualification of 1 Dec 2026 unchanged | 20 strict ladders passed; the four Cartesian fixed or rigid families failed strict divergence decrease and passed the separately registered roundoff diagnostic | [F01 qualification](../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/f01-qualification.json) · [Scope](../../benchmarks/m2/advection/LOW_DISSIPATION_POINT.md#scoped-f01-qualification) |
| F02 | Smooth bump order ≥1.8; nonsmooth errors decrease; rigid drift ≤1e-10 | Scoped qualification for `openmhd-f02-periodic-kinematic-characteristic-v1` | All 144 crossings and 48 ladders passed; sphere orders 3.008–3.183 | [F02 qualification](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-qualification.json) |
| C01 | Gas budgets and uniform-state drift ≤1e-10; exact per-face antisymmetry | Passed (scoped C01 suite) | Six smooth trajectories, the 319-interval topology trajectory and six oblique permutations passed; maximum uniform-state drift 2.97e-15 | [C01 qualification](../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-uniform-qualification.json) · [Stage review](M2C_C01_STAGE_REVIEW.md#scoped-c01-qualification) |
| C02 | Finest-three B L1 order ≥1.8; finest B error / 0.1 ≤ 0.02; budgets ≤1e-10; positive states. Two waves × regular/jitter × fixed/rigid/deforming at N=8–64 | Scoped qualification `openmhd-c02-regular-fixed-rigid-projected-initial-v1` (owner decision, 8 Dec 2026); strict gate open | The four regular fixed and rigid families pass with `compact-cell-averages-projected-initial-v1` ($64^3$ errors 0.169–1.423%, orders 2.61–2.91). The jittered fixed families passed only with `compact-cell-averages-residual-correction-v1`. With projected-initial they were reviewed through $32^3$ (standing 1.989%, travelling 10.32%). The jittered rigid $64^3$ periods and all deforming families have no verdict | [C02 matrix](#c02-family-matrix) |
| B01 | Smooth boost differences ≤1e-8 (amplitude and fixed-state normalization); mean field ≤1e-9; budgets ≤1e-10 | Scoped to the fixed and rigid pairs (owner decision, 8 Dec 2026); deforming windows and other fixtures open | All 16 fixed and rigid 8³ wave pairs passed, the largest difference 3.51e-13. The deforming 8³ pairs passed standing windows 1–31 and travelling windows 1–32 of 128 (largest 2.62e-12). Their chains were stopped on 8 December 2026. Other B01 fixtures not started | [Fixed and rigid pairs](../../benchmarks/m2/alfven/README.md#joint-fluid-and-mesh-boosts) · [Windows 1–15](../../tests/reference/m2c_oblique_wave/c02-b01-rounded-window15-20261207/window15-and-continuation.json) · [Windows 16–32](../../tests/reference/m2c_oblique_wave/m2c-scoped-close-20261208/b01-deforming-windows.json) |
| C03 | Benchmark-specific limits frozen before execution; positivity, budget, boost and GCL gates apply | **Executed; failed (9 Dec 2026)** | The 28 frozen runs ran on Newton with no limit or run changed. Failed: sphere advection order (0.642 and 0.679 against 1.8; [investigation](../../benchmarks/m2/c03/SPHERE_INVESTIGATION.md)), blast $64^3$ accuracy (1.29–1.78 times the limit) and spectrum, fixed vortex $64^3$ accuracy (1.09–1.35 times the limit) and spectrum, and rigid rest vortex positivity (step 1092). An owner-approved replay traced the rigid vortex failure to a face-flux internal-energy drain in a kinetic-dominated cell, not a rigid-path defect. | [Results](../../benchmarks/m2/c03/RESULTS.md) · [Verdicts](../../tests/reference/m2c_c03_initial/c03-campaign-20261208-a02/verification.json) · [Frozen limits](../../benchmarks/m2/c03/FREEZE.md) |
| S-ORDER | Temporal order ≥1.8 above spatial and solve floors on nonrigid meshes; physical B spatial order ≥1.8 | Partly measured; carried forward | All 24 fitted predictor and final temporal orders exceeded 1.8 at fixed 4³ and 6³. The labelled old-endpoint comparison and branch-history review are open | [Temporal reference](M2C_TEMPORAL_REFERENCE.md#measured-temporal-convergence) |
| Shared-face cell-average curl | Moving-MHD qualification of the named curl, including strict three-operator divergence decrease | Open; carried forward | 16³–64³ orders 2.084 and 2.056; cell least-squares and arithmetic-face divergence increased on the first refinement | [Shared-face validation](M2C_SHARED_FACE_VALIDATION.md#finer-grid-diagnostic) |
| Advective gauge and mean field on moving cells | Mean ≤1e-9 B scale | Open; carried forward | Constant gauge and harmonic mean passed on 768 jittered rigid stages (largest drift 2.32e-15); deforming flows and nonconstant gauge transport not yet validated | [Gauge audit](../../tests/reference/m2c_oblique_wave/c02-rigid-standing-gauge-audit-20261206/verification.json) |
| Coupled fluxes through topology changes | Refinement comparisons ≤1e-4 scaled | Open; carried forward | 69-cell nonlinear trajectory passed both refinement pairs (largest 1.70e-8); further paths and field transport open. The [strong flow waves](../../benchmarks/m2/flow-mesh/README.md) cover repeated changes with the field up to 32³ and fail one divergence limit; the owner closed that roadmap item on 24 December 2026 ([record](../../benchmarks/m2/flow-mesh/closure.json)), which does not close this gate | [Coupled trajectory](../../benchmarks/m2/events/COUPLED.md#complete-nonlinear-trajectory) |
| Restart | Fresh-process restart reproduces every cell and stage | Passed | Four restarts reproduced every word on one- and two-thread layouts | [Restart](M2C_SMOOTH_RESTART.md#measured-results) |
| Midpoint-frozen motion, uniform slab | Lower temporal order ≥1.8 | Passed | Minimum lower order 1.99958; finest endpoint error ≤4.34e-12 | [Slab ladder](../../tests/reference/m2c_oblique_wave/c02-midpoint-rounded-ladder-20261203/verification.json) |
| State-dependent motion and bounded U1–U4 | Required before long C03, gravity or merger coupling | Not started; carried forward | Prescribed-path success does not replace these | [Stage spec](MOVING_MHD_STAGE_SPEC.md) |

## C02 family matrix

Each row is one registered C02 family at cap $T/(16N)$. A passing family needs
finest-three order ≥1.8 and finest magnetic error ≤2% of the wave amplitude on
one executable at $N=8,16,32,64$. The scoped qualification covers the four rows
marked **In scope**.

| Wave | Mesh | Motion | Named reconstruction | 64³ error | Finest-three order | Verdict | Evidence |
| --- | --- | --- | --- | ---: | ---: | --- | --- |
| Travelling | regular | fixed | `compact-cell-averages-residual-correction-v1` | 1.658% | 2.444 | Pass | [Ladder](../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/regular-fixed-travelling-ladder/verification.json) |
| Travelling | regular | fixed | original compact | 2.254% | 2.243 | Fail (retained) | [Ladder](../../tests/reference/m2c_oblique_wave/c02-fixed-travelling-four-resolutions-20261203/verification.json) |
| Standing | regular | fixed | `compact-cell-averages-residual-correction-v1` | 2.102% | 1.560 | Fail (retained) | [Ladder](../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/regular-fixed-standing-ladder/verification.json) |
| Standing | regular | fixed | `compact-cell-averages-mesh-scaled-residual-v1` | 0.2318% | 3.098 | Pass | [Ladder](../../tests/reference/m2c_oblique_wave/c02-slurm-regular-standing-ladder-20261205/verification.json) |
| Standing | regular | fixed | `compact-cell-averages-projected-initial-v1` | 0.1691% | 2.907 | Pass. **In scope** | [Ladders](../../tests/reference/m2c_oblique_wave/c02-regular-fixed-projected-20261208/verification.json) |
| Travelling | regular | fixed | `compact-cell-averages-projected-initial-v1` | 0.9909% | 2.702 | Pass. **In scope** | [Ladders](../../tests/reference/m2c_oblique_wave/c02-regular-fixed-projected-20261208/verification.json) |
| Standing | regular | rigid | `compact-cell-averages-projected-initial-v1` | 0.748% | 2.738 | Pass. **In scope** | [Ladders](../../tests/reference/m2c_oblique_wave/c02-regular-rigid-full-period-ladders-20261206/verification.json) |
| Travelling | regular | rigid | `compact-cell-averages-projected-initial-v1` | 1.423% | 2.613 | Pass. **In scope** | [Ladders](../../tests/reference/m2c_oblique_wave/c02-regular-rigid-full-period-ladders-20261206/verification.json) |
| Standing | jitter | fixed | `compact-cell-averages-residual-correction-v1` | 1.164% | 2.465 | Pass (other profile) | [Ladders](../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-period-recovery-20261206/common-binary-ladders.json) |
| Travelling | jitter | fixed | `compact-cell-averages-residual-correction-v1` | 1.719% | 2.652 | Pass (other profile) | [Ladders](../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-period-recovery-20261206/common-binary-ladders.json) |
| Standing | jitter | fixed | `compact-cell-averages-projected-initial-v1` | stopped | — | Open: reviewed periods 8³ 41.81%, 16³ 14.14%, 32³ 1.989%; $64^3$ chain stopped at 3.3% of the period | [Periods and stopped chain](../../tests/reference/m2c_oblique_wave/c02-jitter-fixed-projected-20261208/verification.json) |
| Travelling | jitter | fixed | `compact-cell-averages-projected-initial-v1` | stopped | — | Open: reviewed periods 8³ 70.61%, 16³ 52.79%, 32³ 10.32%; $64^3$ chain stopped at 3.8% of the period | [Periods and stopped chain](../../tests/reference/m2c_oblique_wave/c02-jitter-fixed-projected-20261208/verification.json) |
| Standing | jitter | rigid | `compact-cell-averages-projected-initial-v1` | stopped | — | Open: 8³–32³ reviewed (16³ 48.48%, 32³ 9.29%); $64^3$ chain stopped at 6.25% of the period | [32³ period](../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/averaged-screen-n32-standing-period.json) · [Stopped chain](../../tests/reference/m2c_oblique_wave/m2c-scoped-close-20261208/stopped-chains.json) |
| Travelling | jitter | rigid | `compact-cell-averages-projected-initial-v1` | stopped | — | Open: 8³–32³ reviewed (16³ 64.70%, 32³ 14.58%); $64^3$ chain stopped at 7.6% of the period; projected 2.1–3.3% at $64^3$ | [32³ period](../../tests/reference/m2c_oblique_wave/c02-rigid-jitter32-averaged-full-period-20261207/verification.json) · [Stopped chain](../../tests/reference/m2c_oblique_wave/m2c-scoped-close-20261208/stopped-chains.json) |
| Standing | regular, jitter | deforming | — | — | — | Open: no ladders. The regular 8³ three-level temporal windows passed through window 6 of 128 | [Sixth window](../../tests/reference/m2c_oblique_wave/c02-standing-sixth-complete-20261206/verification.json) |
| Travelling | regular, jitter | deforming | — | — | — | Open: no ladders. The regular 8³ three-level temporal windows passed through window 4 of 128; window 5 passed its lower pair and its finest comparison is unrecorded | [Fourth and fifth windows](../../tests/reference/m2c_oblique_wave/c02-slurm-travelling-fourth-finer-20261206/verification.json) |

The residual-correction profile fails the regular fixed standing family, so it
cannot qualify C02 alone. The mesh-scaled profile has one passing family. The
projected-initial profile uses the mesh-scaled evolution with a projected
initial field. It passes all four regular fixed and rigid families on a single
executable, and no ladder with it has failed. These four families form the
scope of the qualification.

On jittered meshes the projected-initial runs use the averaged-screen
executable (source `61f817a0`, binary `2b7edc30`). The fixed standing wave
reached 1.989% at $32^3$ (review job 1500), already below the 2% limit that
applies at $64^3$, with a $16^3$-to-$32^3$ error ratio of 7.11. The fixed
travelling wave reached 10.32% at $32^3$ (review job 1506), a ratio of 5.12.
If that ratio held, its $64^3$ error would land near the 2% limit. Neither
jittered fixed family has a projected-initial $64^3$ result, so neither has
a projected-initial ladder verdict. The earlier residual-correction passes
for both jittered fixed families stand, but they used a different named
profile.

## Stopped Newton chains (8 December 2026)

After the owner's decision the coordinator cancelled the chains below at
09:02:53 CET on 8 December 2026 (jobs 1497, 1498, 1499, 1505, 1483, 1501,
1502, 1503 and the dependent comparisons 1484 and 1504). Finished segments,
reviews and checkpoints were left in place in the Newton project scratch
root. The old held jobs (B01 952, 962, 995, 1137, 1143) were not touched,
nor were the C1 jobs. The $32^3$ jittered fixed periods were allowed to
finish.

| Chain | Folder (scratch root) | Jobs | Last passing segment or window | Resume checkpoint (SHA-256 prefix) | Progress |
| --- | --- | --- | --- | --- | --- |
| C02 jittered rigid travelling, $64^3$ | `c02-rigid-jitter64-averaged-period-20261207/travelling` | seed 1427, segments 1428, 1473; segment 3 (1497) cancelled | Segment 2 (job 1473), steps 40–78 | `segment002/checkpoint.bin` (`9d9b9857`) | $t=0.020358$ of $T=0.267261$ (7.6%); estimate 119.6 h native for the period |
| C02 jittered rigid standing, $64^3$ | `c02-rigid-jitter64-averaged-period-20261207/standing` | seed 1430, segments 1431, 1474; segment 3 (1498) cancelled | Segment 2 (job 1474), steps 33–64 | `segment002/checkpoint.bin` (`8657af56`) | $t=0.016704$ (6.25%); estimate 146.5 h |
| C02 jittered fixed standing, $64^3$ | `c02-jitter-fixed-chains-20261208/n64-standing` | calibration 1469, segment 1475; segment 2 (1499) cancelled | Segment 1 (job 1475), steps 2–34 | `segment001/checkpoint.bin` (`bd9d9c50`) | $t=0.008874$ (3.3%); estimate 143.2 h |
| C02 jittered fixed travelling, $64^3$ | `c02-jitter-fixed-chains-20261208/n64-travelling` | calibration 1470, segment 1476; segment 2 (1505) cancelled before it started | Segment 1 (job 1476), steps 2–39 | `segment001/checkpoint.bin` (`362702fb`) | $t=0.010179$ (3.8%); estimate 122.4 h |
| B01 deforming standing, $8^3$ | `b01-rounded-chart-window10-20261206/standing` | window 32 runs 1481, 1482 (both verified), 1483 (native finished, review cancelled); comparison 1484 cancelled | Window 31 (jobs 1454–1456) | `window31/cases/standing-{0,1,2}/runs/{1454,1455,1456}/checkpoint.bin` (`03e9ac2b`, `757b525f`, `1c9e37cb`) | 31 of 128 windows |
| B01 deforming travelling, $8^3$ | `b01-rounded-chart-window10-20261206/travelling` | window 33 runs 1501, 1502 cancelled while running, 1503 cancelled before it started; comparison 1504 cancelled | Window 32 (jobs 1477–1479) | `window32/cases/travelling-{0,1,2}/runs/{1477,1478,1479}/checkpoint.bin` (`319983a0`, `4beb2cd6`, `4a624b7a`) | 32 of 128 windows |

Each C02 segment folder records its parent checkpoint digest in
`request.json`, and each finished segment records the digest of the
checkpoint it wrote in `result.json`. The runners refuse a folder whose
`dispatch.json` names a different job. A resume therefore moves the
cancelled segment folder aside, recreates it with the same `request.json`
and submits the same role and index through the pinned launcher with the
original build and inputs. The full commands, full digests and estimates
are in the
[stopped-chain record](../../tests/reference/m2c_oblique_wave/m2c-scoped-close-20261208/stopped-chains.json).
The B01 controller resumes a wave from the parent window it names in
`parent-window.json`. For the standing wave, runs 1481 and 1482 of window
32 are verified. Run 1483 needs its review again before the window-32
comparison.

## Carried forward

These items stay open after the scoped close. The close changes none of
their thresholds.

1. **Jittered C02 families.** These are the two jittered fixed
   projected-initial $64^3$ periods and the two jittered rigid $64^3$
   periods. All four chains are stopped with verified checkpoints, listed
   above. At the measured cost each $64^3$ period needs about 120–147 h of
   native time on 16 workers. From the $16^3$–$32^3$ ratios, the jittered
   rigid standing wave is projected to land near 1.3–1.8% and the travelling
   wave near 2.1–3.3%. Amplitude damping dominates the rigid $32^3$
   travelling error (85.10% of the analytic amplitude retained).
2. **Deforming C02 families.** At $8^3$ one period needs 128 checkpointed
   windows of 256–1,024 intervals. The three-level temporal windows reached
   windows 4–6. The cost grows with the number of faces and events, so the
   registered $16^3$–$64^3$ deforming ladders are out of reach with the
   current geometry path and Newton allocation. The faster certified event
   path (8 December 2026) keeps every certified check: GCL, budgets,
   projection residual, positivity and fallbacks. Its first part cut B01
   window 1 on Newton from 1,170 s to 627 s, with identical output apart
   from the checkpoint line
   ([Newton comparison](../../tests/reference/m2c_oblique_wave/c02-event-path-speed-20261208/newton-comparison.json)).
   The second part reuses exact hull predicates during re-tessellation and
   cut local B01 window 1 from 359 s to about 147 s
   ([local evidence](../../tests/reference/m2c_oblique_wave/c02-event-path-speed-20261208/local-8cubed-hull.json)).
   The owner chose no further speedup work for now.
3. **B01 beyond the fixed and rigid pairs.** The deforming $8^3$ windows
   (standing 32–128, travelling 33–128) and the remaining fixtures: uniform
   mean field, rigid prescribed loop, coupled nonsmooth loop, rotations and
   permutations, restart pairs.
4. **Projection cost.** The screened projection takes 92–94% of each
   jittered $64^3$ step, and its iteration count roughly doubles per grid
   halving. The 8 December 2026 study tested Fourier, Schwarz, gradient
   auxiliary-space and algebraic multigrid variants. Every variant grew by
   1.8–2.2 times per doubling of N. A resolution-independent solver needs a
   research coarse space or a curl with an exact discrete gradient, which
   would change the method. The owner closed this item with the study.
   [Study](../../tests/reference/m2c_oblique_wave/c02-screen-preconditioner-study-20261208/study.json)
5. **C03.** On 8 December 2026 the owner scoped C03 to the scoped C02 and
   froze its limits and run plan ([freeze](../../benchmarks/m2/c03/FREEZE.md)).
   The campaign ran on 8–9 December and failed: sphere advection order, blast
   and vortex $64^3$ accuracy and spectrum, and rigid rest vortex positivity
   ([results](../../benchmarks/m2/c03/RESULTS.md)). Passing it needs a method
   change under a new freeze, not new limits.
6. **Stage packets.**
   - S-ORDER's labelled endpoint comparison.
   - S-PARTITION.
   - The nonconstant advective gauge on deforming meshes.
   - The strict shared-face divergence requirement.
   - Coupled flux validation on further topology paths.
   - State-dependent motion and bounded U1–U4.

   On 25 December 2026 the owner closed the gauge and the shared-face curl items with their failed
   limits on record. [What this limits](../ROADMAP.md).
7. **Strict F01: closed on 23 December 2026 (owner decision).** The four
   Cartesian strict divergence verdicts stay failed. Their $32^3$ strict jobs
   were never run. [Closure record](../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/f01-closure.json)
