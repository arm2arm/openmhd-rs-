# M2c shared-face curl validation

The opt-in selector `periodic-shared-face-quadratic-curl-v1` uses centroid point samples of the vector potential and cell averages of the magnetic field (`a-point-b-cell-average-v1`). Its first implementation uses the accepted periodic two-ring quadratic support with the registered three-ring rank fallback. The retained point-curl reference has its own point sampling. The scientific definitions, thresholds and follow-up physical gates are in [the shared-face specification](CURL_3D_MEAN_SPEC.md) and [independent design review](CURL_EVENT_DESIGN_REVIEW.md).

## Static map on native geometry

Use the unit periodic box, exact input order by index and the literal source words in [the small fixture](fixtures/m2c_shared_face_static_v1.json). The fixture contains a single real owner, an eight-owner periodic cube and a 27-owner three-dimensional jittered cube. Values for owner index i are `[((13i²+3i+7) mod 31−15)/16, ((5i²+17i+3) mod 37−18)/16, ((7i²+11i+5) mod 41−20)/16]`. Also use each real-owner unit column, constants, analytic Fourier and parity modes. Report the native face values and field, orientation, Euclidean transpose, coalesced volume-weighted diagonal, all-volume mean, independent normal closure and full volume-weighted singular spectra on the small cases. The reference face integration uses the three degree-two triangle quadrature points on the actual polygon fan. Independently fit the sample values using the declared support and weighted design. The identity tolerance is 1e-12 scaled and the configured-mean tolerance is 1e-9 of the initial field scale. Periodic self-faces retain an observable face value and their paired curl exchange cancels.

## Spatial test

Use the original O02 Fourier potential and a fixed imposed field. Compare the estimated field with the analytic curl integrated over the actual cell. On uniform cubes the integral of a product of a sine with a cosine on two distinct axes has the exact common factor sinc(π/N)² relative to its centroid value. For the irregular meshes use independent clipped-cell integration with certified truncation or a tighter quadrature and an explicit uncertainty bound. The unit-box meshes have N=8,16,32 and include genuine xyz jitter. Use the specified mix64 generator with seeds 1, 2 and 3, each at zero mean and at (0.3, −0.2, 0.4). Also repeat the three published M2b jitter families to compare with their observed initial mean failures. Record each input and its array hashes. The finest-three log-log L1 slope must reach 1.8, the finest normalized L1 must be at most 0.1 and the reference uncertainty must be at most 1e-5 of the field scale. Keep signed and unsigned mean and independent divergence measures. Apply the shared-face candidate's original thresholds to all predeclared cases. A ridge, stencil or derivative event requires separate evidence.

## Moving and coupled acceptance

Adoption requires the full CF-MEAN/SPACE suite, the smooth shared-face derivative F5–F9, stage consistency, flux budgets, boost, event-resolved physical exchanges and field-energy partition on actual moving geometries. An initialization result or convergence of a static Fourier field establishes only that part of M2c. The geometry derivative of the point reference is separately named and uses different physics. The first coupled finite-step experiment measures uniform states, a translating helix and oblique Alfvén waves on prescribed periodic meshes. [Finite-step measurements](M2C_SMOOTH_STEP.md#measured-results).

## Shared-face derivative on a smooth branch

Use the exact same archived 27-owner jittered input and every persistent owner vector from the dense-map fixture. Set the prescribed velocity of site i to `[((7i+3) mod 13−6), ((5i+1) mod 11−5), ((3i+2) mod 17−8)]/128`. At time zero and at both endpoints of every central difference, retain every exactly active supporting bisector and full face key. Use half-steps 1/128 through 1/8192, and identify an interval crossing any vertex/support switch as ineligible for a smooth derivative. The registered smooth-branch tests require the reconstructed field, face area vectors, centroids and polygon covariances to agree with rebuilt differences to 1e-7 at the finest eligible step, with second-order decrease above a separately measured reference roundoff floor. Record the local inverse sensitivity and the unscaled differences. Require the differentiated volume-weighted mean identity, fixed-ray transpose and constants to 1e-12 scaled. For the single-owner torus a common translation leaves all shape quantities fixed. At a nonrigid, multiply supported vertex the initial implementation must report an unresolved derivative. An event controller and interval certificate are separate prerequisites for advancing a physical step across a topology change.

## Unequal-wave cubic diagnostic

The original equal-wave divergence decrease stays separately recorded. Before obtaining the diagnostic outputs, fix a zero-mean potential with only its z component nonzero, sin(2πx) sin(4πy), on the same 8³, 16³ and 32³ cubic meshes. Its analytic cell-average field has the centroid curl multiplied by sinc(π/N) sinc(2π/N), where sinc(u) = sin(u)/u. Measure all three independent divergence RMS values, independently recompute the arithmetic face flux from the returned field, and report every successive change. The unequal-wave arithmetic and cell-fit residuals must exceed the previously specified cubic roundoff scale and decrease on both refinements to demonstrate sensitivity. This diagnostic does not amend the registered CF-SPACE verdict.

For the analytic moving-sample control, use A_k = sin(2π c_j) cos(2π c_l), with cyclic axes j and l and each cell's actual centroid c. Differentiate A along the independently computed centroid velocity. Compare Ċ A + C dA/dt with separate endpoint reconstructions of both the sample and polygon. Use the same halving sequence and finest 1e−7 threshold. Archive the full three-epoch face keys, vertex supports, stencil supports and the two endpoint and predicted words for each entry. Report any switched interval separately.

## Localized polynomial pilot

Use the registered radial cutoff with plateau radius 0.2 and outer radius 0.35. The pilot takes two monomials on jitter seed 1 at `8³`, with imposed field (0.3, −0.2, 0.4). Only the z component of A is nonzero. Set it to the cutoff times either `xy` or `xyz`, where each coordinate is relative to the box center and divided by 0.35. Run each monomial in its own two-CPU workflow on the already measured topological shared-face build. The reference field scale is the unit potential divided by the outer radius.

The reference integrates the analytic potential across the independently constructed clipped polygons. The signed sum of these fluxes gives the cell-average curl by the divergence theorem. It uses no reconstructed potential from the Rust operator. A three-node Gauss rule in each Duffy coordinate integrates polynomials on the plateau. An accepted triangle in the transition uses 24 Gauss nodes in each coordinate. Split a triangle into four until it has an error estimate or reaches the stated refinement budget. Treat the flat endpoint intervals of width 1/32 in the normalized squared radius as constant, with the exponential tail retained in the error estimate. For transition triangles, bound the analytic integrand on a radius-1/2 complex disk in each Duffy coordinate. Cauchy's derivative estimate and the Gauss-Legendre remainder on [0,1] bound the truncation. The error estimate includes a binary64 allowance at the polygon and cell stages. [Gauss-Legendre remainder](https://dlmf.nist.gov/3.5.v).

The four reference controls cover the exact plateau moments of all monomials through degree three, independent adaptive integration through the cutoff, periodic chart and orientation invariance, and rejection of an unsupported chart or degree. The pilot reports field error and the three divergence norms. Its pass criteria cover reference uncertainty, the imposed magnetic mean and the independently summed face divergence. The full spatial gate also requires the independent volume reference, all component monomials, both support policies, the point-curl comparator and the registered refinement and divergence measurements.

### Measured pilot

The import preflight resolved four controls and executed zero test methods. All four controls then passed as individual REANA workflows. The quadratic and cubic field pilots both used the original shared-face release binary. Their scaled reference uncertainty was at most $5.02\times10^{-11}$, the volume-weighted imposed field matched to the recorded precision, and the scaled signed face-divergence sums were below $4.2\times10^{-18}$. Independent replay recovered the field errors from the original binary arrays and recomputed the arithmetic-face divergence. [Workflow identities, limits and replay](../../tests/reference/m2c_shared_face_localized/verification.json) · [Raw inputs and measurements](../../tests/reference/m2c_shared_face_localized/localized-polynomial-pilot.tar.gz).

| Potential | Coarse $8^3$ normalized magnetic L1 error |
| --- | ---: |
| Localized xy | 0.98649 |
| Localized xyz | 1.12898 |

These are coarse-grid errors. The finest-grid limit is 0.1. Both the refinement order and the finest error remain to be measured with the two support policies.

### Paired refinement protocol

Extend the two pilot monomials to 8³, 16³ and 32³ cells on jitter seed 1 at the same imposed mean. At each resolution freeze the exact generator words and use the same ordered cell and face metrics for the reference and all four comparisons. Run the topological two-ring fit with its rank fallback and the periodic metric fit of radius four effective cell widths. Apply each support to both the quadratic point curl and the shared-face cell-average curl. Run each resolution, field, reference, operator and support selection in its own REANA workflow. Each scientific workflow requests two CPU threads, 8 GiB and 30 minutes. Guard independently measured topology and cell volumes before using the data.

Evaluate the analytic point curl at each actual volume centroid. For the cell average, cone every oriented polygon triangle to the site of each incident cell in its own periodic image chart. Integrate the independently differentiated cutoff and monomial on each tetrahedron. Inside the plateau, a positive four-point rule is exact through degree two, which includes the derivative of a cubic. Outside the support the integral is zero. In the transition, use fourth- and eighth-order tensor Gauss rules with a Duffy map. Bisect the longest tetrahedron edge when their embedded change exceeds $2 \times 10^{-7}$ of the field scale. Retain the embedded changes and compare each final cell integral against the analytic surface reference. The surface error allowance plus the actual surface–volume difference bounds the recorded volume reference against that oracle.

Keep the reference uncertainty limit of $10^{-5}$ of the field scale. Calculate volume-weighted physical magnetic L1 error against the corresponding point or cell-average target. Require order at least 1.8 on all three resolutions, finest normalized L1 at most 0.1 and strict decrease of all nonzero independent divergence RMS values. Retain the signed face sum, mean and the discrepancy with an independently summed arithmetic-face divergence. The shared-face mean limit is $10^{-9}$ of the field scale. Record the point-fit mean error without modifying its field or selecting cases based on that error.

This first paired ladder follows the two existing monomials on seed 1. The remaining seeds, the full component monomial basis, the regular and Fourier comparisons, and the moving physical gates still require their own measurements.

### Measured volume references

All three quadrature controls passed independently on REANA. The six references for the two localized potentials at 8³, 16³ and 32³ also passed. The largest surface–volume difference plus the surface uncertainty allowance was $1.188\times10^{-8}$ of the field scale against the $10^{-5}$ limit. The uncertainty calculation was replayed from the original point, surface and volume arrays. The observer initially rejected valid receipts when it compared an in-memory exponent tuple with a JSON array. Comparing the serialized case recovered the same six workflow identities and bytes. [Reference results and replay](../../tests/reference/m2c_shared_face_localized/refinement-references/verification.json) · [Raw arrays](../../tests/reference/m2c_shared_face_localized/refinement-references/observed-localized-references.tar.gz).

### Outcome of the eight paired ladders

All 24 native comparisons finished on the same frozen grids as their reference. The native preflight passed format, strict Clippy, release build and corrected test discovery. A separate REANA test matched the metric-supported curl from the imported face moments to the curl from the native geometry, distinguished it from the ring-supported fit and verified the periodic volume-weighted mean. The original preflight used an empty library test namespace. It is retained with the successful rebuild of the same Rust sources. [Build, native control and independent reduction](../../tests/reference/m2c_shared_face_localized/refinement-measurements/verification.json) · [Raw arrays and provenance](../../tests/reference/m2c_shared_face_localized/refinement-measurements/paired-curl-measurements.tar.gz).

| Potential | Curl | Support | Physical L1 order | Relative L1 at 32³ |
| --- | --- | --- | ---: | ---: |
| xy | Shared face | Rings | 0.902 | 23.44% |
| xy | Shared face | Metric | 0.875 | 22.50% |
| xyz | Shared face | Rings | 0.879 | 27.03% |
| xyz | Shared face | Metric | 0.852 | 25.19% |
| xy | Point | Rings | 0.631 | 41.77% |
| xy | Point | Metric | 0.594 | 43.13% |
| xyz | Point | Rings | 0.564 | 46.80% |
| xyz | Point | Metric | 0.528 | 47.86% |

Each ladder fell short of the required order 1.8 and the 10% finest-error limit. All three measured divergence RMS values increased at both refinements in all eight ladders. The shared-face magnetic means and signed arithmetic-face budgets passed. The independent reduction reproduced every verdict from the retained arrays. The localized spatial gate remains open.

### Arithmetic-face diagnostic on the analytic field

Use the same six frozen reference packets and the same metric input words. Apply the independent arithmetic-face divergence to the analytic centroid field and to the independently integrated cell-average field in separate workflows. Add the same imposed mean. Record the signed sum, RMS and adjacent changes at each resolution. This checks how the divergence diagnostic behaves on the prescribed field sampled on these meshes. The original spatial verdict and its thresholds remain in force.

All 12 exact-field cases finished and their arithmetic-face RMS values were independently replayed. Each analytic sequence increased from 8³ to 16³, even though its continuum field is a curl. This establishes that the arithmetic-face diagnostic on these samples can fail strict decrease without magnetic reconstruction. The original reconstructed-field accuracy and divergence verdicts remain failed. The largest scaled signed sum in these controls was $9.72\times10^{-18}$. [Exact-field measurements](../../tests/reference/m2c_shared_face_localized/exact-field-divergence/verification.json) · [Raw diagnostic arrays and workflow receipts](../../tests/reference/m2c_shared_face_localized/exact-field-divergence/original-exact-field-divergence.tar.gz).

| Potential | Analytic sampling | RMS at 8³ | RMS at 16³ | RMS at 32³ |
| --- | --- | ---: | ---: | ---: |
| xy | Centroid | 1.17164 | 2.05598 | 1.59628 |
| xy | Cell average | 0.62302 | 1.20208 | 1.09131 |
| xyz | Centroid | 0.36375 | 0.53334 | 0.42501 |
| xyz | Cell average | 0.20204 | 0.29117 | 0.29142 |

On these fixed grids the generator spacing is at least about $0.7/N$ even with jitter. Each face is at least half the nearest-generator distance from its site. Summing the cones from the site to the faces gives a conservative surface-to-volume bound of $9N$. A uniform vector uncertainty $\epsilon_B$ in the reference therefore changes the arithmetic-face divergence and its volume-weighted RMS by at most $9N\epsilon_B$. For the smallest observed increase, the xyz cell averages from 16³ to 32³, the combined propagated volume-reference uncertainty is below $4.08\times10^{-6}$ compared with the increase of $2.55\times10^{-4}$.

On the same six frozen meshes and fields, evaluate the arithmetic-face operator $D$ independently on the fitted field, the analytic samples, and their difference. Use centroid samples for the point curl and volume averages for the shared-face curl. Compare the original four-width and compact 2.5-width support. Use the volume-weighted inner product and record the terms in

$$
\|DB_h\|_V^2 = \|D B_{\mathrm{ref}}\|_V^2 + \|D(B_h-B_{\mathrm{ref}})\|_V^2 + 2\langle D B_{\mathrm{ref}},D(B_h-B_{\mathrm{ref}})\rangle_V.
$$

The last term can be negative, so a lower raw divergence RMS can accompany a larger reconstruction residual. Verify the independently recomputed reference and fitted arrays against their original arithmetic-face measurements. Keep the existing CF-SPACE verdict alongside this diagnostic.

Both controls and all six matched comparisons passed their arithmetic checks on REANA. The recomputed reference and fitted divergence arrays matched the retained arrays exactly. The cross term was negative in all 24 measured rows. Across all 12 comparisons between the four-width and compact stencils, the compact stencil had a smaller reconstruction residual and a larger raw RMS. For the $32^3$ shared-face xy test, the reconstruction-residual RMS fell from 0.8682 to 0.6656, while the raw RMS rose from 0.5487 to 0.7209. The arithmetic-face diagnostic of the analytic cell averages has RMS 1.0913 on that same mesh. This isolates an effect of applying the discrete face operator to localized samples. [Matched divergence measurements](../../tests/reference/m2c_shared_face_localized/divergence-attribution/verification.json) · [Raw arrays and workflow receipts](../../tests/reference/m2c_shared_face_localized/divergence-attribution/original-divergence-attribution.tar.gz).

### Compact metric support comparison

Keep the same periodic weighted quadratic fit and one Stokes exchange per shared face. In the compact comparison set the search radius to $R_i=(5/2)V_i^{1/3}$ and keep the weight $(1-q)^4$ for $q=|d|^2/R_i^2<1$. The cutoff test compares $|d|^6$ to $(125V_i/8)^2$ in dyadic arithmetic. The selected radius enters both the QR weight bounds and the volume derivative of the weights. Face quadrature and rank criteria follow the original shared-face formulation. A deficient fit rejects. This is a separate, opt-in static comparison for the existing localized accuracy failure.

Compare the compact point and shared-face curls with the same six frozen reference packets, using the earlier error, order, divergence and mean limits. Replay the standard four-width point and shared-face profiles on the first quadratic fixture and compare their output bytes against the original executable. Evaluate the original and compact image cutoffs, the weight-rate calculation across a cutoff and the compact shared-face mean and constant-potential identities before releasing the fit comparisons.

The REANA build passed formatting, strict workspace Clippy, release build and test discovery. Five separate controls passed. Both four-width replays matched the original binary output byte for byte. All 12 compact comparisons finished. The independent reduction reproduced all four ladder verdicts from the retained field arrays. [Measured comparisons and workflow identities](../../tests/reference/m2c_shared_face_localized/compact-support/verification.json) · [Raw inputs, arrays, and receipts](../../tests/reference/m2c_shared_face_localized/compact-support/original-compact-support-study.tar.gz).

| Potential | Curl | Physical L1 order | Four-width relative L1 at 32³ | Compact relative L1 at 32³ |
| --- | --- | ---: | ---: | ---: |
| xy | Shared face | 1.210 | 22.50% | 8.78% |
| xyz | Shared face | 1.225 | 25.19% | 9.87% |
| xy | Point | 0.934 | 43.13% | 22.92% |
| xyz | Point | 0.901 | 47.86% | 25.87% |

Both shared-face comparisons passed the 10% finest-error limit. Their scaled mean errors were zero at the recorded precision, and both signed face budgets passed. All four ladders fell short of the required 1.8 order, and all four failed strict decrease across the three independent divergence RMS measures. The localized spatial gate remains open.

### Reproduction on the quadratic plateau

Use the same localized xy potential. Determine eligibility before inspecting the fitted magnetic fields. For a metric stencil, require its entire search ball to fit in the radius-0.2 plateau. For a topological stencil, require the centroid of every cell reachable within three rings to lie inside the same copy of the plateau. For a cell-average curl, also require both fits on every incident face and every vertex of the cell's polygons to lie inside that plateau. Use the actual imported volumes and face charts for these checks.

There the curl is affine and its volume mean equals its value at the volume centroid. Compare both native samplings against that expression with a scaled $10^{-10}$ tolerance. Record an empty eligible set explicitly. This comparison checks exact reproduction on eligible cells alongside the full-mesh accuracy and divergence verdicts.

The three REANA measurements passed on every eligible cell. At $8^3$ every eligible set was empty. At $16^3$ only the compact point stencil qualified, with two cells. At $32^3$ all six selections had eligible cells. The compact shared-face stencil reproduced the affine field in 73 cells, with maximum scaled error $1.40\times10^{-15}$. The standard metric and topological shared-face stencils qualified in eight and five cells, respectively. [Eligibility, errors and workflow identities](../../tests/reference/m2c_shared_face_localized/quadratic-plateau/verification.json) · [Per-cell masks and errors](../../tests/reference/m2c_shared_face_localized/quadratic-plateau/original-quadratic-plateau.tar.gz).

### Cubic metric reconstruction comparison

On the same six fixtures, keep the exact periodic metric support of 2.5 effective cell widths and its original weights. Fit all twenty monomials through degree three using the scaled QR and its rank and conditioning checks. An unusable stencil rejects. The point comparator recovers the curl at the volume centroid. The shared-face candidate averages each owner's fitted potential over the actual polygon, forms one mean trace, and applies its Stokes exchange with opposite signs in the two incident cells.

For displacement $d$ from the fit centroid to the face centroid, face covariance $C$, and central third moments $M$, the cubic basis value on the face is

$$
\overline{x_i x_j x_k}=d_i d_j d_k + d_i C_{jk}+d_j C_{ik}+d_k C_{ij}+M_{ijk}.
$$

Integrate $M$ analytically over the existing oriented triangle fan. With centered triangle vertices $(0,u,v)$ and uniform positive area measure, the third average uses $(2u_i u_j u_k+2v_i v_j v_k+(u+v)_i(u+v)_j(u+v)_k)/30$. The original metric bytes and the additive third moments have separate identities. With a uniformly conditioned dimensionless fit and a bounded fourth derivative of $A$, the face-average error is $O(h^4)$. On a shape-regular cell the Stokes exchange then gives a third-order local field estimate.

Before releasing the twelve cases, verify the twenty-term fit on literal lifted samples, algebraic face moments, periodic mean and constants, and match the original four-width and compact quadratic examples byte for byte. Measure the registered errors, mean, signed flux and all three divergence RMS values against the same six references. This is a static test of the separately named cubic candidate. Moving adoption requires its own supported derivative, adjoint and coupled checks.

The first REANA preflight stopped at an existing test that still called the former quadratic-only fit API. The repaired build passed formatting, strict workspace Clippy, release build and test discovery. Three Rust and two Python cubic controls passed independently. Both original quadratic tangent controls passed on the repaired binary, and all four quadratic profile replays matched their original native bytes. [Preflight, original failure, and final measurements](../../tests/reference/m2c_shared_face_localized/cubic-support/verification.json) · [Raw receipts and arrays](../../tests/reference/m2c_shared_face_localized/cubic-support/original-cubic-support-study.tar.gz) · [Quadratic tangent replays](../../tests/reference/m2c_shared_face_localized/cubic-support/quadratic-rate-replays.json).

| Potential | Curl | Physical L1 order | Compact quadratic relative L1 at 32³ | Cubic relative L1 at 32³ |
| --- | --- | ---: | ---: | ---: |
| xy | Shared face | 1.464 | 8.78% | 5.44% |
| xyz | Shared face | 1.455 | 9.87% | 5.73% |
| xy | Point | 1.452 | 22.92% | 10.10% |
| xyz | Point | 1.450 | 25.87% | 10.71% |

The independent reduction reproduced all four verdicts from the twelve completed cases. Both cubic shared-face profiles passed the finest-error, imposed-mean and signed-flux checks. Their two finest levels gave adjacent orders of 1.747 and 1.761. The full ladders missed order 1.8, and each divergence RMS increased on the first refinement. All four ladders failed the registered spatial criteria.

### Cubic fit derivative on a smooth branch

For the twenty-term fit, use $u=d/h$ and $\dot u=\dot d/h-u\dot V/(3V)$. Differentiate the corresponding cubic monomials and the zero-extended metric weight. Let $X$ be the normalized design, $W$ the diagonal sample weights and $\ell$ the face evaluation row converted to normalized coefficient units. The derivative of the weights multiplying the fixed sample differences follows from

$$
N z=\ell,\qquad
N\dot z=\dot\ell-\dot N z,\qquad
\frac{\mathrm{d}}{\mathrm{d}t}(WXz)=\dot W Xz+W\dot Xz+WX\dot z,\qquad N=X^\mathsf{T}WX .
$$

Use the stored scaled QR for both solves. The evaluation-row rate includes the physical basis rate and the derivative of its power of $h$. Check all twenty terms on 64 interior sample rows with nonpolynomial values and one row crossing the metric cutoff. Independently rebuild the fits at signed offsets from $1/128$ through $1/1024$ while the query point, samples and volume move. Require the finest difference from the analytic tangent to be below $2\times10^{-7}$ and a decrease by more than 3.5 at each halving. Replay both existing quadratic weight-tangent controls on the same revision. The cubic polygon-moment derivative and the assembled Stokes-map derivative have their own moving checks. [Fit derivative and focused control](../../crates/moving-mesh/src/three_d/fit/rate.rs).

The first cubic derivative control decreased by factors of 4.02–4.09 on refinement. Its error of $1.49\times10^{-6}$ at $1/1024$ exceeded the absolute limit. Both quadratic derivative controls and all three existing cubic controls passed. The build omitted the new selector from its filtered catalog. A separate list-only workflow identified the test on the same compiled binary before the six control workflows ran. [Original results and measured differences](../../tests/reference/m2c_shared_face_localized/cubic-fit-derivative/initial-step-range/verification.json).

Register a distinct smaller-offset comparison with three more halvings through $1/8192$. Keep the production derivative, manufactured samples, query path and existing numerical limits. Apply the absolute error limit to the new finest offset and require the same decrease on every pair. The original $1/1024$ result is recorded in the initial comparison.

The smaller-offset control passed independently on REANA. It reproduced the first four measured differences exactly and reached $2.32\times10^{-8}$ at $1/8192$. The full sequence decreased by factors of 4.00–4.09. The first creation request for this control lost its acknowledgement. Two fresh all-version scans found no allocation, and one reconciled create released the same plan at version one. [Finer-offset results and launch receipts](../../tests/reference/m2c_shared_face_localized/cubic-fit-derivative/verification.json).

### Smooth cubic face moments and Stokes derivative

Use the actual oriented fan in the left generator's moving chart. At each triangle, evaluate the centered cubic monomials with the degree-three rule whose nodes are the centroid and the three permutations of $(3/5,1/5,1/5)$. Their respective weights are $-9/16$ and $25/48$ at each of the other nodes. Use the same barycentric weights for vertex velocities, subtract the face-centroid velocity, and differentiate the monomial and normalized triangle area $q/A$. Retain the checked local offsets and positive weights on thin faces. The static and differentiated moments use the same face order. [Cubic polygon implementation](../../crates/moving-mesh/src/three_d/cubic_moments.rs).

Use the 2.5-width cubic fit for each owner where both sides evaluate their potential on the same lifted face. Restore the free intercept before coalescing repeated images into a real-owner trace $H$. For $\mathbf S=A\mathbf n$, assemble the oriented contribution $\mathbf S\times H a$ and its fixed-sample derivative $\dot{\mathbf S}\times H a+\mathbf S\times\dot H a$. Opposite incidences use one shared contribution. Divide by the actual cell volume and subtract $(\dot V/V) C a$ in the derivative. The Euclidean transpose of the pair uses the same trace weights and both adjacent volumes. [Cubic Stokes implementation](../../crates/mhd-vector-pot/src/operators3/cubic_face_motion.rs).

On the registered 27-generator jittered fixture, require exact vertex-support agreement at the unperturbed epoch and both sides of each half-step from $1/512$ to $1/8192$. Compare third moments to independently integrated anchored triangle monomials. Require an absolute third-moment difference of at most $10^{-12}$ and a nonzero third-moment rate. For the Stokes comparisons use the existing independent static curl, evaluating both fixed and transported samples. Verify $C a$ at the base epoch to $10^{-12}$, and verify $\dot C a$ and $\dot C a+C\dot a$ at the finest half-step to $10^{-7}$ scaled. Require a factor-three error reduction at each halving above the separately measured endpoint roundoff floor. Check each transpose, the differentiated periodic mean, and constant samples to $10^{-12}$, plus bitwise thread reproducibility, stale epoch and velocity rejection, and exact cancellation on the one-cell torus. Replay the existing quadratic smooth endpoint, mean/adjoint and rigid/degenerate controls on the same build.

The REANA build passed formatting, strict Clippy, release build and test discovery. All four cubic controls and all three quadratic regression controls passed in separate workflows. The cubic third moments agreed with the independent integrals to $3.64\times10^{-18}$. At $1/8192$ the third-moment rate error was $6.15\times10^{-10}$. The Stokes derivative errors were $1.64\times10^{-8}$ with fixed samples and $1.22\times10^{-8}$ with the transported samples. All three error sequences decreased by about four at each halving. The base magnetic field differed from the static reference path by at most $3.11\times10^{-15}$.

The two transpose defects were below $4.36\times10^{-16}$. The largest periodic mean defect including the rate identity was $5.56\times10^{-17}$, and the largest constant-field residual was $1.76\times10^{-14}$. Both forward outputs matched bit for bit at one and two threads on the assembled operator. The one-cell periodic exchanges cancelled exactly and the stale geometry and trajectory controls rejected. [Measured derivatives, exact selectors and closed output archive](../../tests/reference/m2c_shared_face_localized/cubic-face-motion/verification.json).

### One-sided cubic Stokes derivative at a Cartesian departure

Extend the Cartesian moment integrals through degree three on the positive rectangles and on the line faces born on each side. The normal velocity inside a rectangle is affine and two Gauss nodes per axis suffice. Along each edge, the active width is the affine envelope split at the exact intersection. The added cubic terms times this width are degree four, so use three Gauss nodes on each segment for those terms. The ten lower-order terms retain their original quadrature and ordering. The oriented moment rates are derivatives per increasing time for either side. [Oriented departure integrals](../../crates/moving-mesh/src/three_d/oracle/product/departure.rs).

Translate the raw oriented moments to the face centroid on the positive polygons. Differentiate the normalization by area and subtract the three terms formed from the centroid velocity and the second central moment. For a face born from a line, multiply one cubic average trace by the signed rate of its area vector. Its integration weights come from the limiting line measure. The derivative of the weights multiplying an area-zero face has zero contribution. Retain the same shared signed incidence, differentiated mean, epoch and trajectory checks, and verify that the caller uses the selected time side. [Cubic Stokes derivative](../../crates/mhd-vector-pot/src/operators3/cubic_face_motion.rs).

Use the registered nonuniform 27-owner Cartesian product with axis locations $(1/8,7/16,13/16)$ and generator speed $(y/8,0,0)$. For each direction compare the raw oriented cubic moments and the fixed- and transported-sample Stokes rates to independent tessellations at signed offsets $h$ and $2h$, with $|h|=1/512$ through $1/8192$. Require the rebuilt positive keys to agree with the predicted persistent and born keys in the moment controls. Verify byte equality of the ten lower-order moment-rate terms with the quadratic routine. Require a scaled one-sided finite-difference error at most $10^{-7}$ at the finest offset and at least a factor-three reduction per halving above 32 times the endpoint ulp bound. Require the base field, tangent transpose, constant samples and differentiated mean to agree within $10^{-12}$. Run each side and comparison separately on REANA and replay the smooth cubic endpoint and transpose controls.

The REANA build passed formatting, strict Clippy, release build and test discovery. All four one-sided controls and both smooth regressions passed in separate workflows. Each direction matched the rebuilt inventory of 81 positive faces and 27 births, and the ten original moment terms matched the quadratic routine exactly. At $1/8192$ the largest cubic moment-rate error was $2.56\times10^{-12}$. The largest scaled Stokes-rate errors were $2.46\times10^{-8}$ for fixed samples and $2.18\times10^{-8}$ for transported samples. The errors decreased by about four on each halving. The maximum measured transpose, constant-rate and differentiated-mean defects were $6.11\times10^{-16}$, $7.28\times10^{-15}$ and $2.53\times10^{-17}$. Coupled evolution through face changes remains a separate requirement. [Both directions, actual REANA selectors and closed archive](../../tests/reference/m2c_shared_face_localized/cubic-cartesian-departure/verification.json).

### Cubic screening diagonal

For a target cell $i$ and real sample owner $j$, sum the signed face area vectors multiplied by the coalesced cubic trace weights to obtain $g_{ij}$. Accumulate the three diagonal entries of $C^\mathsf{T}VC$ as $(g_{ij,l}^2+g_{ij,m}^2)/V_i$ for the two coordinates perpendicular to the input component. Combine all same-owner face terms before squaring. A zero-area birth contributes to the tangent and has zero static weight in this calculation.

On the Cartesian shear fixture, compare the two time sides byte for byte and use the explicit static curl applied to each of the 81 unit potential columns as an independent diagonal reference. Require all measured columns to be active and the maximum relative difference to be at most $10^{-12}$. [Cubic Gram operator](../../crates/mhd-vector-pot/src/operators3/cubic_face_motion.rs).

The separate REANA column check passed for all 81 columns. The two sides agree exactly and the largest relative error against explicit static columns was $2.38\times10^{-15}$. [Build, measured columns and exact workflow receipt](../../tests/reference/m2c_shared_face_localized/cubic-gram-diagonal/verification.json).

### Coupled cubic candidate

Select `MagneticReconstruction3::PeriodicMetricCubic` in the periodic Heun solver. The candidate uses the 2.5-width cubic shared-face map, its matched derivative and the coalesced static rows for the screened correction. Quadratic metric fits of radius four cell widths supply the potential and gauge derivatives alongside the existing gas reconstruction. Arrival uses the past-side derivative and the next step uses the future-side derivative at the same Cartesian state. Cubic checkpoints carry their own format identifier and rebuild the selected stage before comparing the recorded witness. The oblique-wave example exposes `shared-face-cubic-event-step` and `shared-face-cubic-event-window` with distinct output headers.

On the existing 27-owner Cartesian split fixture, initialize the travelling oblique wave just before the root. Advance to it and take the next certified interval. Require the corrected potential to match the past-side replay to $2\times10^{-15}$ and the future-side substitution to differ by more than $10^{-12}$. Require exact checkpoint reconstruction at the root and a field difference below $10^{-12}$ against independent static cubic integration at the root and the next endpoint. The quadratic control must differ by more than $10^{-6}$. The ledger's summed magnetic energy changes must match the endpoint difference to $10^{-12}$. In a separate workflow apply the independently assembled cubic face actions, adjoint and Gram diagonal to the screened solution and require a nonzero solve with relative normal residual at most $10^{-9}$. Replay the quadratic arrival, parallel-coupled stage, and smooth/one-sided cubic kernel controls against the same source. These short integration controls precede the full coupled physical qualification.

The measured two-interval wave passed across the Cartesian split. The corrected potential agreed with the past-side replay to $8.67\times10^{-19}$, and the future-side substitution changed it by $2.49\times10^{-9}$. The stored cubic field agreed with independent static integration to $1.11\times10^{-16}$, the root checkpoint reconstructed byte for byte, and the summed magnetic energy ledger agreed with the endpoint difference at recorded precision. The separate screened solve took 13 iterations and had an independently evaluated relative normal residual of $8.62\times10^{-12}$. The REANA build passed formatting, strict Clippy, release build and test discovery. Both coupled controls, the quadratic arrival control, the legacy parallel stage control and all three Cartesian cubic operator replays passed in separate workflows. Full coupled physical and original spatial qualification remain open. [Coupled build, raw outputs and workflow receipts](../../tests/reference/m2c_shared_face_localized/cubic-coupled-cartesian/verification.json).

Both smooth cubic derivative and transpose replays then passed in separate workflows on the same executable. [Smooth replay receipts](../../tests/reference/m2c_shared_face_localized/cubic-coupled-smooth/verification.json).

### Certified irregular time and frame comparison

Use the literal 27-generator jittered fixture and the previously registered cubic-moment velocity formula. Initialize the travelling oblique Alfvén wave with its integrated total conserved state and $\gamma=5/3$. Advance to $1/512$ in code units. Use the `shared-face-cubic-affine-heun` command for 1, 2, 4, 8 and 16 equal timesteps. At four timesteps repeat with the prescribed boosts $(2,-1,1/2)$ and $(10,7,-3)$. Use `shared-face-cubic-affine-rk4` for 32 and 64 reference timesteps. Each selection runs independently on REANA with two CPUs and 4 GiB. Both integrators check the entire affine path and the rebuilt supports at represented stages. RK4 shares the immutable operator epochs at its common midpoint and endpoint. It independently rebuilds each trial state, flux and screened solve.

Compare the first forward predictor with the matching RK4 time and the accepted state with the same final time. Use volume-weighted relative errors in magnetic field, centroid potential and all material integrals. Require both reference runs to agree within $10^{-10}$ in the fixed wave scales and require the least-squares temporal orders to reach 1.8 above that reference uncertainty. At matched endpoints remove the exact common boost from the recorded mesh positions, momenta and energy, then apply the registered $10^{-8}$ frame limit. Replay the five total gas budgets and all three cellwise magnetic energy transfers. Require the signed and sum-absolute endpoint magnetic-energy discrepancy from the refined same-spatial-ODE result to be at most $10^{-3}$ of the initial magnetic energy. Retain all measured errors and failed limits. The recorded absolute and reference-relative divergence measurements remain separate from this temporal check.

Before releasing the nine short cases, check that insufficient path inventory preserves the cubic checkpoint, that ordinary RK4 rejects the irregular path without a certificate, and that the certified RK4 and existing Heun controls advance with positive pressure and density. This short campaign tests smooth time and frame behavior at one spatial size. The full qualification also requires low-beta, spatial, and event-resolved comparisons.

The original nine actual native runs all stopped with the quadratic fit-support guard. Both RK4 sequences reached the first quarter of the window, with 8 and 17 accepted timesteps out of 32 and 64. The binary and all four release controls had passed. [Original and partial native outputs](../../tests/reference/m2c_shared_face_localized/cubic-affine-time-frame-incomplete-8aa6f605b0/verification.json).

For the cubic coupled selector, the raw quadratic fits use the fixed four-width metric rule. The weight of each row is $w=\max(1-q,0)^4$, where $q=|d|^2/(16V^{2/3})$. At the cutoff the row contribution and its first three derivatives vanish. Adding or removing that row therefore changes the stored list while preserving the weighted fit across a regular, full-rank neighborhood. Allow this list change within the cubic selector. Continue to require the same cell owners, face charts and certified vertex supports, and build a conditioned fit at every actual stage.

Using the original 27-owner trajectory, bracket the observed sample transition between $16/32768$ and $18/32768$. Rebuild the Voronoi mesh and four-width fit at each point, check exact vertex supports and bisect a changing sample key 14 times. Hold all sample values fixed. Require the largest scaled difference in the fitted value, gradient and Hessian to decrease by a factor exceeding 1000 and fall below $10^{-8}$. After this control and the original four controls pass, repeat the same nine case inputs with the repaired binary. The original nonpassing run remains part of the evidence.

The cutoff control passed at owner index 16. The scaled jet difference fell from $4.77\times10^{-6}$ to $2.91\times10^{-10}$ in the final $3.73\times10^{-9}$ bracket. The four regression cases passed separately on the same rebuilt source. [Cutoff measurements and frozen control receipts](../../tests/reference/m2c_shared_face_localized/cubic-affine-donor-cutoff/verification.json).

All nine repaired executions reached the prescribed time. Each reproduced the entire retained output prefix of its original refused run byte for byte. The independent boost comparison passed, with a largest normalized discrepancy of $6.46\times10^{-14}$ against $10^{-8}$. The largest sum-absolute endpoint magnetic-energy discrepancy was $2.13\times10^{-9}$ of the initial magnetic energy against $10^{-3}$. All nine budget, positivity, mean and solve checks passed.

The independent temporal verdict failed. Observed predictor orders were 1.999 for the field, 1.998 for the potential and 1.999 for the conserved state. The accepted endpoint estimates were 1.046, 0.869 and 1.940, respectively, against the 1.8 requirement. The two RK4 potential references also differed by $1.02\times10^{-9}$ at the final time against $10^{-10}$. Their difference through half of the interval stayed below $1.47\times10^{-11}$. The retained intermediate states place the larger temporal discrepancy in the second half of the interval. [Independent verdict, states and receipts](../../tests/reference/m2c_shared_face_localized/cubic-affine-time-frame/verification.json) · [Original prefix replay](../../tests/reference/m2c_shared_face_localized/cubic-affine-time-frame/original-prefix-replay.json).

### Directional least-squares upwind candidate

The linear potential donor selects its side by the sign of $\boldsymbol b_i\cdot d_j$, where $\boldsymbol b_i$ is the centroid velocity relative to the auxiliary fluid velocity and $d_j$ points from the centroid to face $j$. On an irregular stencil the derivative's coefficient for that face can be nonzero at this geometric tie. A finite difference between the two reconstructed traces then changes the rate discontinuously as the donor switches.

Let $L_j$ be the physical gradient coefficient acting on the difference between face sample $j$ and sample zero. Use $w_j=\boldsymbol b_i\cdot L_j$ for $j>0$, and $w_0=-\sum_{j>0}w_j$. The opt-in `DirectionalUpwind` selector uses the neighboring trace where $w_j$ is positive and the local trace where it is negative. The transport is the sum of those signed coefficients times the selected traces relative to the receiver potential. The contribution from a switching face tends to zero as its own coefficient approaches zero. This also preserves a constant potential and uses the existing raw potential reconstruction and timestep bound. The new checkpoint format pins the transport, magnetic, face and correction selections.

On the literal jittered fixture construct a crossing of the geometric donor signal for sample zero with nonzero $w_0$ and all other geometric signs fixed. Compare the measured historical jump with $w_0$ times the two trace values' difference. Require an absolute error below $10^{-6}$ and a measured historical jump above $10^{-3}$. Require a directional-rate difference below $10^{-6}$ across that same perturbation and exact zero with a constant potential. Independently verify the directional checkpoint round trip.

Run the legacy 64-step RK4 case with passive donor records from half time through the endpoint. Each row retains the owner and full face key, the geometric donor signal, the effective derivative weight and the two traces' difference. Compare its science output with the original 64-step RK4 result. Locate actual donor switches with this trace before interpreting the observed time orders. Run the new donor on the exact same nine selections, reference resolutions, fields and boosts using `shared-face-cubic-directional-heun` and `shared-face-cubic-directional-rk4`. Apply the previously recorded temporal, boost, energy and reference limits with an independent reviewer. Each native run uses two CPUs and 4 GiB.

The first REANA build stopped at two unqualified calls to the checkpoint decoder. The corrected build passed formatting, strict Clippy, release build and exact test discovery. All seven independent controls passed. Across the manufactured donor switch, the old rate jump was $1.1454\times10^{-1}$ and the new rate difference was $3.53\times10^{-9}$. The checkpoint round trip preserved all selected methods.

The passive trace reproduced every original science byte after removing the added records and normalizing the trace header. It recorded both incidences of all 210 faces at each of the 33 accepted second-half times. One geometric donor switch was bracketed between steps 48 and 49. The effective coefficient was about $1.53\times10^{-3}$ across that bracket, and interpolating the trace gave an estimated rate jump of $1.15\times10^{-5}$.

All nine directional-upwind cases passed the independent budget, positivity, mean, solve and energy-ledger checks. The endpoint orders were 1.935 for the magnetic field, 1.925 for the potential and 1.940 for the conserved state. All predictor orders exceeded 1.998. The largest resolved reference difference was $1.79\times10^{-11}$ against $10^{-10}$. Both boosts passed, with a largest normalized discrepancy of $1.07\times10^{-13}$. The largest sum-absolute endpoint magnetic-energy discrepancy was $2.57\times10^{-9}$ of the initial magnetic energy. The short 27-cell irregular travelling-wave fixture passes its registered time, frame and partition gates. The strict irregular-mesh divergence requirement and the broader coupled moving qualification remain open. [Independent verdict and exact source identities](../../tests/reference/m2c_shared_face_localized/cubic-directional-time-frame/verification.json) · [Native outputs and workflow receipts](../../tests/reference/m2c_shared_face_localized/cubic-directional-time-frame/directional-time-frame-evidence.tar.gz).

### Low-beta directional comparison

Select `travelling-low-beta` with the directional Heun and certified RK4 commands. Repeat the nine registered selections on the same 27 generators, prescribed velocity words, endpoint time and two boosts. Use density one, magnetic permeability one, a unit guide field and transverse amplitude 0.1. Set the analytic pressure to $0.01(1+0.1^2)/2=0.00505$, giving plasma beta 0.01. Integrate the same analytic mass, momentum, total energy and potential as in the original wave with this thermal term. The initial total energy density in the unboosted frame is $0.51+0.00505/(2/3)$. Thermal pressure at each numerical stage follows from the actual cell-average field and conserved state.

The independent reduction verifies that every unboosted case starts from the same cell words. For every cell it removes the prescribed boost and verifies the initial mass and total energy densities within $2\times10^{-12}$ in code units. Report the beta derived from the initial reconstructed field and require it to lie in $(0,0.05]$ on every cell. Apply the existing positive-density and positive-pressure checks to the evolved states and stages. Use the same time-order, reference separation, boost, conservation, geometric and magnetic-transfer limits as for the original directional comparison. In the normalized comparisons use the new analytic total energy density and pressure scales, with the original field, potential and momentum scales. Retain the three divergence measurements.

Run the new initial-energy control and the original seven release controls individually after the immutable format, strict Clippy, release build and discovery gates. Run each physical selection on REANA with two CPUs and 4 GiB, then independently reduce the complete nine-run packet. This comparison covers time accuracy, frame behavior and energy transfer at one spatial size. The spatial and connectivity-change gates remain separate.

For the first connectivity-change control, run the low-beta directional method on the same 27-generator Cartesian split used by the cubic arrival test. Take the two $2^{-15}$ intervals on either side of the split. Compare the arrival to the past-side replay, reject the future-side substitution, rebuild the root checkpoint and evaluate the static cubic field on both sides. Retain the summed magnetic-energy transfer and the inherited geometry and pressure checks. Also require the initial reconstructed beta to lie in $(0,0.05]$ and both stages of each interval to have positive density and pressure, a geometric residual at most $10^{-12}$ and a true solve residual at most $10^{-9}$. Run this as a separate two-CPU REANA control after the immutable build and the smooth low-beta prerequisite.

All eight release controls and all nine physical executions completed. The independent reduction found positive recorded stages, endpoint orders of 1.927 for the magnetic field, 1.937 for the potential and 1.950 for the conserved state. The largest reference difference in the registered temporal norms was $1.91\times10^{-11}$. Both boosts and the magnetic-energy partition check passed. The minimum pressure independently recovered from the retained states was 0.003759. The initial density and total energy checks passed in all nine cases.

The largest initial reconstructed beta was 0.051509, above the registered 0.05 maximum. The low-beta verdict therefore fails at initialization, and its connectivity-change test remains held. To locate the excess, recompute beta from both the solver's field and the analytic volume-averaged field on the same retained cells with identical conserved integrals. Retain the separate thermal-pressure contribution from the magnetic energy difference. [Original nine-run comparison and independent verdict](../../tests/reference/m2c_shared_face_localized/cubic-directional-low-beta-32989a70bc/verification.json).

The independent attribution reproduced the failure on exactly one of the 27 cells. At that owner, the reconstructed-field beta was 0.051509 and the analytic-cell-average-field beta was 0.023340 with the same conserved integrals. The reconstructed magnetic energy density was smaller, which increased the recovered pressure by 0.013075 in code units. Every analytic-cell-average-field beta was below 0.05. This locates the excess in the coarse spatial reconstruction at the initial time. [Cell-by-cell paired attribution](../../tests/reference/m2c_shared_face_localized/cubic-directional-low-beta-attribution-2893aa079e/verification.json).

### Projected low-beta initial field

The separately named low-beta candidate retains each analytic mass, momentum
and total-energy integral. From the same sampled potential, form the defect
between the analytic volume-averaged field and the cell field reconstructed
by the cubic shared-face curl. Apply two screened residual updates to the
initial potential on that geometry. Each update uses the same weighted curl
normal operator as the accepted-stage induction correction. Only the initial
potential changes in this candidate.

The `shared-face-cubic-projected-heun` and `shared-face-cubic-projected-rk4`
drivers use the original nine cases, geometry, boosts and tolerances. The
release control requires the projected field to move closer to the analytic
cell averages while preserving the original integrals. The independent
comparison retains the $0<\beta\leq 0.05$ initial limit and the density,
energy, reference, temporal, boost, and magnetic partition gates. The
connectivity-change test requires its own passing evidence.

All nine controls and all nine projected-initialization cases completed.
The initial beta ranged from 0.01905 to 0.02844, and the lowest
independently recovered pressure was 0.00958. The endpoint orders for the
magnetic field, potential and conserved state were 2.055, 2.050 and 2.100.
The independent temporal, frame and magnetic-energy partition verdicts
passed. The projected profile is the input to the separate Cartesian-root
comparison. [Projected low-beta measurements and verdict](../../tests/reference/m2c_shared_face_localized/cubic-projected-low-beta-96abe3a742/verification.json).

The projected profile also passed the registered Cartesian connectivity
control. The incoming magnetic update agreed with the independently
assembled one-sided result to $4.34\times10^{-19}$. Substituting the
outgoing derivative would have changed that result by $6.54\times10^{-10}$.
The stored field agreed with the curl to $1.11\times10^{-16}$, and the
magnetic energy partition closed at the recorded precision. Beta ranged
from 0.02029 to 0.02578, and minimum pressure was 0.01019. All three
selected REANA controls passed on the same build. This covers the
registered Cartesian change. Longer deforming trajectories and the
strict irregular-mesh divergence gate remain open.
[Cartesian control and original REANA output](../../tests/reference/m2c_shared_face_localized/cubic-projected-low-beta-root-095cdff3a1/verification.json).

### Cubic reconstruction at 2.25 cell widths

Repeat the two point and two shared-face ladders on the original six frozen references. Set the metric radius to $R=(9/4)V^{1/3}$ to reduce the portion of the cutoff transition seen by each fit. The support test uses $R^3=729V/64$ in exact dyadic arithmetic. The twenty-term QR, weights, face moments and mean tests follow the 2.5-width comparison. No lower-order fallback is allowed. Require exact reproduction of the twenty lifted polynomial coefficients on the one-cell periodic control and verify its image inventory. A separate 2.5-width replay of both operators checks the earlier native output words.


The 2.25-width build passed formatting, strict Clippy, release build and four individual Rust controls. Both 2.5-width replays reproduced the native output byte for byte. All twelve narrower-stencil runs completed, and the independent reducer reproduced their four verdicts. The narrow stencil had larger field errors at every measured level in these comparisons. Its fitted orders rose because the coarse errors increased more than the finer errors. [Measured ladders and build provenance](../../tests/reference/m2c_shared_face_localized/cubic-2p25-support/verification.json) · [Raw arrays](../../tests/reference/m2c_shared_face_localized/cubic-2p25-support/original-cubic-2p25-study.tar.gz).

| Potential | Curl | Physical L1 order | 2.5-width relative L1 at 32³ | 2.25-width relative L1 at 32³ |
| --- | --- | ---: | ---: | ---: |
| xy | Shared face | 1.491 | 5.44% | 5.51% |
| xyz | Shared face | 1.500 | 5.73% | 5.91% |
| xy | Point | 1.462 | 10.10% | 10.61% |
| xyz | Point | 1.474 | 10.71% | 11.52% |

Both shared-face finite-resolution errors and mean checks passed. None of the four ladders met the 1.8 order or strict divergence-decrease requirement. The 2.5-width cubic support has the smaller measured field errors.

### Divergence response on the analytic samples

Evaluate the three original divergence operators on each frozen analytic field with its imposed mean. Use both the centroid values and the integrated cell averages. The diagnostic recomputes the original arithmetic-face flux from the same words. In each comparison add a prescribed displacement $B_{\mathrm{scale}}\sin(2\pi x)/4$ to the first field component using each cell's centroid abscissa $x$. Subtract the volume-weighted mean of these increments. This defines a known perturbation of the discrete field samples.

Measure each operator's difference from its own analytic-field diagnostic, including the limiter's response to the injected sample. Require gain between 0.5 and 1.5 and volume-weighted correlation at least 0.75 against $2\pi B_{\mathrm{scale}}\cos(2\pi x)/4$. Use the exact same input geometry for the base and perturbed data. The twelve independent comparisons report the analytic RMS and the signed response. The existing verdicts retain their original definitions.

All twelve REANA comparisons passed the sensitivity test. Across the 36 operator responses, the measured gains ranged from 0.903 to 1.024 and the smallest correlation was 0.985. Each of the twelve analytic-field RMS sequences increased from $8^3$ to $16^3$. This increase occurs when the diagnostic is applied directly to the reference samples, including the cell averages used to assess the shared-face curl. The independent reduction reproduced the metrics from the returned arrays and exactly matched the earlier arithmetic-face samples. [All three operators, both samplings, and the injected-mode responses](../../tests/reference/m2c_shared_face_localized/all-analytic-divergence/verification.json) · [Raw arrays and workflow receipts](../../tests/reference/m2c_shared_face_localized/all-analytic-divergence/original-three-operator-response.tar.gz).

| Potential with analytic cell averages | Divergence operator | RMS at 8³ | RMS at 16³ | RMS at 32³ |
| --- | --- | ---: | ---: | ---: |
| xy | Cell least squares | 0.56543 | 1.06809 | 0.88676 |
| xy | Arithmetic face | 0.62302 | 1.20208 | 1.09131 |
| xy | Limited face | 0.86019 | 1.41823 | 0.93308 |
| xyz | Cell least squares | 0.18584 | 0.24733 | 0.22541 |
| xyz | Arithmetic face | 0.20204 | 0.29117 | 0.29142 |
| xyz | Limited face | 0.28282 | 0.35881 | 0.24602 |

### Matched divergence residual on the original grids

Run the paired reduction on the retained $8^3$, $16^3$ and $32^3$ 2.5-width cubic fits and their independently integrated reference samples. Pair the fitted and analytic rows on the same cells and volumes. For each discrete operator $D$, compare $D(B_{\mathrm{fit}})-D(B_{\mathrm{ref}})$ and report both its dimensional RMS and the volume-weighted RMS after multiplying each cell's residual by $h_i/B_{\mathrm{scale}}$, with $h_i=V_i^{1/3}$. For the limited face diagnostic take the difference of the two independently limited results.

All four matched reductions passed their input and arithmetic checks on REANA. The scaled residual decreased at both refinements for all twelve sequences across two potentials, two samplings and three operators. Each dimensional residual increased from $8^3$ to $16^3$ and decreased from $16^3$ to $32^3$. The scaled result measures reconstruction-induced diagnostic error at the local cell width. The original spatial-order and raw-RMS gates remain open. [Matched reductions and workflow identities](../../tests/reference/m2c_shared_face_localized/paired-divergence-residuals/original/verification.json) · [Retained inputs, reduced results and receipts](../../tests/reference/m2c_shared_face_localized/paired-divergence-residuals/original/matched-residual-evidence.tar.gz).

| Potential with cell-average fields | Divergence operator | Scaled RMS at 8³ | Scaled RMS at 16³ | Scaled RMS at 32³ |
| --- | --- | ---: | ---: | ---: |
| xy | Cell least squares | 0.018769 | 0.015804 | 0.005707 |
| xy | Arithmetic face | 0.020013 | 0.016826 | 0.006159 |
| xy | Limited face | 0.029222 | 0.024856 | 0.008365 |
| xyz | Cell least squares | 0.005881 | 0.003509 | 0.001364 |
| xyz | Arithmetic face | 0.006244 | 0.003840 | 0.001494 |
| xyz | Limited face | 0.008396 | 0.005723 | 0.002073 |

### Finer-grid diagnostic

Extend the 2.5-width cubic comparison to a separately named 16³, 32³ and 64³ ladder to measure the resolved cutoff transition. Keep the same seed, support radius in cell widths, weights, polynomial degree, existing 16³ and 32³ cubic outputs, and imposed mean. At 64³ evaluate the independent surface and volume references for both potentials before the four new fit cases. Bind generator words, actual cell centres and face metrics as in the original comparison. Allocate two CPUs, 16 GiB and up to three hours for each reference, and two CPUs, 16 GiB and up to 30 minutes for each fit. Run each selection independently on REANA.

Both independent $64^3$ references passed. Each used 262,144 cells and 2,070,319 shared faces on the same recorded geometry. The normalized reference uncertainty was bounded by $3.65\times10^{-10}$ across both potentials, below the registered $10^{-5}$ limit. The two reference runs spent 47–50 seconds building geometry and 25–26 minutes on the independent surface and volume integrals. [Reference results and workflow identities](../../tests/reference/m2c_shared_face_localized/finer-grid/references.json) · [Retained reference arrays and receipts](../../tests/reference/m2c_shared_face_localized/finer-grid/finer-reference-bodies.tar.gz).

All four $32^3$ profile replays reproduced their earlier native outputs byte for byte. The shared-face xy replay's first start request lost its acknowledgement. Read-only inspection verified the same unstarted version and all 13 input files, and a single start on its original UUID led to the completed replay. [Original and reconciled start records](../../tests/reference/m2c_shared_face_localized/finer-grid/replay-start-reconciliation/verification.json).

Use the original numerical limits and report the two adjacent orders and the finest-three fit for each potential and sampling. Record the three raw divergence series and the analytic reference on the same grids. The separately reported 8³–32³ verdicts remain the original CF-SPACE evidence.

The analytic diagnostic at 64³ evaluates the existing divergence operators on the newly bounded reference samples. It recomputes the arithmetic-face result independently and repeats the signed compression control. Join the original 8³, 16³ and 32³ data to the finer results by workflow and array digest. For each sampling and operator, report the RMS difference between the reconstructed-field and analytic-field diagnostics. Also report the volume-weighted RMS after multiplying each cell's difference by its cube-root volume and dividing by the fixed field scale. Use the actual difference of the limiter outputs. These measurements quantify the diagnostic error induced by reconstruction on each mesh.

All four finest cubic comparisons and all four analytic-injection controls completed. The independent reduction matched the field errors, divergence diagnostics and verdicts computed from the retained data. Both shared-face ladders exceeded order 1.8 and met the finest 10% field-error limit. Their scaled mean errors were zero at the recorded precision, and the largest signed shared-face sum across the four ladders was $9.11\times10^{-18}$. The limited-face RMS decreased at both refinements for all four ladders. The cell least-squares and arithmetic-face RMS increased from $16^3$ to $32^3$, then decreased at $64^3$. All four ladders therefore fail the registered strict three-operator divergence gate. [Independent reduction, raw arrays and workflow identities](../../tests/reference/m2c_shared_face_localized/finer-grid/verification.json).

| Potential | Curl | 16³–32³ order | 32³–64³ order | Finest-three order | Relative L1 at 64³ |
| --- | --- | ---: | ---: | ---: | ---: |
| xy | Shared face | 1.747 | 2.420 | 2.084 | 1.001% |
| xy | Point | 1.762 | 2.343 | 2.052 | 1.990% |
| xyz | Shared face | 1.761 | 2.350 | 2.056 | 1.106% |
| xyz | Point | 1.819 | 2.325 | 2.072 | 2.141% |

The four paired reductions that include $64^3$ passed their separate input and arithmetic checks. The divergence difference between the fitted and analytic samples decreased on both $16^3$–$64^3$ refinements in each of the twelve potential, sampling and operator combinations, in both dimensional and cell-width-scaled units. At $64^3$ the six shared-face scaled RMS differences ranged from 0.000283 to 0.001747. The registered divergence gate still applies to the raw fitted-field RMS. [Paired finer-grid residuals and receipts](../../tests/reference/m2c_shared_face_localized/paired-divergence-residuals/extended/verification.json).
