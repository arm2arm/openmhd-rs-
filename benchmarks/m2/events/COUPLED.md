# Coupled S20 trial on a frozen periodic trajectory

`PeriodicMhd3::event_branch` builds a private trajectory from the full accepted MHD state. It retains the initial conservation scales, auxiliary origin, gauge offset, owner IDs and velocities. The branch follows a dyadic clock and includes each compulsory interior stage. A failed step leaves the branch at the previous knot. The smooth solver continues to require its existing proof of unchanged topology.

Every generator coordinate at a stage comes from the original macro lift, using a rounded velocity–elapsed-time product followed by a rounded addition. Periodic wrapping must reproduce that lift exactly when the returned binary64 primary coordinate and its integer winding are interpreted as dyadic numbers. An unrepresentable recenter, winding overflow, or change to the initial cloud rejects the trial.

The Euler stage, screened potential increments, Heun update and primitive recovery use the same numerical operators as the smooth solver. At a face birth or death, both stages use the union of canonical face keys, including the relative image. A missing endpoint contributes zero sampled area and zero sampled physical rate. The two real owners still contribute their material states to the swept-volume correction. The corrector integrates the line through the two physical rates over the complete clock interval. How much of that interval falls inside the certified lifetime is a separate measured error.

## Reproducing a branch

Pass `--branch LEVEL STEPS witness` before the usual arguments to `m2c-event-initial`. `STEPS` is a positive prefix length or `full`. The `uniform` control uses the same uniform level without inserting the witness. Each invocation starts from the [same integrated initial state](INITIAL.md). The clock selector checks the actual materialized cloud against both owners of the D–E face. The numerical Riemann stages then report whether that face is actually present.

After the initial cell table, the executable writes:

- `BRANCH` and `REJECTED_CLOCK` for the candidate's chosen tick, root brackets, branch length and rejected clock samples.
- `INTERVAL` for the exact tick endpoints, old and new geometry epochs, rounded elapsed and absolute times, numerical duration and trapezoid weight.
- `STAGE` for the actual predictor and corrector solve residual, GCL residual, positivity extrema, mean field, auxiliary origin and gauge offset.
- `CELL` for each persistent owner, its endpoint generator, winding, centroid offset and volume. Both stage states include conserved gas components, potential, cleaning scalar and recovered field. Each includes its finite-volume induction target and three magnetic-energy transfers.
- `FACE` for each canonical owner/image key. It retains both areas, both raw swept volumes and corrections, old and predictor physical rates, both GCL exchanges and the actual predictor and final corrected exchanges.
- `COVERAGE` for the last advanced tick, count of physical D–E stage samples, samples at the selected witness, and whether the full branch finished.

The first physical run advances one interval of the shortest-lifetime case. It requires the exact 69-cell initial state and its checked output, then a passing new build and each independently executed regression. A second calibration extends through the first compulsory witness when feasible. A prefix has no full-macro convergence verdict. Adoption requires all prescribed resolutions, the independent birth/death and flux references, fixed-scale interbranch comparisons, and the other [M2c gates](../../../docs/ROADMAP.md).

The [independent replay](review_coupled_branch.py) checks the original initial-state bytes and reconstructs both updates from the signed face contributions. It compares the reported cloud to the rounded macro trajectory, checks the two contact roots against the exact circumsphere, and measures the D–E triangle against all 69 generators. The replay checks volumes, finite-volume induction targets, gas conservation, mean field, pressure and magnetic-energy changes at both stages. [Sensitivity controls](check_coupled_branch_sensitivity.py) edit one word or count in the first actual interval and require the corresponding check to reject it.

The optional `contact-refined` branch uses the [contact-local time grid](EXCHANGE.md#contact-local-time-refinement). Every inserted knot advances the gas, vector potential and face exchanges with the same predictor and corrector as an ordinary knot. Its branch header carries clock mode 2. Uniform and single-witness runs retain modes 0 and 1.

## Comparing consecutive refinement levels

The [branch comparison](compare_coupled_branches.py) reads the original native streams and their separate positive reviews. The branches must start from identical initial-state bytes, use adjacent refinement levels on the same prescribed path and finish at the same clock tick. Each fine time bin must lie inside its coarse time bin. The reducer compares every canonical face, keeping separate images of an owner pair. A face missing from one bin has zero sampled rate there.

For each gas and induction component, the reducer integrates the line through the old and predictor rates. It integrates its absolute value through any zero crossing. Both integrals are weighted by the actual Heun step. Their exact-tag counterparts and a bound on the clock-rounding contribution are reported separately. Differences enter the sum in magnitude for each face and bin. The geometric conservation correction has its own comparison, apportioned by interval duration. All normalizations use the original unit-box scales.

At the common endpoint the reducer compares the five extensive gas components and the three components and magnitude of the cell-average magnetic field. It retains the volume-weighted field norm and the largest cell error. Rational zero-crossing integrals are accumulated using outward bounds on a fixed 160-bit fractional grid. The registered pair threshold is `1e-4`, including the clock bound for physical exchange. The D–E coverage record gives the fraction of the certified lifetime spanned by distinct interior knots and the largest unsampled gap. A matched prefix is a calibration. The full three-level decision also requires both comparisons, actual event exposure against the independent references, and the other coupled gates. [Refinement and acceptance criteria](../../../docs/galaxy/CERTIFIED_LINEAR_PATH_EVENT_SPEC.md#7-acceptance-independent-exchange-references-and-transactions) · [Analytic comparison controls](test_coupled_refinement.py)

## Inspecting a rejected clock stage

The S20 driver accepts `--inspect-tick TICK` followed by the original material words, macrostep duration and motion catalog. It reconstructs the endpoint from the original accepted generators. The output records each generator position and winding, then every canonical face with its periodic image, area, normal, centroid offset, covariance and ordered vertices. Floating-point values use their exact binary64 words. Each `CHECK` row records a completed operator construction. A rejection identifies the operator and tick in stderr. The inspection keeps the initial gas state fixed.

The [stage-moment diagnostic](review_event_stage.py) checks the rounded cloud against the original material words and independently clips the D–E triangle against all 69 owners. For its three exact vertices $p_j$ and their mean $c$, the surface-average covariance is $\sum_j (p_j-c)(p_j-c)^T/12$. The diagnostic measures the largest component error relative to the largest exact component and applies the production tangency, symmetry and positive-semidefiniteness checks to each stored face tensor. A separate `--archived-contact` mode reconstructs the earlier single-triangle moment calculation from its exported left-owner vertices and area. The two modes record separate schemas so a reconstructed tensor can be compared with a directly exported one at a shared clock tick. [Rational controls](test_event_stage.py)

### Central moments on a small face

A freshly created polygon can be much smaller than its distance from either generator. Its exact fan area can remain positive even when rounding the individual vertices loses their separation. For a face whose fan uses the exact-weight fallback, the revised geometry computes each displacement from the first vertex before conversion to binary64. If the homogeneous vertex and anchor are $N_i/D_i$ and $N_0/D_0$, and $L$ is the domain scale, the dimensionless displacement is

$$d_i = \frac{N_i D_0-N_0 D_i}{D_i D_0 L}.$$

The surface centroid and covariance are integrated in this translated chart using the fan area fractions $A_k/A$. The published centroid returns to the generator chart. The polygon-rate calculation retains the translated, centroid-relative vertices for differentiating the same fan. The REANA regression cases cover unequal homogeneous denominators, a tilted triangle, unequal triangle weights on a trapezoid, and a representable covariance whose product with area underflows. The existing moving-curl tangency and positivity tolerances apply to the resulting tensor. [Geometry implementation](../../../crates/moving-mesh/src/three_d/moments.rs)

### Original nonlinear rejection

The 69-cell single-witness run requested 87 intervals and completed 85. Separate REANA runs reconstructed three endpoints from the same input. At ticks 348160 and 352256, all 243 faces passed both the shared-face curl and its moving counterpart. At tick 349525 the new D–E face brought the count to 244. Polygon rates, the operator mesh and quadratic fits succeeded. The shared-face curl then returned `InvalidSample`. [Original endpoint streams and workflow records](../../../tests/reference/m2_event_stage_moments/fbc49c989e/index.json)

D–E was the only face with a failing covariance check. Its area in the unit box was $4.62565\times10^{-20}$. Its normalized covariance residual along the face normal was $7.7310\times10^{-9}$, above the $10^{-9}$ limit. Independent clipping found a relative area error below $1.17\times10^{-17}$. The archived seven-node contact reproduced the same midpoint residual from a separate native run. [Measured tensors, exact rational values and replay inputs](../../../tests/reference/m2_event_stage_moments/fbc49c989e/evidence.tar.gz)

### Repaired face at the same contact

REANA rebuilt all three endpoints with the translated face coordinates. Both magnetic curl operators completed at each endpoint, including all 244 faces at the interior tick. The table compares the newly formed D–E triangle against independent clipping of the same 69 binary64 generator positions. The acceptance limit on the normalized residual along the face normal is $10^{-9}$.

| D–E triangle at tick 349525 | Original geometry | Translated face coordinates |
| --- | ---: | ---: |
| Normalized covariance residual along the face normal | 7.7310e-9 | 7.9409e-23 |
| Relative covariance error against the exact triangle | 7.7310e-9 | 1.3371e-16 |
| Relative area error, upper bound | 1.1690e-17 | 1.1690e-17 |

All five native moment controls passed independently. A fresh initialization reproduced the original 69-cell state byte for byte. These results cover geometry and operator construction at the contact. The 87-interval nonlinear evolution has its own trajectory check. [Three endpoint measurements](../../../tests/reference/m2_event_stage_moments/60a562b249/index.json) · [Native controls and initialization](../../../tests/reference/m2_event_stage_moments/60a562b249/regressions.json)

On the same build, all 38 nonlinear regression selections passed. The ordinary Rust harness skipped ten release-scale mesh-motion tests. Each was then run explicitly in its own REANA workflow using the original executable, one CPU, 4 GiB and the registered 600-second limit. All ten passed, including the 512-cell translation across periodic boundaries. The archive includes the original skips and the later executions. [Workflow results](../../../tests/reference/m2_event_stage_moments/60a562b249/motion-nonlinear.json) · [Original and repeated harness output](../../../tests/reference/m2_event_stage_moments/60a562b249/motion-nonlinear.tar.gz).

### Coupled evolution through the first sampled face

The repaired solver completed all 87 requested intervals on the same 69-generator path that previously stopped after 85. Its 174 predictor and corrector records contain 21,143 face records. At clock tick 349525, the newly formed D–E face contributed to two stage records. The run ended at tick 352256 of 1048576. [Measured trajectory and workflow identities](../../../tests/reference/m2_event_stage_moments/60a562b249/contact-prefix-87.json)

A separate REANA workflow replayed the acquired stream. Across all cells and stages, its largest relative swept-volume residual was $2.09\times10^{-15}$. The largest scaled discrepancy reconstructing a gas or induction update was $1.27\times10^{-16}$, and that for a physical plus geometric face exchange was $4.24\times10^{-22}$. The full-trajectory decision still requires the contact-refined runs and their independent time-integrated flux comparisons. [Original stream, independent reviewer and output](../../../tests/reference/m2_event_stage_moments/60a562b249/contact-prefix-87.tar.gz)

### Coupled evolution across the transient face

With the timestep refined around the contact, the 69-cell run completed 148 intervals and 296 predictor and corrector stages. It recorded 36,026 face exchanges. The D–E face had positive area in 122 stage records, including two at the witness tick 349525. The run ended at tick 349586 of 1048576. [Measured counts and workflow identities](../../../tests/reference/m2_event_stage_moments/60a562b249/contact-refined-148.json)

An independent REANA replay reconstructed the cell updates and face exchanges from the original trajectory. The maximum relative swept-volume residual was $2.09\times10^{-15}$. The largest scaled cell-update discrepancy was $1.29\times10^{-16}$, and the largest scaled face-exchange discrepancy was $4.24\times10^{-22}$. Comparing a finer clock over the same elapsed interval and advancing the remainder of the trajectory are separate checks. [Original stream, inputs and independent replay](../../../tests/reference/m2_event_stage_moments/60a562b249/contact-refined-148.tar.gz)

### Two resolutions through face birth and death

The 148- and 293-interval runs passed the registered $10^{-4}$ agreement bound at the same endpoint, tick 349586 of 1048576. Both ran past the disappearance of the D–E face. The coarse clock sampled 61 distinct times inside the contact and the fine clock sampled 121. The largest gap between samples fell from 1.66% to 0.83% of the contact lifetime. The calculation covers the first 33.34% of the prescribed trajectory. [Comparison and exact bounds](../../../tests/reference/m2_event_stage_moments/60a562b249/matched-148-293.json)

The independent comparison matched all 71,321 fine face-time records to the coarse run. Across the nine exchange channels, the largest scaled upper bound, including clock uncertainty, was $1.06\times10^{-7}$ for integrated area. At the endpoint the largest scaled gas-component difference in any cell was $1.97\times10^{-8}$ and the largest scaled magnetic-vector difference was $5.34\times10^{-9}$. The fine run's independent replay found a maximum relative swept-volume residual of $2.58\times10^{-15}$. [Fine stream, two independent reviews and comparison receipts](../../../tests/reference/m2_event_stage_moments/60a562b249/matched-148-293.tar.gz)

## Measuring the lifetime and area of the coupled face

The D–E face follows the same prescribed generator trajectories in the coupled and analytic runs. Compare its sampled area in the coupled gas update with the independent integral of geometric area over time. Use the 128 reference bins inside the contact and the two exterior bins. Each sampled area comes from the old or predictor face on its own accepted Heun interval. Carry the independent root brackets and the difference between the integration weight and the exact tag duration through the comparison. A post-contact prefix ends at its observed final time.

Require an actual positive-area sample inside both root enclosures. Apply the existing 1% relative-area limit to the contact and observed-domain integrals, including uncertainty, and the existing fixed-scale and reference-width limits. For each of the eight physical channels also retain the signed and absolute integrals of the **net numerical face rate**. Split a sign change inside a step and preserve the separate predictor and corrected fluxes at a shared time. Geometric conservation corrections have their own totals. The analytic prescribed flux and the nonlinear Riemann flux correspond to different fluid states. [Coupled exposure calculation](measure_coupled_exposure.py) · [Analytic and input-identity controls](test_coupled_exposure.py)

On the two runs ending just past the face disappearance, the relative-error bound for time-integrated area during the contact fell from $5.25\times10^{-6}$ to $2.12\times10^{-7}$. The area came from 61 and 121 interior sample times, respectively. The runs ended at the same tick, 349586 of 1048576, so each covers the entire lifetime of the face and roughly the first third of the gas evolution. All nine controls for this comparison passed independently on REANA. The 130-bin records also give the signed and absolute integrals of each net physical flux and the geometric conservation corrections. [Measured bounds and workflow identities](../../../tests/reference/m2_event_stage_moments/671ac2749f/prefix-area.json) · [Comparison outputs and controls](../../../tests/reference/m2_event_stage_moments/671ac2749f/prefix-area.tar.gz)

### Complete nonlinear trajectory

Three timestep refinements of the same 69-cell periodic run reached $t=0.1$. At each level an independent replay reconstructed every cell update and measured the positive-area lifetime of the transient D–E face. The residuals below are the largest over the entire trajectory.

| Refinement | Accepted intervals | Predictor and corrector stages | Shared-face records | Distinct positive-area times | Relative cell-volume residual | Scaled cell-update residual |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Level 8](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/level-8.json) | 319 | 638 | 77,585 | 61 | $3.57\times10^{-15}$ | $1.41\times10^{-16}$ |
| [Level 9](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/level-9.json) | 635 | 1,270 | 154,437 | 121 | $3.16\times10^{-15}$ | $1.43\times10^{-16}$ |
| [Level 10](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/level-10.json) | 1,147 | 2,294 | 278,861 | 121 | $2.85\times10^{-15}$ | $1.53\times10^{-16}$ |

A second calculation integrated the D–E face area across 130 time bins and compared it with the independent geometric reference. The relative error bound inside the contact fell from $5.25\times10^{-6}$ to $2.12\times10^{-7}$. Over the whole trajectory it fell from $1.07\times10^{-5}$ to $1.98\times10^{-7}$. At level 10, the bounds were $2.12\times10^{-7}$ inside the contact and $1.97\times10^{-7}$ over the whole trajectory. Levels 9 and 10 each sampled 121 distinct times inside the contact. The level indices list the ordered gzip parts for the original streams of 95,747,841, 190,559,095 and 344,076,987 uncompressed bytes. [Level 8 evidence](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/level-8-evidence.tar.gz) · [Level 9 evidence](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/level-9-evidence.tar.gz) · [Level 10 evidence](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/level-10-evidence.tar.gz)

Both refinement pairs passed the registered $10^{-4}$ limit on the eight conserved flux channels and the final gas and magnetic states. The table reports maxima over cells for the final state and over the eight channels for the signed flux difference, including the timestep-rounding bound. The largest flux difference was in the $x$-induction channel for both pairs. Two face/time bins in each comparison contained contributions only at the coarser resolution.

| Accepted intervals | Face/time bins | Scaled signed flux difference | Scaled final gas difference | Scaled final magnetic-vector difference |
| --- | ---: | ---: | ---: | ---: |
| 319 and 635 | 154,439 | $3.92\times10^{-8}$ | $3.75\times10^{-6}$ | $2.44\times10^{-7}$ |
| 635 and 1,147 | 278,863 | $1.70\times10^{-8}$ | $1.92\times10^{-6}$ | $1.21\times10^{-7}$ |

Each comparison used the two original trajectories and their independent stage reviews. The finer comparison verified all 365 compressed input parts. [319–635 comparison](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/levels-8-9.json) · [319–635 workflow evidence](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/levels-8-9-evidence.tar.gz) · [635–1,147 comparison](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/levels-9-10.json) · [635–1,147 workflow evidence](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/levels-9-10-evidence.tar.gz)

### Guarded D–E area exposure

The guarded-clock comparison joins the independent all-face census, the
replay of the three coupled trajectories, and the published positive D–E
area enclosure. The literal geometry and clock words must agree. The
coupled gas parameters may differ from the prescribed reference because
the area integral depends only on the generator paths. Use the absolute
error at the farther endpoint of the reference enclosure and add the
clock-rounding bound from the actual physical intervals. Divide by the
certified positive lower bound. The finest area limit is 1%, with the
reference width and root contribution checked separately. The signed
physical exchange and energy budgets retain their own gates.
[Guarded area comparison](review_guarded_area.py) · [Integrated area reference](AREA.md)

The first guarded run completed 353 intervals at level 8 with the
original certified clock. A separate workflow replayed every cell and
face record. Its maximum relative volume discrepancy was
$3.83\times10^{-15}$ and its largest scaled face-exchange discrepancy
was $1.83\times10^{-21}$. The first replay attempt stopped at its
package label. The corrected replay used the same trace and source
bytes. The two adjacent-level comparisons and the independent area
gate still require the complete refinement set.
[Complete level-8 trace and replay](../../../tests/reference/m2c_oblique_wave/c02-guarded-level8-6373b4b620/verification.json)

### Auxiliary origin and mean field on moving cells

The nonuniform S20 trajectory records both stages of every accepted timestep. For the auxiliary origin, form the volume-weighted gas velocity from each cell's volume $V_i$, integrated momentum $\mathbf P_i$ and mass $M_i$.

$$
\mathbf u_V=\frac{\sum_i V_i\,\mathbf P_i/M_i}{\sum_i V_i},\qquad
\mathbf o_* = \mathbf o_n+h\,\mathbf u_{V,n},\qquad
\mathbf o_{n+1}=\mathbf o_n+\tfrac12 h(\mathbf u_{V,n}+\mathbf u_{V,*}).
$$

Start at the box anchor and accumulate the displacements using the recorded binary64 step lengths. Lift each reported position using its signed integer winding and box width. At both stages compare the constant potential offset with $\mathbf K(t)=t(\mathbf v_{\rm ref}\times\overline{\mathbf B})$ and compute the mean magnetic field directly from $\sum_i V_i\mathbf B_i/\sum_i V_i$. The origin follows the evolving gas. The velocity in the offset law comes from the prescribed reference frame.

The prospective limits are $10^{-10}$ of each axis length for the origin, $10^{-10} L_{\max}B_{\rm scale}$ for the offset, and the existing $10^{-9} B_{\rm scale}$ for the magnetic mean. The stored mean must agree with the independently reconstructed value within $2\times10^{-12} B_{\rm scale}$. The replay uses 60-digit decimal arithmetic on the exported binary64 inputs and records separate worst errors and times for the predictor and corrector. The local potential and cleaning-field evolution have their own moving-MHD field tests.

The independent replay passed at both stages of every step on all three trajectories, covering 638, 1,270 and 2,294 stages. The largest scaled errors across the three runs were below $3.73\times10^{-15}$ for the gauge origin, $3.02\times10^{-16}$ for the gauge offset and $1.70\times10^{-17}$ for the mean field. All three trajectories crossed the periodic boundary in the negative $y$ direction. [Five reviewer controls](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/advective-origin-controls.json) · [319-step replay](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/advective-origin-level-8.json) · [635-step replay](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/advective-origin-level-9.json) · [1,147-step replay](../../../tests/reference/m2_event_stage_moments/60a562b249/full-contact/advective-origin-level-10.json).

To replay a complete branch, supply its published report, SHA-256 digest, adjacent evidence archive and trajectory parts. Run `python3 -B benchmarks/m2/events/review_advective_origin.py <level-report.json> <report-sha256> <new-output.json>`.

## C01 uniform magnetized gas through a transient face

Use the registered C01 gas and field on the original S20 moving generators. The prepared input preserves the 69 IDs, positions, velocities, windings, domain and macrostep from the selected published path. It sets $\rho=p=1$, $\gamma=5/3$, $\mathbf v=(0.3,-0.2,0.4)$, $\overline{\mathbf B}=(0.2,0.1,-0.3)$ and $\mathbf a=\phi=0$. The first selection is the central periodic `p-28-1-012` path. The native executable accepts the 13 material words followed by the original duration and motion catalog. [Published geometry inputs](../../../tests/reference/m2_transient_face/index.json)

At each predictor and corrector, recover $\rho=M/V$, $\mathbf v=\mathbf P/M$ and $p=(\gamma-1)(E/V-\rho|\mathbf v|^2/2-|\mathbf B|^2/2)$ for every owner. Use the initial unit-volume mass, total energy and $c_*=\sqrt{2E_0/M_0}$ to scale the five global gas budgets. Measure each cell's maximum component drift in density, pressure, velocity, reconstructed magnetic field and finite-volume induction target. Use the initial density, pressure, $c_*$ and $B_*=|\overline{\mathbf B}|$ as the corresponding fixed scales. The constant potential and cleaning field are measured in units $L B_*$ and $L B_* c_*$ with $L=1$. The per-cell and budget limits are $10^{-10}$, with positive density and pressure required at every stage. The report retains the owner and clock tick of each worst drift.

The full branch also replays all shared-face exchanges, per-owner swept volumes, both projections, the frozen geometry and a positive-area D–E sample. It must reproduce the separate measured initialization on the same executable and reach $t=0.1$. The complete C01 campaign follows F01 and F02 and includes prescribed deformation and the oblique-face controls. The registered native resources are two CPU threads, 8 GiB and 30 minutes per case. [C01 gates and dependencies](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies)

Prepare the native arguments from a checkout with `python3 -B benchmarks/m2/events/uniform_flow.py prepare tests/reference/m2_transient_face p-28-1-012 uniform.json`. The `initial` and `full` commands compare an acquired native stream with this selection. Both consume the original case, input manifest, service receipt, terminal status, result and acquisition hashes. The `full` command also takes the independently checked initialization report.

REANA initialized all 69 cells in workflow `1aaf8570-a3bc-4d0d-8cd7-20fbfd52884d`. The first independent reader stopped before measuring the fields. It expected a version suffix on the acquisition receipt, which records the base name. The revised reader checks the base name, version, UUID and original input and output digests. Its regression control uses the same 34,536 bytes of native output and checks that a substituted workflow, case or version is rejected. [Original native results and first reader status](../../../tests/reference/m2_event_initial_states/uniform-69)

All eight revised controls passed on REANA. Replaying the original initialization bounded the maximum density and pressure deviations by $4.45\times10^{-16}$ and $2.23\times10^{-16}$ across the 69 cells. The measured magnetic field, potential and cleaning scalar matched their prescribed initial values in every cell. Uniform-state preservation during later motion requires an evolving C01 run. [Measured initialization](../../../tests/reference/m2_event_initial_states/uniform-69/initial-review.json) · [Independent controls and replay evidence](../../../tests/reference/m2_event_initial_states/uniform-69/review-evidence.tar.gz)

The full level-8 topology input has a verified preparation packet. REANA replayed the measured initialization, checked all four original staged files and rejected a modified original case before publishing a workflow. The resulting case uses the same executable and uniform material with the complete contact-refined branch to time 0.1. Its plan records the two-CPU, 8-GiB and 30-minute native envelope. The physical run follows the registered F01, F02 and coupling-review prerequisites. [Preparation code](prepare_uniform_full.py) · [Plan and preparation workflow](../../../tests/reference/m2_event_initial_states/uniform-69/full-preparation/prepared-topology.json) · [Original and staged input archive](../../../tests/reference/m2_event_initial_states/uniform-69/full-preparation/prepared-topology.tar.gz)

### Smooth prescribed deformation

The smooth C01 fixture evolves the same uniform material and periodic mean field
on product grids with $N=4$ and $N=8$. In coordinate direction $k$, plane $j$
starts at $(j+1/2+d_r)/N$ and moves at $b_k+s_r$, where $r=(j+k)\bmod 4$,
$d=(-1/8,0,1/8,0)$, $b=(-1/32,1/16,-1/64)$ and
$s=(-1/8,3/32,1/32,0)$. Coordinates, field and time use code units. The
planes remain ordered and the cell volumes change. The periodic image
faces enter both stages through the same shared-face ledger as the S20
trial.

Each grid has separate 10-, 20- and 40-interval selections through
$t=0.1$, with two CPU threads, 8 GiB and a 30-minute native limit. The
native trace records the predictor and corrector from the same accepted
step. The reviewer reconstructs the product cell volumes, centroids,
canonical face signs and analytic uniform-state fluxes. It replays the
gas and induction exchanges and checks the registered $10^{-10}$
uniform-state and budget limits with positive density and pressure.
The geometry replay and normal-solve limits are $10^{-12}$ and
$10^{-9}$, respectively. Final diagnostics report the cell
least-squares divergence and the two face divergences separately.
The physical release follows F02.
[Native fixture](../../../crates/mhd-vector-pot/examples/m2c-c01-smooth.rs) ·
[Independent smooth review](review_uniform_smooth.py).

### CFL-calibrated smooth selections

The original fixed 10-, 20- and 40-interval selections returned five
first-step CFL refusals. The 4³, 40-interval selection finished and passed
independent replay to time 0.1. [Original results](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-original-smooth-results.json) ·
[Captured native output and replay](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/c01-original-smooth-evidence.tar.gz).

The `--cfl-ladder` selection starts on the same product grids with the
registered uniform material. It selects the smallest common power-of-two
multiplier for which the coarsest interval uses at most half the measured
initial solver CFL limit. Applying that multiplier to 10, 20 and 40 retains
the twofold spacing between selections. Each native step still checks its
actual CFL limits. The trace reports the original request, actual interval
count and binary64 initial limit. The reviewer checks that schedule and
replays every accepted interval through time 0.1. The revised campaign has
its own build, schedule control and physical results.

## Oblique two-cell exchange control

The six coordinate permutations of the 27-site irregular periodic fixture keep the physical state fixed in the laboratory. Each control advances one Heun step of duration $1/1024$ through the coupled solver with $\rho=p=1$, $\gamma=5/3$, $\mathbf v=(0.3,-0.2,0.4)$ and $\mathbf B=(0.2,0.1,-0.3)$. The mesh translates at $\mathbf w=(1/8,-1/4,1/16)$ and the gauge reference velocity is $\mathbf u=(1/16,1/4,-1/8)$. All velocities are in code units. [Fixture coordinates](../../../crates/mhd-vector-pot/tests/fixtures/m2c_shared_jitter.bits)

For each face at both Heun stages, reconstruct its outward normal from the two generators and the periodic image. Let $v_n=\mathbf v\cdot\mathbf n$, $w_n=\mathbf w\cdot\mathbf n$, $B_n=\mathbf B\cdot\mathbf n$, $p_t=p+|\mathbf B|^2/2$ and $E=p/(\gamma-1)+\rho|\mathbf v|^2/2+|\mathbf B|^2/2$. The analytic rates per unit area, in the order saved by the solver, are

$$
\begin{aligned}
F_\rho&=\rho(v_n-w_n),\\
\mathbf F_m&=\rho\mathbf v(v_n-w_n)+p_t\mathbf n-B_n\mathbf B,\\
F_E&=E(v_n-w_n)+p_t v_n-B_n(\mathbf v\cdot\mathbf B),\\
\mathbf F_B&=\mathbf B(v_n-w_n)+B_n(\mathbf u-\mathbf v).
\end{aligned}
$$

Compare each measured rate divided by face area to its analytic value with tolerance $10^{-10}\max(1,|F|)$. Check positive density and pressure at both stages and uniform primitive fields at the endpoint. Replay one accepted oblique face exchange through the production scatter with all other entries zero. Its two distinct owners must receive exactly opposite values in all eight channels and every other owner must receive zero. The full C01 campaign also requires prescribed deformation and evolution through a topology change to $t=0.1$. [Control source](../../../crates/mhd-vector-pot/tests/m2c_coupled/oblique.rs) · [C01 protocol](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies)

All six coordinate permutations passed in separate REANA workflows. Each checked 210 shared faces at both stages. The largest normalized difference from the analytic flux was $1.11\times10^{-15}$ across mass, momentum, energy and induction. In each permutation the selected oblique face carried a nonzero exchange in all eight channels. The two owners received exactly opposite increments, and every other cell received zero from that face. These measurements cover one step on a translating irregular mesh. [Six measured exchanges and workflow IDs](../../../tests/reference/m2_event_stage_moments/054d52864c/oblique-face-exchange.json) · [Native output and build receipts](../../../tests/reference/m2_event_stage_moments/054d52864c/oblique-face-exchange.tar.gz)

### Comparing native fluxes on a finer timestep

Two branches starting from the same accepted state can take different steps across the birth and death of a face. The solver records each accepted step on the same integer clock. An interval from ticks $i$ to $j$ has exact duration $H(j-i)/2^k$, where $H$ is the macrostep duration and $k$ is the number of fractional bits. The Heun update used the rounded duration $h$. Subtracting rounded absolute timestamps can lose part of a tick when the simulation clock is large.

For a bin $[u,v]$ inside $[i,j]$, the solver evaluates the linear interpolant of its two measured face rates at $(u-i)/(j-i)$ and $(v-i)/(j-i)$. It integrates both the signed rate and its absolute value with weight $h(v-u)/(j-i)$. A sign reversal splits the absolute integral at its zero. Face area uses the same weights. The swept-volume correction is recorded separately and apportioned by $(v-u)/(j-i)$. The reported clock-error bound encloses the effect of replacing $h$ with the exact step duration, using the largest absolute endpoint rate. The geometry epoch and clock must agree to compare two branches.

The prospective check uses the original 69-cell, 148-step contact-refined trajectory at level 8. With `--exposure-bins --branch 8 148 contact-refined`, the example additionally writes one `DE_BIN` record for each half-step of the D–E face, splitting on an interior tick where possible. All original stage, cell and face records must reproduce the independently reviewed byte stream. For each bin, compare the native area, signed flux, absolute net flux and apportioned correction against exact rational integration. Allow $128\epsilon$ times the bin width and the largest endpoint magnitude, plus four smallest binary64 subnormals for underflow. For the correction use its allocated magnitude as the scale. Check the signed step-duration enclosure and each clock-error bound separately. [Original 148-interval trajectory](../../../tests/reference/m2_event_stage_moments/60a562b249/contact-refined-148.json)

REANA passed all 37 native controls covering the integer clock, event stages, flux accounting and oblique faces. The independent rational replay passed its four controls, which exercise sign reversal, an absent face, swept-volume correction and the step-duration bound. Each method ran in its own workflow after the native build or Python import completed. The archive includes the 41 original test outputs and the identities and digests of their inputs. [Control results](../../../tests/reference/m2_event_bin_comparison/63c0d54eb6/controls.json) · [Original outputs](../../../tests/reference/m2_event_bin_comparison/63c0d54eb6/control-evidence.tar.gz)

The independent replay recovered all 148 accepted intervals and all 296 stage records byte for byte. The solver added 294 time bins for the transient face, 122 with positive area. Against exact rational integration, the largest errors relative to the registered scales were $2.14\times10^{-16}$ for both signed and absolute flux, $1.66\times10^{-16}$ for area, and zero for the swept-volume correction. The evidence archive stores the inserted records and a script that reproduces the complete original compressed output from the earlier trajectory. [Measured result](../../../tests/reference/m2_event_bin_comparison/63c0d54eb6/native-148.json) · [Native and independent replay evidence](../../../tests/reference/m2_event_bin_comparison/63c0d54eb6/native-148-evidence.tar.gz)

### Automatic clock calibration on the 69-generator path

Use the original uniform P28 initial arguments with
`m2c-event-initial --certify-events 120000 100000 50000000 64`. The four limits
bound the exact minors per owner, root occurrences per owner, basis checks per
owner and materialized clouds. The clock uses up to 60 fractional bits for
root isolation. This selection initializes the same state and plans all
paired face witnesses before evolving any state. Retain the completed
`CERTIFIED_CLOCK` and every `CLOCK_WITNESS`, or the exact typed rejection and
available output. A completed plan requires later independent coverage and
coupled-reduction checks. [Certificate and stage requirements](../../../docs/galaxy/CERTIFIED_LINEAR_PATH_EVENT_SPEC.md)

The first calibration on source `f14ea4332e` reproduced the 69-cell
initialization byte for byte and stopped before choosing a witness. REANA
workflow `fbb71d9c-467d-4b69-8340-8f66c922c415` recorded the minor-inventory
resource limit after 26.93 seconds, with a peak RSS of 24,836 KiB. The
subsequent swept outer-cell proof keeps the same budget and input path.
[Original planning outcome](../../../tests/reference/m2c_oblique_wave/c02-refinement-clock-20261202/verification.json)

Both swept-cell controls passed on `3aaa3731ac`. At the original budgets,
REANA workflow `21081de9-a9d4-4fb3-bee4-ded6756b5608` reached the algebraic
root comparison and rejected two distinct roots unresolved by 60-bit
brackets. It retained the same initialized bytes and no witness. The
subsequent signed-remainder comparison preserves the original rational
brackets and orders the events exactly within each shared bracket.

The exact-root revision passed 15 independently run REANA controls. Its
69-cell census reached the later basis-check budget in workflow
`2f6a4b43-8af0-4973-ab05-06a79044717a`. The revised sweep reuses the active
sets of bases whose defining signs stay fixed and charges each evaluated
basis against the existing limit.

The corresponding `--refine-events` selection uses the same four limits
and clock. It records every private Heun step of levels 8, 9 and 10. Each
`REFINEMENT_STEP` tag gives the level for the following interval, stage, cell
and face records. The terminal level rows give interval counts and end ticks.
The pair rows give the native binned exchange and endpoint differences for
both adjacent pairs. Independent reductions of the complete streams are
required to decide the full event gates.

Three independent REANA controls passed on `06821edea9`. They checked
that signed cancellation cannot hide an exposure discrepancy, reproduced
the clock-bin regression, and compared the complete three-level coupled
branches on the moving 27-cell fixture. [Measured controls and build receipts](../../../tests/reference/m2c_oblique_wave/c02-refinement-clock-20261202/verification.json)

### Independent replay of the certified clock

The three-level replay binds the raw evolving run to the earlier clock
census and independently reviewed initial bytes. It reconstructs the
nested partitions from the shared clock, checks actual Heun weights and
replays the predictor and corrector ledgers on every accepted interval.
Each declared witness must have positive area in the actual old and
predictor face records on its two incident intervals. The D–E witness
also has to lie inside the independently bracketed circumsphere contact.

The reducer streams both adjacent comparisons on the finer time bins.
It accumulates signed and absolute-net differences per canonical face
and bin, keeps exact-tag and swept-volume terms separate, and checks the
common endpoint geometry and final state. The independent physical
surface and area references, complete root-coverage review and coupled
wave gates still apply. [Replay source](review_certified_refinements.py) ·
[Analytic controls](test_certified_refinements.py)

Every coupled refinement exports a `REFINEMENT_WINDOW` for each face
component. Its two endpoint brackets determine the outer guards and
nested local knots. The independent replay reconstructs the guards and
checks the entire accepted time partition against those windows. The
original `--certify-events` clock census still supplies the common clock
and chosen witness identities. `--certify-event-windows` takes the same
inputs and prints the guarded schedule sizes before any evolution.

On the original 69-cell S20 selection, the guarded census completed in
110.0 seconds within the original limits. The independent replay matched
246 declared components, the D–E witness and the nested schedules of
353, 701 and 1,277 intervals. Three components required local guards.
The result qualifies the clock on this selection before the three
physical branches. [Verified census and original replay](../../../tests/reference/m2c_oblique_wave/c02-guarded-clock-6e33c7c9c1/verification.json)

`--refine-event-level 8`, `9` or `10` runs one complete physical
branch with the same four limits and guarded clock. Each workflow
records every accepted interval and ends with its level summary. The
independent `--separate-levels` review checks all three original traces
against the reviewed clock prefix and one pinned executable, then
reconstructs the paired exchange and endpoint comparisons.

The frozen `6373b4b620` build and its native equivalence control passed
on REANA. The control reproduced the level-8 checkpoint byte for byte
in the standalone and interleaved runs. The independent replay passed
all eight controls, including mixed-level record order. The three
full 69-cell trajectories started as distinct REANA workflows with the
original literal input and the registered 4-CPU, 16-GiB, 12-hour envelope.
The paired physical comparison follows acquisition of all three histories.
[Build, test and verified start records](../../../tests/reference/m2c_oblique_wave/c02-p28-physical-release-6373b4b620/verification.json)

The original level-8 and level-9 histories completed and passed separate
independent replays. Level 9 advanced 701 accepted intervals. Its largest
relative volume defect was $3.50\times10^{-15}$ and its largest scaled
face-exchange reconstruction error was $9.15\times10^{-22}$. The
compact level-9 packet records the hash of the full trace held for the
three-level replay. [Level 8](../../../tests/reference/m2c_oblique_wave/c02-guarded-level8-6373b4b620/verification.json) ·
[Level 9](../../../tests/reference/m2c_oblique_wave/c02-guarded-level9-6373b4b620/verification.json).

The finest trajectory completed 1,277 physical intervals. Its largest
relative volume defect was $4.15\times10^{-15}$ and its largest scaled
face-exchange reconstruction error was $2.83\times10^{-22}$.
The independent reduction passed both paired comparisons and checked
all 246 declared face components. The maximum scaled signed or absolute
exchange difference including the clock bound fell from
$3.80\times10^{-7}$ to $9.51\times10^{-8}$ against the $10^{-4}$
limit. The [later exact census](#independent-p28-census-and-exposure) checked the same clock.
[Three complete branch receipts and independent paired decisions](../../../tests/reference/m2c_oblique_wave/c02-p28-three-level-review-6373b4b620/verification.json)

The independent P28 face census uses its single moving site and the
64 stationary quarter-grid centers. Those centers bound the stationary
Voronoi covering radius by $\sqrt{3}/8$. A moving image can affect a
stationary cell only when it approaches within twice that radius.
Four radii plus the site's full displacement are below one period,
so at most one moving image can clip any stationary cell along the path.

The reviewer reconstructs the stationary-only polyhedra with exact
rational arithmetic. At every vertex the slack of the moving bisector
is a quadratic in normalized time. The reviewer isolates its roots,
checks the sign on each intervening interval and at each root, and
derives the positive time components for every static and moving face.
It then checks the complete clock inventory and the positive-area
witnesses on the rounded generator clouds. [Independent census](review_single_moving_site.py)

The event commit interface passed three independent REANA controls on
`9e600aa8c8`. They reproduced the private refinement and stage
ledger results. The commit control checked the correction directly
against the face and both endpoint volumes. It also checked that a
failed recorder, a declined review and a stale plan preserve the
accepted state, and that successful review commits the finest
checkpoint byte for byte.
[Build and control results](../../../tests/reference/m2c_oblique_wave/c02-atomic-event-9e600aa8c8/verification.json)

## Independent P28 census and exposure

15 December 2026 UTC · [Measured result](../../../tests/reference/m2c_oblique_wave/p28-census-20261215.json) · [Reader](check_guarded_archive.py)

The independent rational reconstruction found all **246 faces and 246
positive-time components** on the periodic 69-cell path `p-28-1-012`.
Three faces appeared during the interval and one disappeared. Every
interior witness survived the rounded generator motion. The D–E face
was present at tick 349525 of 1048576. Its integrated area agreed with
the independently enclosed geometric integral within the 1% limit.

| Event level | Accepted intervals | Upper bound on relative D–E exposure error |
| --- | ---: | ---: |
| 8 | 353 | 1.069e−5 |
| 9 | 701 | 1.975e−7 |
| 10 | 1,277 | 1.975e−7 |

The two finer levels share the same D–E area estimate. This check
establishes exposure on this trajectory. It gives no further order
estimate or evidence for larger meshes with multiple moving sites.
The original three-level comparison supplies the paired physical
flux and endpoint checks. This replay used the saved solver clock
and stage reductions, with no new evolution.

Slurm jobs 3030 and 3031 exposed an integer versus JSON string mismatch
in the level keys. After mapping the keys to strings, jobs 3032 and
3033 at `9408bf8536` reproduced the same receipt on Python 3.9 and 3.12.
The existing tolerances and the four input archives were unchanged.
Repeat from the repository root with standard-library Python.

```sh
python3 -B benchmarks/m2/events/check_guarded_archive.py --check \
  tests/reference/m2c_oblique_wave/p28-census-20261215.json
```
