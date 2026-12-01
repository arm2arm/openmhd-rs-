# F01 · Prescribed-flow evolution

The Rust solver advances the periodic O02 vector potential for one unit of time under the constant physical velocity $(1,1/2,-1/4)$. The initial condition, harmonic background and sampling convention are in the [analytic reference](README.md). The prescribed advective gauge has $\phi=0$ and the reference frame is the physical flow. Each step accumulates the separate spatially uniform $K$ increment. Gas pressure, velocity and density have no dynamical degrees of freedom in F01.

## Numerical update

At a stage, let $b_i=\dot c_i-v$, with $c_i$ the actual volume centroid. For each component of $a$, the shared production S6 operator reconstructs the upwind potential on each face using the quadratic fit's gradient and its smooth-extrema limiter. It contracts the face least-squares gradient with $b_i$ and adds $(v-V_{\rm ref})\times B_0$. Heun evaluates these rates at the old geometry and again on the predicted endpoint values with the new geometry. The accepted point values supply the periodic shared-face Stokes curl. Its output is the volume-average magnetic field. Both the predictor and accepted fields enter the measured maximum mean error.

The transport time limit comes from the absolute derivative coefficients, including the first sample's baseline contribution, with the production factor 0.3. A steady chart uses equal steps bounded by 0.95 of that limit and lands exactly at time 1. For deformation the next proposal uses 0.90 of the last bound. The driver checks both endpoint bounds before advancing and can return a smaller bound with the old state intact. The saved trajectory includes the times, actual native responses, geometry hashes, and every rejected proposal.

## Geometries and measurements

The [machine-readable campaign](campaign.json) defines 72 physical configurations. They cross three resolutions (8³, 16³, 32³), both registered means, and three motions on each of the four original O02 families. The three noncubic families use SHA-256 jitter seeds 20261122, 2026112701 and 2026112702. The other family is Cartesian. The previous static curl study also measured three separate mix64 jitter families.

- On the fixed mesh, all three components transport across stationary cells.
- Rigid comoving cells have constant relative polygon metrics, including when their lifted centroids cross the unit-box boundaries. The driver evolves in the translating chart and reports the final lifted centroids, reduced potential, harmonic offset, and initial and final discrete magnetic fields.
- For deformation the generator speeds are the registered M02 periodic shears $0.05(\sin(2\pi y_0),\sin(2\pi z_0),\sin(2\pi x_0))$, held on the original generators. Every proposed endpoint has a fresh tessellation. The centroid velocities use the affine normal face speed and the polygon covariance term from equations S3–S4. The maximum difference between the centroid and generator velocities is recorded.

For the deformed clouds the initial covering radius is at most $0.65\sqrt{3}/N$. At time $t$ the upper and lower distance factors of the generator map are $1\pm0.1\pi t$. Thus every incident neighbour at time 1 originated within $4.32/N$ of the owner. An original coordinate index separation of five costs at least $4.7/N$ before the shear, including the original jitter. Four periodic ghost layers cover the candidate neighbour set. The archived generators stay in their original owner's lifted chart throughout the calculation.

The stored measurements include normalized vector magnetic L1, dimensional L1, centroid potential L1, the dimensional RMS of all three divergence estimators, the harmonic offset and mean drift at both Heun stages. The initial and final signed means are also summed independently with compensated arithmetic. Rigid cases compare the evolved discrete values to their own initial discrete values. The cell-average reference is evaluated on the final actual geometry, after the native endpoint has been written.

The [registered gates](../../../docs/galaxy/MESH_3D_SPEC.md) require fixed and deforming L1 order of at least 1.8 over the three levels, finest normalized error at most 0.1, rigid discrete A and B drift at most $10^{-10}$, and normalized mean drift at most $10^{-9}$. The dimensional divergence RMS is checked for strict decrease at both refinements for each independent operator. The reducer retains the three individual verdicts. Original numerical failures, including roundoff-scale observations, remain in the result. Each physical case declares two CPU threads, 8 GiB and two hours on REANA.

The native driver accepts **steady**, **end TIME**, and **finish** over standard input. For each **end** request it reads the next complete metric and centroid-rate epoch from **epoch.bin**. [Evolution code](../../../crates/mhd-vector-pot/src/moving3/kinematic.rs) · [REANA driver](../../../reana/m2c_one_box.py)

The REANA build of revision `c3ff2b0` passed formatting, strict Clippy, locked release compilation and test discovery with Rust 1.85.1. Its 862,712-byte Linux x86-64 executable is available with the original workflow records. The build used 224 files from the committed source. The index gives all four command returns and log hashes, the compressed and uncompressed executable hashes, and the build workflow ID. [Build index](../../../tests/reference/m2c_one_box_transport/c3ff2b0b26/build-index.json) · [Executable and original build records](../../../tests/reference/m2c_one_box_transport/c3ff2b0b26/one-box-build.tar.gz)

All 33 native regression tests passed, each in its own REANA workflow. An independent reader checked the selected test, process exit and Rust harness summary against the original output. Three tests printed diagnostics on the harness status line, which the original reader marked incomplete. Two tests used the byte-identical inputs of their unstarted originals in replacement workflows. The archive retains those records and the three tests of the reader. [Native test results](../../../tests/reference/m2c_one_box_transport/c3ff2b0b26/native-regressions.json) · [Original outputs and reviewer records](../../../tests/reference/m2c_one_box_transport/c3ff2b0b26/native-regressions.tar.gz)

The [three-resolution reducer](reduce_evolution.py) reads `n8`, `n16` and `n32` from a single motion, mesh and background. Each directory holds its original terminal and service records and the four case outputs. It recomputes the errors from the per-cell arrays, checks the complete step history and reports strict decrease for each divergence operator separately. The [Fourier calibration](../../../reana/m2c_one_box_reference_check.py) compares the production integration against independently bounded component values for both Voronoi shapes at four times.

## Prepare the one-box workflows

From the repository root, stage the Fourier and compact-field inputs in separate new directories.

~~~sh
python3 scripts/prepare_m2c_transport.py F01 results/f01-one-box-inputs
python3 scripts/prepare_m2c_transport.py F02 results/f02-one-box-inputs
~~~

F01 yields 72 REANA workflows and F02 yields 144. To prepare a single case, add `--case f01-deforming-fresh-b-imposed-n32` or `--case f02-deforming-fresh-b-tube-z-n32` to the corresponding command. Each case has its own `reana.yaml`, named selection, input digests, and build and import workflow identities. The preparer reads the measured Linux executable and Python driver bytes from the repository's reference archives. Within a batch, immutable inputs shared by multiple cases are hard-linked. [Preparer](../../../scripts/prepare_m2c_transport.py) · [Driver source and controls](../../../tests/reference/m2c_compact_fields/3b5f79f30a/index.json)

The commands write inputs on disk. Release F01 for physical execution after its moving-target design, static operators and M02 geometric-conservation and event-exchange checks pass. F02 also requires passing F01 transport and the accepted incremental/GCL design. Each ready crossing runs as a separate workflow. [Registered dependencies and numerical gates](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies)

On 1 December 2026 the owner recorded a scoped F01 qualification of `low-dissipation-point-v1` and delimited the F02 incremental/GCL prerequisite to this kinematic path. Neither prerequisite now blocks the physical release of F02. [F01 qualification](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/f01-qualification.json) · [F02 release prerequisites](../../../tests/reference/m2c_compact_fields/7e877d8069/release-prerequisites.json)

### Measured workflow preparation

Eight independent REANA tests passed for the preparer at `9d76c81669`. Two further REANA jobs ran the public commands above. They prepared 24 Fourier and 48 compact-field resolution ladders, each with 8³, 16³ and 32³ cells. Running the same commands in the local checkout reproduced both plan files and all 3,168 per-case files byte for byte. The two jobs ended after input preparation. [Test results and workflow IDs](../../../tests/reference/m2c_transport_preparation/9d76c81669/index.json)

| Campaign | Prepared cases | REANA plan | Input files from REANA |
| --- | ---: | --- | --- |
| Fourier field (F01) | 72 | [Case names and hashes](../../../tests/reference/m2c_transport_preparation/9d76c81669/f01-plan.json) | [Fourier inputs](../../../tests/reference/m2c_transport_preparation/9d76c81669/f01-inputs.tar.gz) |
| Compact sphere and tubes (F02) | 144 | [Case names and hashes](../../../tests/reference/m2c_transport_preparation/9d76c81669/f02-plan.json) | [Compact-field inputs](../../../tests/reference/m2c_transport_preparation/9d76c81669/f02-inputs.tar.gz) |

Each input archive stores the common executable, driver modules, campaign and REANA specification under `shared/`. Each case directory supplies its own `selection.json` and `payload.json`. The preparation commands expand these into complete case directories. [Workflow receipts](../../../tests/reference/m2c_transport_preparation/9d76c81669/preparation-workflows.tar.gz)

## Release of the 72 physical crossings

REANA acknowledged all 72 workflows on 2026-11-29 after M02 passed its six shear trajectories and 54 periodic transient-face comparisons. Each workflow received eight verified input files, including the original native executable from `c3ff2b0` and the Fourier driver from `bc35d81`. Its five Python controls passed on REANA. The release archive contains each workflow ID, its exact input bytes and its start receipt. The 24 independent three-resolution comparisons determine the physical verdicts. [Workflow list and verified inputs](../../../tests/reference/m2c_one_box_transport/bc35d81047/physical-release.json) · [M02 prerequisite](https://github.com/arm2arm/openmhd-rs-/blob/d179112e8b01a6cc1a6c16f4c073ed9133070351/tests/reference/m2_prescribed_motion/20261129-m02.json)

## Measured full-crossing fields

All 24 original 8³ runs reached time 1 and passed their per-run checks. On the seed-20261122 deforming mesh with zero background field, 121 Heun steps gave a volume-weighted magnetic error of 0.7961 times the analytic fluctuation amplitude. The colours show the final cell averages on three planes through the periodic Voronoi diagram. All 512 reconstructed cells contain their native volume centroids. Both field panels use the same magnetic scale. [All coarse-grid endpoints and original arrays](../../../tests/reference/m2c_one_box_transport/bc35d81047/physical-n8.json) · [Rendering and native workflow receipts](../../../tests/reference/m2c_one_box_transport/bc35d81047/physical-n8-figure.json)

![Three sections of the deformed 3D mesh comparing native and analytic magnetic fields with their vector error](../../../docs/images/m2c_moving/f01-deforming-n8.png)

All 24 medium-grid cases also reached time 1 and passed their per-run checks. For the same deforming mesh seed the error fell to 0.2296 on 4,096 cells, after 246 accepted steps. In each figure the native and analytic fields share a scale. The error panel in the 16³ figure spans 0–4 magnetic code units, compared with 0–10 at 8³. [16³ field sections](../../../docs/images/m2c_moving/f01-deforming-n16.png) · [Medium-grid reports and original arrays](../../../tests/reference/m2c_one_box_transport/bc35d81047/physical-n16.json) · [Rendering workflow](../../../tests/reference/m2c_one_box_transport/bc35d81047/physical-n16-figure.json)

The convergence decision uses the 8³, 16³ and 32³ endpoints. The independent fixed-mesh comparison with jitter seed 2026112701 and zero background measured relative field errors of 0.80508, 0.23352 and 0.03999, giving order 2.166. Its limited-face divergence RMS went from 1.146 to 1.719 to 0.982. All three divergence operators missed strict decrease on this mesh. On the Cartesian fixed-mesh run the field order was 2.288, while the least-squares and arithmetic-face divergence RMS stayed between 4.9 × 10⁻¹⁵ and 9.2 × 10⁻¹⁴. The seed-20261122 rigid comoving run passed the field, mean and all three divergence checks. F01 remains open under its registered criteria. [Fixed jittered ladder](../../../tests/reference/m2c_one_box_transport/bc35d81047/ladders/fresh-a-fixed-zero.json) · [Fixed Cartesian ladder](../../../tests/reference/m2c_one_box_transport/bc35d81047/ladders/regular-fixed-zero.json) · [Rigid jittered ladder](../../../tests/reference/m2c_one_box_transport/bc35d81047/ladders/original-comoving-zero.json)

The independent cubic audit identifies the Fourier cancellation in all four fixed and rigid ladders. Its two centered divergence estimates over the twelve endpoints used at most 0.527% of the prior static roundoff budget. The limited-face divergence fell on both refinements in every ladder. [Cubic cancellation and resolved controls](CUBIC_DIVERGENCE.md)

## Why the divergence comparison fails

The fixed jittered case (seed 2026112701, zero background) has a smaller limited-face divergence at 8³ than at 16³ even though the magnetic error is much larger at 8³. A separate REANA calculation applied the same face diagnostic to the evolved field and to the analytic magnetic cell averages on the identical native mesh. It reconstructed the free-intercept, area-weighted gradients with a singular-value decomposition, then limited each magnetic component against its neighbours. The replay reproduced the native per-cell diagnostic and verified the geometry bytes used by the solver. [Diagnostic implementation](divergence_attribution.py) · [Steady-mesh control workflows](../../../tests/reference/m2c_one_box_transport/bc35d81047/diagnostics/controls-32dca25248.json)

| Fixed jittered mesh | RMS on evolved field | RMS on analytic cell averages | RMS of their cellwise difference |
| --- | ---: | ---: | ---: |
| [8³](../../../tests/reference/m2c_one_box_transport/bc35d81047/diagnostics/n8-fresh-a-fixed-zero.json) | 1.14565 | 6.26506 | 5.46091 |
| [16³](../../../tests/reference/m2c_one_box_transport/bc35d81047/diagnostics/n16-fresh-a-fixed-zero.json) | 1.71942 | 1.44964 | 1.42028 |
| [32³](../../../tests/reference/m2c_one_box_transport/bc35d81047/diagnostics/n32-fresh-a-fixed-zero.json) | 0.98190 | 0.33007 | 0.89502 |

The small native RMS at 8³ coincides with the largest field error and the largest discrepancy from the diagnostic applied to the analytic data. Both discrepancies become smaller under refinement. The 8³–16³ increase in the native RMS is physically resolved and exceeds roundoff by many orders of magnitude. The rightmost column takes the difference after applying the nonlinear limiter to each field. It serves to diagnose the failed gate. The F01 decision still uses the original dimensional RMS.

On the initially Cartesian deforming mesh, the corresponding native RMS rose from 0.79825 to 0.89592 while the analytic-field RMS fell from 3.13160 to 0.94876. The two replays verified the SHA-256 of the accepted final native geometry, including its polygon covariance and centroid velocities. [8³ moving comparison](../../../tests/reference/m2c_one_box_transport/bc35d81047/diagnostics/n8-regular-deforming-zero.json) · [16³ moving comparison](../../../tests/reference/m2c_one_box_transport/bc35d81047/diagnostics/n16-regular-deforming-zero.json)

## Isolating spatial curl and potential transport

Let $C_g$ denote the released shared-face curl on the actual final geometry. For zero harmonic mean, $a_h$ is the transported centroid potential, $a_*$ is the translated analytic point potential at those centroids and $\bar B_*$ is the analytic cell average. Linearity gives

$$
B_h-\bar B_* = C_g(a_h-a_*) + \bigl(C_g(a_*)-\bar B_*\bigr).
$$

Three operator evaluations used the exact Rust executable from each original crossing. They took the magnetic field computed by the executable before its first step. A zero-velocity step exposed those values through its existing output interface. The observed potentials and magnetic fields stayed constant during that step. The replay of $C_g(a_h)$ reproduced every component of the original evolved field. A separate application to $a_h-a_*$ checked vector superposition cell by cell. [Operator comparison](curl_error_split.py) · [Independent controls](../../../tests/reference/m2c_one_box_transport/bc35d81047/transport-error/controls.json)

| Mesh and motion | Cells | Total relative $L_1$ | Spatial curl term | Transported-potential term | Field projection gain |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Original jitter, deforming](../../../tests/reference/m2c_one_box_transport/bc35d81047/transport-error/n8-original-deforming-zero.json) | 8³ | 0.79606 | 0.15825 | 0.65696 | 0.21079 |
| [Original jitter, deforming](../../../tests/reference/m2c_one_box_transport/bc35d81047/transport-error/n16-original-deforming-zero.json) | 16³ | 0.22955 | 0.01989 | 0.21844 | 0.78233 |
| [Original jitter, rigid comoving](../../../tests/reference/m2c_one_box_transport/bc35d81047/transport-error/n16-original-comoving-zero.json) | 16³ | 0.02417 | 0.02417 | $2.3\times10^{-16}$ | 0.98688 |
| [Jitter seed 2026112701, fixed](../../../tests/reference/m2c_one_box_transport/bc35d81047/transport-error/n16-fresh-a-fixed-zero.json) | 16³ | 0.23352 | 0.02418 | 0.22052 | 0.77718 |

All three error columns use the same volume-weighted analytic-field amplitude. The two component norms can reinforce or cancel as vectors. The gain is $\langle B_h,\bar B_*\rangle_V/\langle\bar B_*,\bar B_*\rangle_V$. On the 16³ original deforming mesh the transported-potential term is about eleven times the spatial-curl term. This localizes the largest measured error to the evolved centroid potential and gives a direct test for a prospective transport improvement. The rigid comoving control reproduces the spatial-curl error by itself.

On the 32³ fixed jittered mesh the measured total error was 0.03999. The spatial curl contributed 0.00547 in the same norm and transport contributed 0.03891. The gain recovered to 0.96747. The matched 32³ comoving control had a transported-potential term of $4.69\times10^{-16}$. [Fixed mesh REANA measurements](../../../tests/reference/m2c_one_box_transport/bc35d81047/transport-error/n32-fresh-a-fixed-zero.json) · [Comoving control](../../../tests/reference/m2c_one_box_transport/bc35d81047/transport-error/n32-original-comoving-zero.json)

A separate kinematic pilot evaluates a curvature-corrected slope on each cell's face neighbours. It compares the same fixed, deforming and rigid crossings against these original measurements. [Numerical definition and prospective pilot criteria](COMPACT_DONOR.md)

A second pilot evaluates the donor's quadratic at each face centroid and removes the receiver's curvature from the face fit. [Operator and registered comparison](QUADRATIC_FACE_TRANSPORT.md)

The fitted Fourier modes isolate strong attenuation at the coarse resolution. A separate compact upwind point derivative uses that diagnosis to target the face stencil. [Endpoint audit, derivation and pilot](COMPACT_UPWIND_POINT.md)

A blended point derivative reduces the upwind dissipation on smooth data. Its uniform-grid bound explains the dissipative fraction and its frozen-rate probes measure the response on the registered jittered geometries. [Blended transport and pilot](BLENDED_UPWIND_POINT.md)

Restoring the coarse Fourier amplitudes recovers the decreasing mean-face divergence on the deforming pair. The low-dissipation profile tests that explanation with a separate uniform-grid bound and physical crossings. [Amplitude replay and prospective tests](LOW_DISSIPATION_POINT.md)

## Reusing the tessellation at each epoch

The driver accepts `"geometry": "single-tessellation-v1"` to compute face covariances from the same periodic Voronoi diagram used to build the operator mesh. The original driver builds a second diagram for those covariances. The final analytic cell integrals still rebuild the geometry through the reference path. The existing six timed epoch comparisons recovered the same native input bytes and canonical face keys. [Geometry receipts](../../../tests/reference/m2c_compact_donor/8c145121d0/geometry-ridges.json)

The full-crossing check replays the original 8³ deforming cases for the seed-20261122 zero-field mesh and the initially Cartesian imposed-field mesh. Each replay uses the original compiled solver, two CPU threads and 8 GiB. Compare the new initial input and every accepted or retried epoch hash, the complete timestep journal and the native endpoint bytes against its saved original. Each geometry must preserve every observed field and diagnostic. These replays establish geometry equivalence at the tested sizes. The registered transport convergence decision uses the existing physical thresholds.

Both REANA replays reached time 1. The 121-step jittered run and the 112-step initially Cartesian run reproduced the saved native-output hash, complete timestep journal and per-cell observation archive byte for byte. All four geometry controls passed. The receipts preserve the two original workspace creations and their same-UUID starts after the client's name-length check stopped submission. [Replay decisions](../../../tests/reference/m2c_one_box_transport/single-tessellation-v1/crossing-replays.json) · [Full outputs and execution receipts](../../../tests/reference/m2c_one_box_transport/single-tessellation-v1/crossing-replays.tar.gz)
