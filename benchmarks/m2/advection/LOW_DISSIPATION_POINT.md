# Low-dissipation point transport

Independent replays of the two completed blended crossings separated retained Fourier amplitudes, phases and the residual potential. Each replay used the original accepted geometry and the native shared-face curl. The two replacements below each preserve the other part of the measured potential and its fitted residual. [Original crossing data](BLENDED_UPWIND_POINT.md#first-deforming-comparison)

<!-- replay: python3 tables.py blend -->

| Mean-face divergence RMS | 8³ | 16³ |
| --- | ---: | ---: |
| Evolved potential | 2.15928 | 2.19638 |
| Exact amplitudes with measured phases | 2.27528 | 2.21256 |
| Exact phases with measured amplitudes | 2.16126 | 2.19741 |
| Exact translated potential | 2.27288 | 2.21387 |

At 8³ the six measured gains were 0.933–0.964, compared with 0.990–0.995 at 16³. The amplitude replacement recovered the declining mean-face sequence. This motivates reducing the smooth stencil's upwind dissipation. [Native replays and cellwise diagnostics](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/deforming-mode-sensitivity.json) · [Raw archive](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/deforming-mode-sensitivity.tar.gz)

## Face sample and uniform bound

Use the same two corrected compact point samples $p_u,p_d$ with a downstream weight of $31/64$ on unrestricted data:

$$
p_f=p_u+\frac{31}{64}\min(\theta_u,\theta_d)(p_d-p_u).
$$

This yields a smooth upwind dissipation fraction $\sigma=1/32$, one quarter of the earlier $1/8$ blend. The uniform-grid cubic derivative terms and the geometric timestep limit remain the same. An active limiter increases the upwind contribution. [Underlying stencil](COMPACT_UPWIND_POINT.md#point-derivative-at-a-shared-face)

For uniform unrestricted data, use the symbols $R_j,I_j$ and summed Courant number $C$ from the [earlier Heun bound](BLENDED_UPWIND_POINT.md#uniform-grid-stability). With $x=\sigma\sum_j C_j R_j$ and $y$ the signed imaginary argument, $C\le 0.15$ gives

$$
x\le 0.00625,\qquad y^4\le (13C^3/\sigma)x\le 1.404x.
$$

The real nonpositive part of the Heun argument is $-x$. In the squared amplification, $2x^2\le 0.0125x$ and $(x^2+y^2)^2/4\le x^4/2+y^4/2\le 0.702001x$. These two positive terms stay below $2x$. This proves the unrestricted uniform bound at the existing timestep limit. The deformation and active limiter require numerical validation.

## Registered checks

Select `"transport": "low-dissipation-point-v1"` in the F01 driver. Use separate native controls for quadratic consistency on unequal cells, the analytic quartic decay term for both velocity directions, and boost covariance with rigid gauge transport. The Python schema control and the existing F01 numerical regressions apply to this source generation.

After the build and controls, compare the 8³ and 16³ frozen modal rates with the earlier blend on the exact seed-2026112701 fixed meshes. Expect mean decay to decrease at both resolutions. Run the four 8³–16³ fixed and deforming zero-background crossings for that seed after those rate checks. The deforming paths use the verified single-tessellation geometry. Compare the endpoints on REANA with the original stencil, including initial, geometry and timestep hashes. Each divergence RMS must decrease on the first refinement before releasing a 32³ crossing for that family. The full F01 criteria use the registered field, harmonic and divergence checks.

## Measured native controls and frozen rates

REANA verified formatting, strict Clippy, release compilation and test discovery at source `1ac1e48`. The 47 independent Rust controls and 10 Python controls passed. The quartic fixture recovered the registered one-thirty-second damping term in both flow directions. [Verified control catalogue](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/verified-controls.json) · [Build and individual test receipts](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/verified-controls.tar.gz)

The two frozen probes used the archived native initial-input hashes. At all eight sampled phases the earlier blend reproduced its prior raw tendency bytes. Mean decay averaged over phases and modes is in inverse simulation time.

<!-- replay: python3 tables.py rates -->

| Jittered mesh | Earlier blend | Low-dissipation profile | Decay reduction |
| --- | ---: | ---: | ---: |
| 8³ | 0.0455202 | 0.0117380 | 74.21% |
| 16³ | 0.0064176 | 0.0016330 | 74.55% |

The reduced decay confirms the intended effect of the new spatial stencil. The two fixed and two deforming crossings measure whether the actual evolved fields meet the first-refinement tests. [Frozen-rate results](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/frozen-rates.json) · [Arrays and workflow receipts](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/frozen-rates.tar.gz)

## Fixed and deforming physical comparisons

The independent endpoint reviewers verified the same initial data, geometry and timestep histories for the original and low-dissipation runs. Both first refinements passed all three divergence tests. The 16³ deforming case reached 2.38% field error, with mean-face divergence RMS decreasing from 2.23870 to 2.20729. [Four paired comparisons](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/paired-crossings.json) · [Raw observations and workflow records](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/paired-crossings.tar.gz)

The fixed seed-2026112701, zero-background ladder passed the registered field, harmonic and divergence gates. Its 32³ field error was 0.563%, with order 2.64 over the three levels. The largest normalized stage mean error was $1.09\times10^{-16}$. [Independent full-ladder decision](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/fixed-ladder.json) · [32³ output and separate review](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/fixed-ladder.tar.gz)

<!-- replay: python3 tables.py pilots -->

| Low-dissipation measurement | Fixed 8³ → 16³ → 32³ | Deforming 8³ → 16³ |
| --- | ---: | ---: |
| Normalized magnetic L1 | 0.21740 → 0.02714 → 0.00563 | 0.20876 → 0.02379 |
| Cell least-squares divergence RMS | 2.18657 → 1.49103 → 0.80060 | 1.47618 → 0.98167 |
| Limited-face divergence RMS | 4.85729 → 2.22810 → 1.01731 | 2.44118 → 1.41612 |
| Mean-face divergence RMS | 2.70167 → 2.19492 → 1.75404 | 2.23870 → 2.20729 |

## Full F01 release

The audited matrix keeps all 72 registered cases across 24 ladders. Six levels use the fixed and deforming pilots above. For the other 22 families, release each 8³ and 16³ case separately from the prepared inputs. A 32³ release requires both earlier endpoints to pass their case checks and all three divergence RMS values to decrease. A separate REANA reduction evaluates the full field, harmonic and divergence criteria on each complete three-level ladder. [Matrix](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/prepared-matrix.json) · [Inputs](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/prepared-matrix.tar.gz) · [Independent grid audit](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/prepared-matrix-audit.json)

## Measured first refinements

All 44 additional 8³ and 16³ workflows finished and passed their individual endpoint checks. Together with the two original pairs, the strict 8³-to-16³ divergence rule released 20 finest cases.

<!-- replay: python3 tables.py first -->

| Motion | Families | All three divergence RMS values decreased | 32³ cases held |
| --- | ---: | ---: | ---: |
| Fixed | 8 | 6 | 2 |
| Rigid comoving | 8 | 6 | 2 |
| Deforming | 8 | 8 | 0 |

The held families are fixed and rigid Cartesian meshes with zero or imposed background. The cell least-squares and arithmetic-face measurements increased from roughly $1.1$–$1.7\times10^{-14}$ at 8³ to $2.7$–$2.8\times10^{-14}$ at 16³. The limited-face divergence decreased in all four. The registered rules leave these four finest cases held. [Per-family decisions and acknowledged finest workflows](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/first-refinements.json) · [44 original results](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/coarse-matrix.json) · [Raw endpoints and receipts](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/coarse-matrix.tar.gz)

## Timing the 32³ deforming steps

A live trajectory sample at the first 32³ deforming workflow showed 78 accepted steps and time 0.145 after about 24 minutes. Use separate measurements at phases 3/8 and 7/8 to separate geometry build, input encoding and native step time. Each phase uses the original seed-2026112701 sites, the single-tessellation path and the original low-dissipation executable. Start from the analytic translated potential on that phase's centroids. The fixture reads a frozen native rate and completes one accepted half-bound step without integrating a full crossing.

Use separate REANA cases for two, four and eight declared native threads at each phase. Keep the Python numerical libraries at one thread and declare 8 GiB per job. Require identical initial and endpoint input hashes, step responses and frozen native rate hashes at a given phase. Report each individual timing and observed CPU quota so that comparisons across REANA jobs can account for differences in runtime. [Timing fixture](time_deforming_step.py)

All six timing workflows reproduced the frozen native rate bytes and both step input hashes at each phase. The accepted steps and their reported bounds also agreed across thread counts.

<!-- replay: python3 tables.py timing -->

| Phase | Native threads | Geometry (s) | Native step (s) | Total (s) | Visible CPUs |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 3/8 | 2 | 8.25 | 7.61 | 16.51 | 24 |
| 3/8 | 4 | 3.55 | 1.77 | 5.54 | 8 |
| 3/8 | 8 | 8.40 | 2.27 | 11.27 | 24 |
| 7/8 | 2 | 7.36 | 7.40 | 15.50 | 24 |
| 7/8 | 4 | 3.46 | 1.74 | 5.43 | 8 |
| 7/8 | 8 | 3.50 | 1.11 | 4.86 | 8 |

Totals include writing the next epoch. Job placement changed both geometry and native timings. The geometry timing varies by more than a factor of two even though it uses a single numerical-library thread. [Measured timings and source identities](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/deforming-step-timings.json) · [Original timing outputs and native rate bytes](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/deforming-step-timings.tar.gz)

The independent three-resolution decisions for the completed strict ladders are retained with their original endpoints. [Strict ladder results](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/ladders) · [Separate Cartesian roundoff results](CUBIC_DIVERGENCE.md#measured-32-diagnoses)

Two additional workflows repeated the two- and four-thread steps serially within a single allocation at each phase. The native step went from 7.63 to 4.16 seconds at phase 3/8 and from 3.07 to 1.73 seconds at phase 7/8. Including geometry and encoding, the total went from 16.13 to 12.86 seconds and from 7.01 to 6.00 seconds, reductions of 20% and 14%. Each pair returned identical native rate bytes, geometry hashes and accepted step responses. [Paired timing results](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/paired-deforming-step-timings.json) · [Inputs and original receipts](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/paired-deforming-step-timings.tar.gz)

### Walltime continuation for the finest deforming cases

The eight original 32³ deforming IDs appear in the first-refinement index. A timed-out crossing is eligible for one separately named four-hour workflow after REANA records a failed backend job at the original two-hour boundary and the retained trajectory ends before time 1. The continuation stages the original executable, input and resource declarations with a 14,400-second timeout. It retains the original service status, backend logs and partial trajectory together with the new specification and workflow identity. The independent reader uses the 8³ and 16³ observations from the original family and applies the registered field, mean and divergence gates to the eventual 32³ endpoint.

## First complete deforming ladder

The seed-2026112701 mesh with imposed mean field reached time 1 at all three resolutions. The independent reviewer recovered order 2.85 and normalized magnetic L1 errors of 20.876%, 2.379% and 0.400%. All three diagnostic sequences decreased at both refinements.

<!-- replay: python3 tables.py deforming -->

| Dimensional divergence RMS | 8³ | 16³ | 32³ |
| --- | ---: | ---: | ---: |
| Cell least-squares | 1.47618 | 0.98167 | 0.51504 |
| Mean face | 2.23870 | 2.20729 | 2.04871 |
| Limited face | 2.44118 | 1.41612 | 0.59394 |

The 32³ crossing took 534 accepted steps. All fixed and rigid irregular families and this deforming family have passing strict reviews. [Independent decision and workflow identities](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/ladders/fresh-a-deforming-imposed.json) · [Exact raw outputs and review receipt](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/ladders/fresh-a-deforming-imposed.tar.gz)

![Native and analytic magnetic field and the vector error on three sections of the measured 32³ moving mesh](../../../docs/images/m2c_moving/f01-low-diss-n32.png)

The sections use the original 32³ endpoint. REANA rechecked the archived field arrays and reconstructed the expected Voronoi owner of every centroid before rendering. [Measured render and source hashes](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/first-deforming-figure.json)

## Regular deforming ladders

Both Cartesian-start deforming runs completed and passed independent strict validation. At time 1 the cells are sheared and all three measured divergence sequences decrease under refinement.

<!-- replay: python3 tables.py regular -->

| Background field | Magnetic L1 order | 32³ field error |
| --- | ---: | ---: |
| zero | 2.97 | 0.286% |
| imposed | 2.97 | 0.286% |

[Zero-background result](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/ladders/regular-deforming-zero.json) · [Imposed-background result](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/ladders/regular-deforming-imposed.json)

### Original walltime outcomes and resumed work

Three original 32³ deforming workflows finished and passed independent review. The five remaining originals each had a failed backend job after 7,203 seconds and reached simulated times 0.791–0.798. The archived receipts retain their partial trajectories and original log hashes. Their public service logs mask the internal workspace path.

At 11:11 UTC on November 30, REANA reported all five separately named 32³ continuations running. Each upload reproduced the exact scientific inputs and changed only the command's two-hour timeout to four hours. The continuation index records the original and replacement UUIDs, verified input hashes, start acknowledgements and the three completed ladder decisions. [Verified continuation inventory](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/walltime-recovery/continuation-111128Z.json) · [Original failure receipts](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/walltime-recovery)

All five continuations reached time 1 in 523–534 accepted steps and passed their endpoint checks. Each independent ladder review combined the continuation's 32³ endpoint with the original 8³ and 16³ endpoints of its family, and all five ladders passed the strict field, mean and divergence gates. All eight deforming families now have passing strict reviews. [Continuation decisions](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/walltime-recovery) · [Ladder decisions](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/ladders)

## Scoped F01 qualification

On 1 December 2026 the owner recorded the separately named qualification `openmhd-f01-periodic-kinematic-low-dissipation-v1` for this profile. It covers the opt-in `low-dissipation-point-v1` transport with `single-tessellation-v1` geometry, native source `1ac1e48` and its measured executable, and the registered periodic O02 field at 8³, 16³ and 32³ on the four meshes, three motions and two mean fields: 24 families and 72 endpoints. An independent read-only review of the archived workflow identities and bytes recommended it. Before recording, every archive hash cited in the decisions was recomputed, and every number in the record was generated from those files. [Qualification record](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/f01-qualification.json)

<!-- replay: python3 tables.py qualified -->

| Motion | Strict ladders passed | Finest-three field order | 32³ normalized field L1 |
| --- | ---: | ---: | ---: |
| Fixed | 6 of 6 irregular | 2.63–2.64 | 0.559–0.563% |
| Rigid comoving | 6 of 6 irregular | 2.48–2.49 | 0.544–0.545% |
| Deforming | 8 of 8 | 2.85–2.97 | 0.286–0.400% |

The rigid comoving runs reproduced their initial discrete potential and field exactly. The largest normalized stage mean error over the 20 strict ladders was $2.54\times10^{-15}$.

The four fixed or rigid Cartesian families enter through the separate `openmhd-f01-cartesian-roundoff-v1` diagnostic. On those meshes the cell least-squares and arithmetic-mean face divergences reduce to the same centred difference, which vanishes in exact arithmetic on the registered equal-wave modes, so both estimators measure roundoff. Over the twelve endpoints their largest RMS was 0.527% of the static budget. The evolved potential outside the registered Fourier support stayed below $1.5\times10^{-15}$ of its L2 norm, and an injected compressive mode exceeded the budget at least 116 times. The limited-face divergence and the analytic unequal-wave control decreased at both refinements in all four families. [Diagnostic definition and results](CUBIC_DIVERGENCE.md#measured-32-diagnoses)

The registered strict F01 gate remains open. The four Cartesian families keep their failed strict verdicts for the two centred estimators, and their 32³ strict jobs stay held. The record also retains the failed divergence comparisons of the original transport profile, of the four earlier opt-in pilots and of the original static O02 criterion. The qualification grants no exception to strict divergence decrease outside those four families and those two estimators. It makes no claim for gas, fluid backreaction, coupled or state-dependent moving MHD, bounded domains, M2c or issue #9 as a whole.

F02 runs the same kinematic stage sequence. The owner also delimited its incremental/GCL prerequisite to this path, which moves centroid point potentials on a fresh tessellation and carries no conservative volume integral. The coupled increment and GCL design becomes a C01 prerequisite. [F02 release prerequisites](../../../tests/reference/m2c_compact_fields/7e877d8069/release-prerequisites.json)
