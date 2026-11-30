# Research handoff · 29 November 2026

Research is paused at M2c, moving three-dimensional MHD. The immediate open question is whether transporting the centroid vector potential across a deforming mesh gives the required magnetic-field accuracy and decreasing divergence under refinement. The solver source, accepted milestones and experimental profiles have separate records. [Roadmap](../ROADMAP.md) · [F01 numerical protocol](../../benchmarks/m2/advection/EVOLUTION.md)

## Where the evidence stands

| Area | Result at the pause |
| --- | --- |
| M0 and M1 | The numerical specification and the named periodic fixed/rigid 2.5D reference have scoped acceptance. [M0 review](../M0_AI_REVIEW.md) · [M1 review](../M1_FINAL_OUTPUT_ARCHIVE_REVIEW.md) |
| M2a and M2b | Static 3D Voronoi geometry and revision 2 of the static spatial operators have scoped acceptance. [M2a decision](../../tests/reference/m2a_static_geometry/acceptance.json) · [M2b decision](../../tests/reference/m2b_static_operators/acceptance.json) |
| M2c prescribed motion (M02) | Six smooth shear trajectories and 54 transient shared-face paths passed the registered periodic checks. [Measurements and scope](https://github.com/arm2arm/openmhd-rs-/blob/d179112e8b01a6cc1a6c16f4c073ed9133070351/tests/reference/m2_prescribed_motion/20261129-m02.json) |
| M2c original one-box transport (F01) | 65 of 72 crossings reached the endpoint. Of 16 independently reviewed three-resolution comparisons, five passed all checks and eleven missed the divergence requirement. All 16 passed their magnetic-field and mean-field checks. [8³ outputs](../../tests/reference/m2c_one_box_transport/bc35d81047/physical-n8.json) · [16³ outputs](../../tests/reference/m2c_one_box_transport/bc35d81047/physical-n16.json) · [32³ fixed and rigid outputs](../../tests/reference/m2c_one_box_transport/bc35d81047/20261129-checkpoint/n32-fixed-and-comoving.json) · [Individual refinement decisions](../../tests/reference/m2c_one_box_transport/bc35d81047/ladders) |
| M2c wave initialization (C02) | The independent comparisons passed at 16³ and 32³. At 64³ both native initializations finished. Their two independent comparisons were created and were still unstarted at pause. The standing and travelling native UUIDs are `4482f2f2-6021-44c9-8bbd-4f1518f601df` and `82c54513-374d-4170-b66d-48ea0bd85a52`. [Native output hashes and staged review identities](../../tests/reference/m2c_oblique_wave/20261129-native-n64-pause.json) · [Wave and motion research branch](https://github.com/arm2arm/openmhd-rs-/pull/64) |
| M3 parallel reference | The global-timestep single-node MPI/Rayon comparisons and the separate MPI/OpenMP gravity-kernel measurements are recorded. Distributed tessellation, inter-node scaling and local timesteps remain open. [Parallel results](../M3_SINGLE_NODE_EXTENSION.md) · [Sparse halo results](../M3_SPARSE_HALOS.md) |

## Transport pilot and geometry timings

At 16³ on the original deforming jittered mesh, the normalized magnetic-field error was 0.22955. The transported-potential term contributed 0.21844 in the same norm and the spatial curl term contributed 0.01989. These are norms of vector terms. The measured field and signed error are visible in the retained three-dimensional comparison. [Error decomposition](../../benchmarks/m2/advection/EVOLUTION.md#isolating-spatial-curl-and-potential-transport) · [3D figure](../images/m2c_moving/f01-deforming-n16.png)

The opt-in compact-donor pilot passed its release build, 36 native regressions, six driver tests and three tests of the comparison rules. Two fixed-mesh crossings finished before the running-workflow inventory. Their native reports contain the following measurements for jitter seed 2026112701 and zero background field. Each pair of numbers gives 8³ followed by 16³. [Build and binary](../../tests/reference/m2c_compact_donor/8c145121d0/build-index.json) · [45 test results](../../tests/reference/m2c_compact_donor/8c145121d0/controls.json) · [Two native crossings and raw arrays](../../tests/reference/m2c_compact_donor/8c145121d0/two-fixed-crossings.json)

| Native measurement | Original donor, 8³ → 16³ | Compact donor, 8³ → 16³ |
| --- | ---: | ---: |
| Normalized magnetic-field L1 | 0.80508 → 0.23352 | 0.53145 → 0.12227 |
| Reduced-potential L1 | 0.59755 → 0.17099 | 0.34315 → 0.08762 |
| Limited-face divergence RMS | 1.14565 → 1.71942 | 2.94810 → 1.94188 |
| Mean-face divergence RMS | 0.70248 → 1.73547 | 1.62552 → 2.03913 |
| Cell least-squares divergence RMS | 0.55883 → 1.17796 | 1.29442 → 1.38272 |

The compact donor improved both field errors at each resolution. Its mean-face and cell least-squares divergence RMS increased at the first refinement. The registered pilot requires all three divergence measures to decrease. The independent paired review and the two other pilot crossings are deferred. The available measurements give no basis for expanding the compact-donor campaign. [Prospective criteria](../../benchmarks/m2/advection/COMPACT_DONOR.md)

Reusing the first Voronoi diagram when computing polygon covariances produced byte-identical native geometry inputs at each of six measured epochs. The median epoch speedups ranged from 1.44× to 1.76× across 8³, 16³ and 32³. At 32³ the measured pairs were 6.07 s → 3.50 s and 13.65 s → 9.45 s. These timings cover geometry construction for one epoch. Whole-crossing runtime for this optimization is unmeasured. [Three controls, six timings and raw records](../../tests/reference/m2c_compact_donor/8c145121d0/geometry-ridges.json)

The one-box driver now exposes the option used in those timings. Two complete 8³ deforming replays matched every original epoch and native endpoint hash. [Two-crossing verification](../../benchmarks/m2/advection/EVOLUTION.md#reusing-the-tessellation-at-each-epoch)

## Work running at the pause

The authenticated REANA inventory at **11:59 UTC** identified eight running workflows. All eight were original 32³ F01 deforming crossings, one for each of four meshes and two mean fields. Ten local launchers were retired. Subsequent collection used read-only requests against the recorded original UUIDs. Each of these crossings was launched with two CPU threads, 8 GiB and a 7,200-second command timeout. An unfinished trajectory gives the time reached and provides no final error or convergence verdict. [Frozen workflow inventory](../../tests/reference/m2c_one_box_transport/bc35d81047/20261129-checkpoint/inventory.json)

## Outcomes of the eight running workflows

REANA recorded the final terminal time at **13:03:02 UTC**. One workflow finished the full crossing and passed its individual checks. REANA marked seven workflows failed. The original campaign now has 65 complete endpoints from 72 cases. [Terminal states, artifact hashes and raw archives](../../tests/reference/m2c_one_box_transport/bc35d81047/20261129-checkpoint/n32-deforming.json)

| 32³ mesh | Mean field | REANA outcome | Steps recorded | Last simulated time (target 1) | Normalized magnetic-field L1 |
| --- | --- | --- | ---: | ---: | ---: |
| regular | zero | failed | 328 | 0.72798 | — |
| regular | imposed | failed | 327 | 0.72576 | — |
| original | zero | failed | 310 | 0.58464 | — |
| original | imposed | failed | 311 | 0.58658 | — |
| fresh-a | zero | failed | 307 | 0.57270 | — |
| fresh-a | imposed | failed | 311 | 0.58029 | — |
| fresh-b | zero | failed | 315 | 0.59229 | — |
| fresh-b | imposed | finished | 527 | 1.00000 | 0.04017 |

The per-case step counts and last simulated times come directly from the complete lines of each original trajectory journal. Missing endpoints have no final magnetic-field error. The F01 refinement and full coupled M2c gates remain open.

All seven failed backend jobs ran for 7,203–7,206 seconds against a 7,200-second command limit. REANA supplied failed statuses and job timestamps without a numeric process exit code. At the 13:03 UTC server check, the project had zero running workflows. The 14 pending, one queued and 25 created workflows had the same UUIDs and states as at the pause. [Final server inventory and backend timing receipts](../../tests/reference/m2c_one_box_transport/bc35d81047/20261129-checkpoint/closeout.json)

## Final comparison of the saved deforming-mesh outputs

The independent REANA reviewer read the original 8³, 16³ and 32³ endpoints for jitter seed 2026112702 with an imposed mean field. The normalized magnetic-field L1 error decreased at order 2.16, and the mean field passed at all three resolutions. Each registered divergence operator increased from 8³ to 16³. The mean-face divergence increased again at 32³. The comparison therefore failed the requirement that each divergence RMS decrease at both refinements. [Full decision and original workflow identities](../../tests/reference/m2c_one_box_transport/bc35d81047/ladders/fresh-b-deforming-imposed.json) · [Raw reviewer outputs and receipts](../../tests/reference/m2c_one_box_transport/bc35d81047/ladders/fresh-b-deforming-imposed.tar.gz)

| Resolution | Relative magnetic-field L1 | Mean-face divergence RMS | Limited-face divergence RMS | Cell least-squares divergence RMS |
| --- | ---: | ---: | ---: | ---: |
| 8³ | 0.79749 | 0.65892 | 0.79635 | 0.41288 |
| 16³ | 0.23045 | 1.77306 | 1.16275 | 0.79989 |
| 32³ | 0.04017 | 1.99922 | 0.57811 | 0.50211 |

At 21:35 UTC, REANA showed zero running OpenMHD workflows. The 14 pending, one queued and 25 created workflows matched the earlier inventory by UUID, name and state. [Evening REANA inventory](../../tests/reference/m2c_one_box_transport/bc35d81047/20261129-checkpoint/evening-inventory.json)

## Next session

1. Investigate the divergence increase on the three saved resolutions before expanding the F01 campaign. Seven of the 24 planned three-resolution comparisons lack a complete 32³ trajectory. Reconcile the geometry cost and the two-hour command limit before retrying those seven cases. One rigid-motion comparison, fresh-a with an imposed field, has all three endpoints and an existing pending review.
2. The independent compact-donor comparisons confirm that mean-face and cell least-squares divergence increased on refinement. The quadratic face pilot recovered the manufactured quadratic derivative and lowered the fixed-mesh potential and field errors at both resolutions. All three divergence RMS measures increased from 8³ to 16³. Both transport pilots failed their fixed refinement gates. Compare the retained fields and reference projections when investigating the coarse-resolution transport error. [Compact comparison](../../benchmarks/m2/advection/COMPACT_DONOR.md#fixed-mesh-comparison) · [Quadratic face comparison](../../benchmarks/m2/advection/QUADRATIC_FACE_TRANSPORT.md#measured-fixed-mesh-result)
3. Two 64³ wave comparison workspaces have partially uploaded inputs. Check them against their existing staged hashes and UUIDs when resuming. Full F02, C01 and coupled C02 crossings depend on the F01 gate. The full moving-MHD merger remains open. [Transport research](https://github.com/arm2arm/openmhd-rs-/pull/63) · [Wave and motion research](https://github.com/arm2arm/openmhd-rs-/pull/64) · [F02 preparation](https://github.com/arm2arm/openmhd-rs-/pull/65)

The subsequent Fourier audit measured the strongest transport loss at the coarsest resolution. The compact upwind point candidate reduced the 16³ relative field error to 0.06760 and passed two divergence trends on the first refinement. The increase in mean-face divergence is the remaining failure on this fixed pair. It appears in the six fitted modes alone. The same diagnostic on the discrete curl of the exact translated potential decreases from 2.74219 to 2.19931. [Current pilot and figure](../../benchmarks/m2/advection/COMPACT_UPWIND_POINT.md#measured-fixed-pair) · [Mean-face replay](../../benchmarks/m2/advection/COMPACT_UPWIND_POINT.md#mean-face-divergence-replay)
