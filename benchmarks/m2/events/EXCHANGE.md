# Sampling mass and magnetic flux during a Voronoi face transition

The two cells exchange material only while their shared face has positive area. A coarse timestep can miss this interval. Adding an interior stage can recover coverage while still giving a poor integral of the area or mass. This experiment measures both errors on the original periodic 69-generator trajectories. It follows the [event clock](../../../docs/galaxy/CERTIFIED_LINEAR_PATH_EVENT_SPEC.md#5-candidate-clock-and-compulsory-physical-interior-stages), [triangle certificate](VERTICES.md), [area](AREA.md) and [mass](MASS.md) specifications.

## Stage clock and face reconstruction

Let $s=k/2^L$ denote normalized time. Choose the largest $L\le20$ for which $H\,2^{-L}\ge128\epsilon\max(|t_0|,H,T_\mathrm{unit})$. The three initial uniform levels are 8, 9 and 10. For each stage compute both $\mathrm{RN}(Hs)$ and $\mathrm{RN}(t_0+Hs)$ from the original words. At nonzero start time these give distinct rounding tests. A cloud coordinate is formed by two successive binary64 operations on the original starting coordinate, velocity and rounded elapsed time. The S20 fixture stays in its original primary-box chart.

For the D–E face, both owner charts must certify the same two simple roots against their full path constraints. Enumerate eligible finest-grid ticks by distance from the exact algebraic midpoint, ties to the earlier tick. Comparing two distances amounts to comparing the sum of the birth and death roots with the sum of the ticks. Vieta's relation resolves the quadratic case. For higher degree, evaluate the reflected polynomial at the first algebraic root and use a polynomial gcd for exact ties. Require the target, the rounded absolute and elapsed clocks, and both exact, fully clipped rounded-cloud owner incidences to support the selected tick. The rate calculation uses the ordinary mesh backend at each positive stage.

Each branch contains its uniform knots and the selected tick, sorted and deduplicated. For an inexpensive strict exclusion at a materialized stage, the D–E bisector and the three ABC side constraints suffice if their projected normals positively span the plane and the remaining side excludes their corner or touches it at equality. Adding constraints can only shrink the intersection. All other stages receive a fresh full-cloud check. A target/cloud discrepancy or backend failure rejects the branch. The uniform-only control uses the identical cloud recipe at its own stages.

## Contact-local time refinement

The separately selectable `contact-refined` clock keeps the original uniform nodes and the compulsory positive-face witness. It also places a physical stage on each side of the positive interval using only the two candidate root isolators. On the finest integer clock, the left guard is the floor of the lower birth bound and the right guard is the ceiling of the upper death bound. They have separation $W$ ticks. Between them the target at level $\ell$ is $32\,2^{\ell-8}$ intervals. Choose the largest power-of-two stride no greater than both the global stride and $W/(32\,2^{\ell-8})$, with a floor of one tick. Insert every multiple of that stride between the guards. The finest quantum, common witness and guards stay fixed across levels, so adjacent levels remain nested even when local refinement saturates.

Both the prescribed-flow exchange and the coupled Riemann branch use this clock through their normal integration paths. Each interval contributes its own Heun weights. The independent area and mass limits remain 1% and the two earlier sampling modes remain available. A face predicate disagreement, an unrepresentable backend face, or a measured flux error still fails its own gate.

## What is integrated

Sample the registered translated density and analytic curl at the actual polygon centroid. With $v$ and $B$ in laboratory coordinates, $v_n=v\cdot n$, $B_n=B\cdot n$, $P_t=p+|B|^2/2$, and $E=p/(\gamma-1)+\rho |v|^2/2+|B|^2/2$, the outward fluxes per unit area are

$$
\begin{aligned}
F_\rho&=\rho(v_n-w_n),\\
F_{\rho v}&=\rho v(v_n-w_n)+P_t n-B_nB,\\
F_E&=E(v_n-w_n)+P_t v_n-B_n(v\cdot B),\\
F_{T}&=(v_n-w_n)B .
\end{aligned}
$$

The last expression includes the prescribed frame completion with $V_\mathrm{ref}=v$. The mesh supplies the oriented area, centroid and normal velocity. Every actual interval advances the signed exchange by its endpoint trapezoid. For absolute exchange split the linear interpolant at a change of sign. Output retains each knot and all eight physical fluxes, the interval duration and positive endpoint weight, and the separate area integral. The state and flux rule are prescribed analytic data. Coupled gas and potential evolution and the other faces in the mesh have their own gates.

## Registered comparison

The absolute integral has an exact test for a sign change. For endpoint magnitudes $x$ and $y$ the two triangular areas give $(x^2+y^2)/(2(x+y))$ per unit time. The first REANA run returned `1.2500000000000002` for endpoints $-1$ and $3$, whose exact answer is $5/4$. Twenty other controls passed. Dividing the inputs by their largest magnitude introduced a rounded third into that calculation. The revised implementation scales by an exact power of two and also checks equal largest-finite rates, subnormal rates, a zero endpoint and reversal of the interval. The original exact-equality test and physical tolerances still apply. [Original REANA results and failed assertion](../../../tests/reference/m2_kinetic_exchange/34eb6331ef/failure.json).

Keep the original $J_\mathrm{area}$ and $J_{\mathrm{cent},\rho}$ lower and upper bounds. For each quantity require the absolute difference from the interval midpoint plus its half-width, divided by the positive lower bound, to be at most 1%. Report signed centroid mass and signed surface mass separately. The existing net-rate ledger cannot determine spatial absolute flux; retain its time-absolute integral for each component. Require exact knot coverage and positive Heun weight for the specified face. A missed or badly integrated contact is a measured failure at that resolution.

Test the clock precision limit, nonzero start rounding, exact and near midpoint ties, tangencies, sub-grid contacts, unknown cloud results, branch weights, paired signed fluxes, analytic curl signs, zero crossings, co-spherical exclusions and duration mismatch independently on REANA. Begin physical calibration only after the original positive-geometry pilot and the whole-trajectory support check pass. Compare witness and uniform clocks first on the shortest periodic unshifted case at levels 8, 9 and 10. If the prescribed coverage and exchange criteria still fail, refine the same original branch on the dyadic grid up to its declared level or resource limit. Preserve the original outcomes. Each individual calibration requests one CPU and 4 GiB, with a two-hour timeout.

## Exchange during the physical contact

A positive endpoint rate and a zero rate at the next sample define a linear taper. Part of that taper can extend beyond the actual lifetime of the face. The whole-step calibration above measures the exchange the branch would apply. To compare exchange over the same physical interval as the reference, also integrate the *recorded* rates between the independently determined birth and death times. The difference measures exchange assigned outside the contact.

Let the birth bracket be $[b_-,b_+]$ and the death bracket be $[d_-,d_+]$. Integrate the signed and absolute linear rates exactly on the central interval $[b_+,d_-]$, splitting at every zero. Write $S_R,J_R$ for the signed and absolute integrals over both uncertain root strips combined. In the strips, the additional signed contribution lies in $[(S_R-J_R)/2,(S_R+J_R)/2]$ and the additional absolute contribution lies in $[0,J_R]$. Complementing those bounds against the full integral gives lower and upper bounds on the exchange assigned outside the face lifetime. Apply this calculation separately to area and the eight signed physical fluxes. Area and absolute centroid mass are compared against their own positive reference bounds at the registered 1% tolerance.

Use the recorded binary64 evaluation times for the physical interval. For each stage pair also retain its accepted Heun weight and the contribution $|h-(t_1-t_0)|\max(|X_0|,|X_1|)$ to a bound on clock-rounding error. The full-span replay must reproduce the native signed and absolute totals within the original summation tolerance. Every comparison links to the same native stdout and original geometry, area and mass inputs. [Contact-window calculation](clip_exchange_window.py) · [Five analytic controls](test_clip_exchange_window.py)

## Matching the independent surface and time integrals

The independent reference partitions the positive lifetime of the face into 128 bins on its finest grid. Two exterior bins cover the rest of the original macrostep. Exchange assigned to those exterior bins contributes to the error even though the reference face has zero area there. In the coordinate $t=H(m+rz)$ the certified radius $r$ is an interval. Multiplying both radius endpoints by each signed $z$ and sorting gives bounds on the physical bin edges. The original 69-cell initial state supplies the fixed mass, momentum, energy and magnetic scales. The area-time scale uses the volume of the original periodic box and its macrostep duration.

On each native step the comparator clips the linear interpolant to the interior of the reference bin and to both uncertain edge strips. It splits signed and absolute integration at every zero. Over a strip with signed integral $S$ and absolute integral $J$, an uncertain subinterval contributes between $(S-J)/2$ and $(S+J)/2$. Each bin retains the committed Heun integral, the integral using the exact tag duration, and the bound on their difference. The geometric sweep uses the reported oriented normal speed and measured area.

For each physical channel the comparator sums absolute differences over time bins before applying the fixed scale. It retains the signed error against the centroid reference, the signed error against the surface reference, the spatial difference between those references, and their separate absolute exposures. Area and absolute centroid mass retain the 1% criterion against certified positive lower bounds. The three-level comparison tests step refinement on the same prescribed macro path. [Comparator](compare_event_bins.py) · [Analytic controls](test_event_bins.py) · [Registered exchange criteria](../../../docs/galaxy/MOVING_MHD_STAGE_SPEC.md#92-separate-event-coverage-exchange-and-reference-verdicts-e1e5)

The archived level-10 uniform trajectory provides a control for a missed contact. Its original binary produced zero positive-area stages, while the independent space-time calculation enclosed positive exposure. The control replays the same nine input bodies and their recorded origins. The workflow envelope identifies files by filename. The space-time reference identifies its four source inputs by the roles `literal`, `certificate`, `area` and `mass`, with a SHA-256 digest for each. [Original comparison inputs](bins_regression_case.tar.gz).

### Measured response to a missed or undersampled contact

The revised reader passed all 19 controls on REANA. Two further workflows compared the original level-10 trajectories against the same independent surface reference in 130 time bins. The uniform clock sampled no positive-area stage. The clock with one interior sample detected the face but placed much of the estimated transport outside its lifetime. Both failed the registered 1% exposure criterion. [Exact error bounds and workflow results](../../../tests/reference/m2_event_bin_comparison/2391b41a3c/underresolved.json)

| Level-10 clock | Positive-area stages | Area relative error bound inside the contact | Area relative error bound over the whole macrostep |
| --- | ---: | ---: | ---: |
| Uniform | 0 | 100.0% | 100.0% |
| One interior sample | 1 | 75.1% | 695.4% |

The absolute centroid mass gave the same rounded percentages. The two earlier comparison workflows stopped at input validation because the reader looked up the four role hashes by filename. The archive retains those failed workflow identities and the new comparison outputs. [Control outputs, original inputs and bin reports](../../../tests/reference/m2_event_bin_comparison/2391b41a3c/underresolved.tar.gz)

### Contact-refined measurements on the same path

The prescribed-flow run with extra physical stages around the contact met the area, mass and fixed-scale surface-error limits at all three levels. The separate test of strict improvement at both refinements **failed**. Levels 9 and 10 had the same 121 positive-area samples and returned identical error bounds for every physical component. Both used a one-tick local stride on the same finest clock. [Three-level decision and original workflow identities](../../../tests/reference/m2_event_bin_comparison/2391b41a3c/contact-refined.json)

| Level | Positive-area samples | Whole-step area relative error bound | Largest scaled physical surface error interval |
| --- | ---: | ---: | ---: |
| 8 | 61 | $1.07\times10^{-5}$ | $[8.149,8.153]\times10^{-29}$ |
| 9 | 121 | $1.98\times10^{-7}$ | $[2.064,2.067]\times10^{-29}$ |
| 10 | 121 | $1.98\times10^{-7}$ | $[2.064,2.067]\times10^{-29}$ |

The table rounds upper bounds upward and interval endpoints outward. These measurements use the prescribed exchange integrand on one macro path. Coupled gas and magnetic evolution through the contact has its own validation. [Original inputs, 130-bin reports and refinement output](../../../tests/reference/m2_event_bin_comparison/2391b41a3c/contact-refined.tar.gz)

## Physical macrostep refinement on the prescribed path

For the shortest periodic, unshifted case `p-28-1-012`, compare one, two and four equal physical macrosteps across the original duration $H$. Keep the original 69 trajectories, field parameters, flux rule, 130 physical-time bins and initial normalization. In `kinetic-exchange3 --macro-parts M 10`, each macrostep has duration $h=H/M$ and its own CL6 clock. The regular mesh of times outside the event has $2^{10}$ intervals per macrostep. Between the outward-rounded birth and death guards, use every admissible local tick. Locate both guards from the moving generators. The independent spacetime reference supplies the comparison integrals.

Materialize each generator from its original position and velocity at the elapsed time on the full path. A shared macro boundary contributes once to the stage record and supplies the endpoint rate for the two adjacent intervals. Record each macro's start, end, duration and local resolution, every actual stage, and the two positive Heun weights of each interval. The fixture has a constant prescribed trajectory across macro boundaries.

Require the original area and centroid-mass limits at all three resolutions, positive exposure on every run and the existing fixed-scale flux limits. For each refinement the upper bound of the finer maximum physical surface error must be strictly below the lower bound of the coarser one. Compare the one-macro positive stage times, rates and whole-duration integrals with the recorded finest single-macro branch before interpreting the trend. The fixed-macro level 8/9/10 plateau above retains its own verdict. The coupled moving-MHD calculation has a separate state-evolution gate. [CL6 clock and flux criteria](../../../docs/galaxy/CERTIFIED_LINEAR_PATH_EVENT_SPEC.md#5-candidate-clock-and-compulsory-physical-interior-stages)

### Measured physical macrostep refinement

All three runs passed the fixed-scale flux, area and centroid-mass checks on the prescribed 69-cell path. Halving the physical macrostep twice increased the number of stages that sampled the transient face from 121 to 242 to 483. The largest scaled physical surface error decreased by about a factor of four at each refinement. The independently determined error intervals were disjoint at both refinements. Each comparison used the same 130 physical-time bins. [Three-run decision, original workflow identities and exact bounds](../../../tests/reference/m2_event_bin_comparison/d55c15ed72/macro-refinement.json)

| Physical macrosteps | Accepted intervals | Positive-area stages | Whole-path area relative error bound | Whole-path centroid-mass relative error bound | Largest scaled physical surface error interval |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1,147 | 121 | $1.975\times10^{-7}$ | $6.754\times10^{-7}$ | $[2.0644,2.0670]\times10^{-29}$ |
| 2 | 2,292 | 242 | $2.924\times10^{-8}$ | $5.074\times10^{-7}$ | $[5.1401,5.1650]\times10^{-30}$ |
| 4 | 4,581 | 483 | $2.580\times10^{-9}$ | $4.807\times10^{-7}$ | $[1.2772,1.3022]\times10^{-30}$ |

Bounds in the table are rounded outward. The one-macro run reproduced the original finest run's stage, step, face and integrated-exchange records byte for byte. All 28 native controls and 23 comparator controls passed on REANA. One comparator workflow had a database connection failure after its test passed. Its original failed status and the successful rerun with identical inputs are recorded in the index. The archive contains the three native outputs, independent replays, bin reports and the refinement decision. It identifies the build source, vendor archive and three compiler logs by hash. [Original run evidence](../../../tests/reference/m2_event_bin_comparison/d55c15ed72/macro-refinement.tar.gz)

This measures integration of the prescribed surface flux through a face birth and death. Evolving gas and magnetic states have a separate coupled test. [Coupled trajectory and review](COUPLED.md#coupled-evolution-across-the-transient-face)

### Shift and axis checks for the shortest events

At $\epsilon=2^{-28}$ the registered S20 family has three event-center shifts and six coordinate permutations. Apply the same one-, two- and four-macrostep comparison to all 18 paths. A permutation changes the face orientation relative to the prescribed velocity and magnetic field. Moving the event center can change which time samples land inside the positive-area interval. Keep the 69 generator trajectories, field parameters, independent surface integrals and initial cell scales for each individual path. [Periodic initial conditions](INITIAL.md#initial-states-across-the-periodic-event-family)

Reuse the published `p-28-1-012` measurements. For each other path, require its independently checked initial state and its original spacetime integral. Record a level-10 contact-refined baseline on the same literal inputs. Once its independent replay passes, run the three macrostep counts as separate REANA workflows and compare each in the same 130 physical-time bins. Use the area, centroid-mass, fixed-scale flux, byte-for-byte single-macro replay and strict error-interval criteria above for every path. Report each outcome, including missing inputs or failed comparisons. This family tests prescribed flux integration at the shortest event width. The coupled state evolution has its own refinement test.

Independent replays passed for 16 additional level-10 baselines. Every trajectory took 1,147 intervals and sampled the positive-area face at 121 stages. The largest upper bounds on relative area and absolute centroid-mass error were $1.98\times 10^{-7}$ and $7.85\times 10^{-6}$ respectively. These results cover the single prescribed trajectory for each path. The earlier calibration supplies a seventeenth baseline. The spacetime reference for `p-28-0-012` was pending at this release. [Per-path measurements](../../../tests/reference/m2_event_bin_comparison/d55c15ed72/short-family-baselines-16.json) · [Original outputs and independent replays](../../../tests/reference/m2_event_bin_comparison/d55c15ed72/short-family-baselines-16.tar.gz)

All 18 shortest-event paths, including the calibration, passed the one-, two- and four-macrostep comparison. Each refinement reduced the largest physical surface-flux error on every completed path, with nonoverlapping uncertainty intervals. Each path sampled the positive-area face at 121, 242 and 483 distinct times respectively. The largest upper bounds across those paths were $2.26\times10^{-29}$, $5.63\times10^{-30}$ and $1.42\times10^{-30}$ in the registered initial-state scaling. For path `p-28-0-102`, the service lost the acknowledgment for one comparison workflow. Its archive preserves the failed request, the check of all 25 original inputs and the successful start of the same workflow. The original two-macrostep job for `p-28-1-210` failed during service startup. Its archive includes the original failure and the completed replacement on identical inputs. [Per-path error intervals, original runs and comparison archives](../../../tests/reference/m2_event_bin_comparison/d55c15ed72/short-paths/index.json)

### Dyadic refinement for the two wider events

For $\epsilon=2^{-9}$ and $2^{-16}$, measure the same prescribed 69-generator trajectory at levels 8, 9 and 10 of the contact-refined clock. The macrostep duration, initial gas and magnetic scales, geometry, and independent 138-snapshot surface reference stay fixed for a given path. At each level, replay the native stages independently and integrate the original flux stream in all 130 physical-time bins, including the two exterior bins.

Use the published fixed-macro refinement test. Require positive-area samples at every level, the finest-level exposure and flux limits, and strict decreases in both successive fixed-scale surface-error intervals. The upper bound on the finer error must be below the lower bound on the coarser error. Keep a plateau or a failed limit in the results. Changing the number of full macrosteps is a separate test. [Fixed-macro comparison](compare_event_bins.py)

First run the central shift with axis order `012` for each width. After that width passes its three-level comparison, repeat it for the other registered shifts and permutations as their checked material states and original spacetime integrals become available. Each width has 18 paths. Run each level separately with two Rayon threads and 4 GiB, and each independent replay, bin comparison and three-level reduction with one CPU and 4 GiB. Use the same 7,200-second native and review budgets as the short-event campaign. [Thread reproducibility measurement](../../../tests/reference/m2_event_thread_scaling/2274d337f3/one-macro.json)

All 36 paths at $\epsilon=2^{-9}$ and $2^{-16}$ passed. On every path, the largest physical surface-flux error decreased at both refinements, with disjoint uncertainty intervals. The table gives outward-rounded upper bounds on that error over all 18 shifted and permuted paths at each width. Each comparison retains the mass, three momentum, energy and three induction fluxes through the transient face. [Original trajectories, independent bin comparisons and all 36 results](../../../tests/reference/m2_event_bin_comparison/d55c15ed72/wide-paths/index.json)

| Width parameter | Positive-face samples at levels 8, 9, 10 | Level 8 | Level 9 | Level 10 |
| --- | --- | ---: | ---: | ---: |
| $2^{-9}$ | 43–44, 86, 171 | $3.63\times10^{-14}$ | $1.09\times10^{-14}$ | $4.53\times10^{-15}$ |
| $2^{-16}$ | 61, 122, 243 | $9.36\times10^{-20}$ | $2.47\times10^{-20}$ | $6.94\times10^{-21}$ |

For the level-8 trajectory of `p-9-1-021`, the first workflow creation request lost its connection before returning an ID. Two subsequent service listings found the original name available. One version-1 workflow then ran the four original inputs, and its independent replay and bin comparison passed. The per-path archive retains both listings, the original transport error and the creation and start receipts. [Original receipts and scientific outputs](../../../tests/reference/m2_event_bin_comparison/d55c15ed72/wide-paths/p-9-1-021.tar.gz)

The replacement level-10 trajectories for two $\epsilon=2^{-16}$ paths, `p-16-1-021` and `p-16-1-201`, each completed 1,261 intervals with 243 positive-area face samples. For both, an independent stage replay and the comparison against all 130 registered integration bins passed. [Replacement workflows and input hashes](../../../tests/reference/m2c_reana_replacements/20261129-eight.json) · [Independent comparisons and original reports](../../../tests/reference/m2c_reana_replacements/20261129-eight-width16-reviews.json)

### Threaded mesh reconstruction during flux sampling

`kinetic-exchange3 --threads N --macro-parts 1 10 ...` uses a scoped Rayon team to clip independent cells of each moving mesh. Assembly proceeds in generator-ID order. The outer time loop evaluates the stages in order and accumulates the Heun weights in that same order. Omitting `--threads` selects one thread.

Before using threaded runs on longer events, run the 28 kinetic controls from the new build and repeat the published one-macro `p-28-1-012` case with one, two and four threads. Give each workflow the matching CPU request and 4 GiB of memory. Require the complete native stdout to reproduce the published serial bytes, including every face epoch, time, state and integral. Record native elapsed time and peak resident memory for each run. One timing per configuration can establish its observed cost on this case.

All 28 kinetic regression tests passed. The one-, two- and four-thread runs each reproduced all 319,504 bytes of the published serial stream, including 1,147 accepted intervals and 121 positive-area face records. The elapsed times below measure the native process. Each setting ran once on REANA. [Measurements and workflow identities](../../../tests/reference/m2_event_thread_scaling/2274d337f3/one-macro.json)

| Rayon threads | Native elapsed time (s) | Peak resident memory (KiB) |
| ---: | ---: | ---: |
| 1 | 83.82 | 19,840 |
| 2 | 77.95 | 19,840 |
| 4 | 118.00 | 19,584 |

Two threads gave the shortest observed time on this 69-generator case. The four-thread run was slower than the serial run. [Original streams, timings and test receipts](../../../tests/reference/m2_event_thread_scaling/2274d337f3/one-macro.tar.gz)
