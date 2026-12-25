# F02 · Compact magnetic-field transport

The spherical magnetic potential and three axial tubes travel with $\mathbf v=(1,1/2,-1/4)$ in a periodic unit cube. At $t=1$ the center has crossed one full period in $x$. The fields use ideal-MHD code units, zero imposed field and $A_0=10^{-3}$. The registered moving-mesh comparison stores $\mathbf A$ at the volume centroid and $\mathbf B$ as a cell average. [M2c fixture and physical gates](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies)

## Point values

Let $\mathbf d$ be the nearest periodic displacement from $(1/2,1/2,1/2)+\mathbf v t$. For the sphere set $R=1/5$, $\mathbf e=(1,2,3)/\sqrt{14}$ and $q=|\mathbf d|^2/R^2$. Its potential and interior curl are

$$
\mathbf A=A_0(1-q)_+^4\mathbf e,\qquad
\mathbf B=-\frac{8A_0}{R^2}(1-q)^3\,\mathbf d\times\mathbf e
\quad (q<1).
$$

Both fields vanish on and outside the sphere. For each axial tube, $\mathbf e$ is its Cartesian axis, $R=3/10$ and $\mathbf d_\perp=\mathbf d-(\mathbf d\cdot\mathbf e)\mathbf e$. With $r=|\mathbf d_\perp|$,

$$
\mathbf A=A_0(R-r)_+\mathbf e,\qquad
\mathbf B=-A_0\frac{\mathbf d_\perp}{r}\times\mathbf e\quad(0<r<R).
$$

The point curl is undefined on the tube axis and the circular surface. The output keeps the potential and labels these locations `axis` or `surface`, with `null` for the point curl. The integral over a cell crossing either set remains defined because the potential is continuous.

## Cell averages

For a cell of volume $V$ with outward normal $\mathbf n$, the reference uses

$$
\langle\mathbf B\rangle_V=\frac{1}{V}\int_{\partial V}\mathbf n\times\mathbf A\,dS.
$$

Each face is triangulated in the cell's original, unwrapped coordinate chart. The reference includes every periodic support image that can intersect a triangle. Inside the sphere it integrates the degree-eight polynomial exactly using barycentric moments. On crossing triangles, both scalar potentials are convex functions of squared distance. Jensen's inequality gives a lower bound and a secant gives an upper bound. A bounded fourth-order square-root expansion tightens intervals inside the tube away from its axis. The evaluator subdivides triangles until all three components meet the requested absolute width. Exhausting the per-cell budget raises an error.

The volume integral of $\mathbf B$ over the periodic cube is zero. The continuum box magnetic energy $\int |\mathbf B|^2/2\,dV$ is $\pi A_0^2R^2/2$ for each unit-length tube. For the sphere it is

$$
E_B=\frac{256\pi}{3}A_0^2R\int_0^1 u^4(1-u^2)^6\,du.
$$

This gives an independent normalization when comparing the evolved magnetic energy.

### Sampling a solver mesh

The mesh sampler integrates the same surface formula on each oriented face and applies its contribution with opposite signs to the two cells. It uses the stored periodic image to place the face in each owner's chart. Before reporting a field it checks face areas, the vector sum of the outward areas and the volume enclosed by the faces against the stored volume. [Mesh sampler](../../../reana/m2c_compact_mesh.py)

The batched evaluator uses a degree-eight triangle rule inside the sphere. At a tube axis or support edge it refines the triangles and accumulates bounds on the scalar surface integral. Each face uses the tighter of its two cells' volume-to-surface-area ratios to allocate an error budget. Each returned magnetic component must fit in an interval of width at most $10^{-7}$ in code units. The controls include an analytic quarter-disk flux, a triangle intersecting two periodic images, and the box mean on a translated irregular mesh. [Quadrature](../../../reana/m2c_compact_quadrature.py) · [Controls](../../../reana/test_m2c_compact_mesh.py)

## Running the reference

~~~sh
python3 -B -m benchmarks.m2.advection.compact_cell < cells.json > reference.json
~~~

Supply `schema` equal to `openmhd-f02-cells-v1`, `time` between zero and one, and `field` equal to `sphere`, `tube_x`, `tube_y` or `tube_z`. Each element of `cells` has a distinct string `id`, its three-coordinate `vertices`, and `outward_faces` indexed from zero. Supply rational strings for exact fixture coordinates or the original binary64 values for solver coordinates. All vertices of a cell must share a single unwrapped chart spanning at most one period in each direction.

`absolute_width` defaults to `1/10000000` for each magnetic component. `max_triangles_per_cell` defaults to 200,000 triangle evaluations. The output records the centroid potential, the masked point curl, exact volume and centroid, enclosing intervals for the cell-average field, and the actual triangle count. Interval endpoints are rational strings.

Physical F02 acceptance requires an evolved resolution ladder at $8^3$, $16^3$ and $32^3$ after F01 and the geometric conservation checks pass. The targets are smooth-field order at least 1.8, decreasing tube errors, extrema, magnetic energy, topology diagnostics and comoving drift at most $10^{-10}$.

## Measured reference checks

All 11 tests passed in separate REANA workflows. They include independent volume integrals, cells cut by the edge of the support, all three tube orientations, and explicit checks at the tube axis and edge. Eight additional workflows evaluated the sphere and the three tubes at the beginning and end of one crossing. Each used an interior cell and a cell outside the support. Their comoving centroid fields and cell-average intervals matched exactly between times 0 and 1. [Executed tests and workflow identities](../../../tests/reference/m2c_compact_fields/ded4e17440/index.json)

For those cells the widest magnetic component interval was $2.94\times10^{-39}$ for the sphere and below $5.00\times10^{-8}$ for every tube, against the requested absolute width of $10^{-7}$. The periodic box magnetic energies in code units were $2.15092\times10^{-7}$ for the sphere and $1.41372\times10^{-7}$ for each tube. These are analytic endpoint measurements. The moving-solver transport errors require a physical evolution. [Sixteen cell snapshots and exact bounds](../../../tests/reference/m2c_compact_fields/ded4e17440/endpoints.json)

The mesh sampler passed nine independent controls. Eight further REANA workflows compared it with the original rational reference on all 16 archived cell snapshots. The two methods' component intervals overlapped for every cell. [Workflow records and inputs](../../../tests/reference/m2c_compact_fields/3d5f3a2dd0/index.json)

At the final analytic time, eight workflows sampled each field on both a Cartesian and a jittered $8^3$ tessellation. The Cartesian mesh had 1,536 shared faces and the jittered mesh had 4,063. The widest magnetic component interval across all eight cases was $1.09\times10^{-8}$, below the requested $10^{-7}$. The volume-weighted box integral enclosed zero in every component. These measurements establish reference accuracy for the ensuing transport comparisons. [Per-mesh widths, flux bounds and face counts](../../../tests/reference/m2c_compact_fields/3d5f3a2dd0/measurements.json)

## One-box evolution and its acceptance measurements

The sphere and each of the three tubes use the same native two-stage Heun transport as F01. Each case initializes the potential at the actual volume centroids, uses zero imposed magnetic field and advances to $t=1$. A fixed mesh, a mesh translating with the flow, and a mesh undergoing the prescribed transverse shear each use the regular grid and the three registered irregular generator sets at $8^3$, $16^3$ and $32^3$. This gives 144 independent crossings and 48 three-resolution comparisons. Each crossing requests two CPU threads, 8 GiB and two hours. Physical release follows the F01 transport and moving-mesh geometric-conservation gates, both recorded under [release prerequisites](#release-prerequisites). [Case matrix](compact-campaign.json) · [Native transport entry point](../../../reana/m2c_compact_transport.py)

The native endpoint retains the original per-cell centroids, volumes, potential, initial and final discrete magnetic fields, and all three divergence measurements. The reference samples the final geometry after the solver finishes. The point curl has a separate region array for the tube axis and surface. The magnetic error uses the **cell average everywhere**, including every cell cut by the tube edge or axis.

For cell $i$, let $[L_i,U_i]$ be the componentwise reference interval, $b_i$ the evolved field, and $V_i$ the measured volume. The smallest vector distance to the reference box is the norm of $\max(L_i-b_i,0,b_i-U_i)$ taken componentwise. The largest distance uses $\max(|b_i-L_i|,|b_i-U_i|)$. Their volume-weighted averages enclose the dimensional vector $L_1$ error $E_N$. For the sphere the lower bound of $\tfrac12\log_2(E_8/E_{32})$ must reach 1.8. For each tube the upper error bound at each finer resolution must lie below the preceding lower bound. Comoving runs also require both discrete potential and field drifts to be at most $10^{-10}$ at all three resolutions. [Error bounds and comparison rules](compact_diagnostics.py)

For topology, the measurement follows connected cells with $\mathbf A\cdot\mathbf e$ above half its continuum peak in the specified gauge. Traversing a shared face adds its recorded integer periodic image. A closed path with a nonzero net image winds around the box. The output records the volume, cell count, winding axes and number of independent winding directions for each component. It evaluates the same threshold on the translated analytic potential and reports transverse potential, magnetic extrema and total magnetic energy alongside the continuum energy. A connected clump that merely crosses the periodic seam can have zero winding.

The per-case reviewer checks the original workflow inputs and output hashes, decodes the native endpoint, replays the step log, reconstructs both periodic geometries from the released generators, and re-evaluates the magnetic intervals, point masks and diagnostics. The three-resolution reducer checks common field, motion, mesh, source and executable identities and retains each original case and review workflow. [Case review and ladder reduction](../../../reana/m2c_compact_review.py)

All 18 transport controls passed individually on REANA. Thirteen checked the compact-field driver and measurements, including seam crossings and true periodic winding, error intervals, rejection of malformed native output, and the three-resolution convergence decisions. Five exercised the Fourier transport functions shared with F01. The import workflow resolved all 18 methods and checked the 144-case matrix. The physical crossing campaign required F01 transport and geometric conservation, now recorded under [release prerequisites](#release-prerequisites). [Test results and workflow identities](../../../tests/reference/m2c_compact_fields/3b5f79f30a/index.json) · [Original inputs, logs and service records](../../../tests/reference/m2c_compact_fields/3b5f79f30a/transport-controls.tar.gz)

Use the shared preparer for the 144 physical crossings. It packages each selected field, mesh, motion and resolution with the measured binary and declares the five outputs used by the independent case reviewer. [Prepare the one-box workflows](EVOLUTION.md#prepare-the-one-box-workflows)

### Registered transport profile compatibility

The shared crossing driver now passes the selected F01 transport arguments and geometry option to compact-field crossings. The independent compact-field reader matches the original binary header against that transport profile and uses both options when checking a resolution ladder's lineage. Selections with neither option retain the historical input format.

All 28 compatibility controls passed in individual REANA workflows. The import preflight resolved 14 compact-field, 10 shared transport and four single-tessellation methods. The marked transport fixture accepted its matching native header, rejected cross-profile headers, and the ladder reader rejected mixed transport or geometry choices. Physical release of the compact sphere and tubes follows F01 qualification. [Compatibility controls and workflow IDs](../../../tests/reference/m2c_compact_fields/6fc232f21a/profile-controls.json) · [Source, logs and exact outputs](../../../tests/reference/m2c_compact_fields/6fc232f21a/profile-controls.tar.gz)

To stage the measured low-dissipation candidate's F02 inputs, use the explicit preparation profile.

~~~sh
python3 scripts/prepare_m2c_transport.py F02 results/f02-low-dissipation-inputs \
  --transport low-dissipation-point-v1
~~~

This command packages the measured executable, the compatibility-tested driver and the single-tessellation geometry choice. It writes 144 named case directories and their plan. The physical campaign follows the registered F01 prerequisite.

REANA passed all nine preparation controls, then staged and independently checked the complete 144-case low-dissipation plan. The receipt links each selection to its uploaded input hashes and its build and import records. The public staging log masks the server's workspace path and preserves the original log hash in the receipt. [Candidate plan](../../../tests/reference/m2c_compact_fields/7e877d8069/candidate-plan.json) · [Portable staged inputs](../../../tests/reference/m2c_compact_fields/7e877d8069/candidate-inputs.tar.gz) · [Preparation results and workflow receipts](../../../tests/reference/m2c_compact_fields/7e877d8069/profile-preparation.json)

### Release prerequisites

On 1 December 2026 the owner recorded both registered F02 prerequisites for this candidate. F01 is satisfied within the scope of the separately named qualification `openmhd-f01-periodic-kinematic-low-dissipation-v1`. The incremental/GCL design prerequisite is delimited to the kinematic one-box path. That path moves centroid point potentials with two Heun stages on a fresh periodic tessellation and carries no conservative volume integral, so no swept-volume correction enters it. Its moving-mesh evidence is the M02 shear, with a minimum Heun GCL order of 2.9979, the S-CENTROID and S-CDOT moving-geometry measurements, and the eight deforming F01 ladders on the same shear. M02 measured GCL defects only for 64 and 512 cells up to time 0.1. The coupled increment and GCL scheme remains unreviewed and is now a C01 prerequisite.

The 144 crossings were released as independent REANA workflows. [Release prerequisites](../../../tests/reference/m2c_compact_fields/7e877d8069/release-prerequisites.json) · [F01 qualification](../../../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/f01-qualification.json)

## Measured F02 campaign

The prescribed periodic release ran all 144 original inputs at
`low-dissipation-point-v1` with `single-tessellation-v1`. REANA recorded
133 finished workflows and eleven failed. At the 2 December 2026
09:37 UTC snapshot, 129 case outputs had passed independent endpoint
review. Of 48 three-resolution ladders, 22 tube ladders and the rigid regular
sphere ladder passed, nine sphere ladders failed the order check and 16
remained incomplete.
Each of the eleven failed evolutions was a deforming 32³ case. Their
backend durations were 7,203–7,206 seconds against a 7,200-second limit.
The last recorded accepted model times ranged from 0.696 to 0.957.
[Workflow identities, decisions and exact output hashes](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/index.json) ·
[Original independent reports and partial-run timing audit](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/review-results.tar.gz).

On the same day three more independent endpoint reviews passed after
submission recovery. The recovery started one previously created
review and submitted two reviews whose original requests left no
workflow. All three used the original finished simulation UUIDs and
byte-matched inputs. This brings the measured snapshot to 132 passing
endpoint reviews, 25 passing tube ladders, one passing rigid regular
sphere ladder, nine failing sphere ladders and 13 incomplete ladders.
[Recovered review identities and verdicts](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/tube-review-recovery-results.json) ·
[Original and recovered submissions with raw review outputs](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/tube-review-recovery-evidence.tar.gz).

<!-- replay: python3 tables.py spheres -->

| Failing sphere families | Reviewed ladders | Lower bound on observed order | Required order |
| --- | ---: | ---: | ---: |
| Fixed | 4 | 0.727–0.789 | 1.8 |
| Rigid comoving | 3 | 1.606–1.622 | 1.8 |
| Deforming | 2 | 0.742–0.746 | 1.8 |

The four fixed and two deforming sphere ladders increased their field
error from 8³ to 16³. All three rigid comoving ladders decreased at both
refinements and kept the discrete potential and field fixed. Their
convergence shortfall is therefore present with exact comoving
transport. [Original ladder records](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/index.json).

### Separating spatial reconstruction and transport

Nine REANA replays used the original binary on the archived endpoint
geometries. The first diagnostic revision stopped at the byte-digest
check. The corrected revision verified its import and a single replay
before processing the other eight. It reproduced every archived
magnetic field word and applied the same linear curl $C$ to the exact
centroid potential and to the error in the transported potential.
The sum of these two fields reproduced the original to roundoff.
[Replay source, original failure receipts and measured fields](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/review-results.tar.gz).

<!-- replay: python3 tables.py split -->

| 32³ sphere mesh | Total field error | Curl error with exact potential | Field error due to potential transport |
| --- | ---: | ---: | ---: |
| Fixed, regular | 36.50 | 4.74 | 34.12 |
| Rigid, original seed | 10.15 | 10.15 | <0.001 |
| Deforming, original seed | 40.88 | 8.92 | 36.09 |

Entries are volume-weighted vector $L_1$ norms in $10^{-6}$ code units.
The total and exact-potential comparisons use the same interval for
the analytic magnetic cell average. The transport column is the norm
of $C(A_{\mathrm{evolved}}-A_{\mathrm{exact}})$. The independently
measured squared $L_2$ cross term records the interaction between the
two error fields. [Numerical intervals and cross terms](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/index.json).

![Measured total error, curl error and transport contribution across 8³–32³ for fixed, rigid and deforming 3D meshes](../../../docs/images/m2c_moving/f02-sphere-error-split.png)

[Figure source](plot_f02_error_split.py).

On the fixed regular grid, Fourier analysis of the retained fields
assigns 94% of the squared transport-induced magnetic error at 16³
and 99% at 32³ to phase and polarization differences. The comparison
uses the discrete curl of the exact centroid potential as its reference.
[Fixed-grid spectral measurements](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/index.json).

### Fixed-grid timestep sensitivity

Three additional REANA workflows used the same binary and fixed geometry.
The 8³ replay used the original 99 accepted timesteps and reproduced the
complete native output byte for byte. Doubling the number of steps gave
the following field errors at the same endpoint.

<!-- replay: python3 tables.py halved -->

| Fixed regular sphere | Original magnetic error | Half-timestep error | Endpoint field change |
| --- | ---: | ---: | ---: |
| 8³ | 108.92 | 109.01 | 1.00 |
| 16³ | 133.73 | 134.18 | 3.34 |

All entries use the $10^{-6}$ scale above. The magnetic errors increased
by 0.09% and 0.34%. On these two meshes, the field change from halving the
timestep was at most 2.50% of the original error. The fixed-grid results
support investigating spatial transport dispersion. The independent
rigid-mesh comparison calls for a more accurate spatial curl.
[Fixed-grid timestep results](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-time-results.json) ·
[Original native replays and step journals](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-time-evidence.tar.gz).

### Spatial reconstruction and transport probes

A cubic shared-face reconstruction used the 48 nearest real centroid
samples in each face chart. It fitted a scaled degree-three polynomial
and integrated it over the original polygon using a cubic-exact
triangle rule. The same area-average potential contributed to the two
oriented owner incidences. REANA checked a manufactured cubic integral
and measured the three original rigid sphere meshes separately. The
cubic reconstruction reached order 2.575 and reduced the 32³ field
error by 79.1% with the exact comoving centroid potential. The
largest weighted fit condition number was 9.75.

A second probe on fixed Cartesian cells transported the original
potential over the original accepted timestep sequence. Each step
reconstructed the departure point with six local samples per axis
and quintic interpolation. The original shared-face curl recovered
the endpoint field. This reduced the 32³ error by 50.4%, with order
1.257 against 1.8. The result directs further work toward spatial
transport accuracy on fixed and deforming meshes.

<!-- replay: python3 tables.py probes -->

| Probe | 8³ magnetic error | 16³ magnetic error | 32³ magnetic error | Conservative order |
| --- | ---: | ---: | ---: | ---: |
| Cubic shared face, rigid original seed | 75.22 | 15.59 | 2.12 | 2.575 |
| Quintic characteristic transport, fixed regular | 103.53 | 81.09 | 18.12 | 1.257 |

All entries use the $10^{-6}$ scale above. These comparisons each
cover a single mesh family and preserve the original verdicts.
[Measured probes, controls and workflow IDs](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/spatial-probe-results.json) ·
[Probe source and original arrays](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/spatial-probe-evidence.tar.gz).

An additional six independent REANA replays used the same cubic rule on
the two fresh jitter seeds. Their conservative orders were 2.564 and
2.593, and their 32³ errors were 2.142 and 2.134 in units of $10^{-6}$.
Together with the original seed, the measured cubic reconstruction
covers all three rigid jittered sphere families. The comparison uses
their original zero-drift centroid potentials and actual polygon
geometry. [Additional seed controls, intervals and original workflows](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/rigid-jittered-probe-results.json) ·
[Cell arrays and exact script](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/rigid-jittered-probe-evidence.tar.gz).

### Back-and-forth transport compensation

The fixed-grid probe evaluates a forward step, returns the result to
the original centroid chart and adds half the return error to the
starting sample before the final forward step. The three transfers
use the same local interpolator. This tests reduction of accumulated
interpolation damping at the original 8³–32³ timestep schedules.
Separate REANA controls verified polynomial moments and exact
constant and integer translation. Both compensated comparisons
retained the original shared-face curl.

<!-- replay: python3 tables.py compensated -->

| Fixed regular sphere | 8³ magnetic error | 16³ magnetic error | 32³ magnetic error | Conservative order |
| --- | ---: | ---: | ---: | ---: |
| Original low-dissipation transport | 108.92 | 133.73 | 36.50 | 0.789 |
| Compensated quintic | 115.33 | 91.85 | 13.14 | 1.567 |
| Compensated seventh-degree | 110.02 | 67.66 | 8.33 | 1.862 |

The seventh-degree probe crossed the 1.8 sphere order threshold on
this mesh family. Its finest absolute error fell by 77.2%, and its
coarsest error rose by 1.0%. The first quintic 8³ submission had an
uncertain create response. Two independent post-request inventories
confirmed that the original base had no workflow, and the recovered
submission used the same staged input hashes and version-one name.
[Compensated transport results and provenance](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/compensated-probe-results.json) ·
[Source, workflow receipts and original fields](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/compensated-probe-evidence.tar.gz).

### Fixed jittered calibration

For the fixed jittered mesh, the departure interpolation used a
degree-five polynomial anchored at the target owner's stored centroid
value, with 80 neighboring periodic samples. The same geometry
supported both directions of the back-and-forth correction. The first
manufactured control had five distinct coordinates per axis, which
cannot distinguish all degree-five modes. Its replacement used six
coordinates per axis and passed exact polynomial reconstruction.

The two original-seed evolutions exposed severe instability in the
unbounded interpolation. Their endpoint errors were 2.17 at 8³ and
$3.83\times10^9$ at 16³ in code units. The corresponding original
errors were $1.09\times10^{-4}$ and $1.34\times10^{-4}$. The largest
sum of absolute interpolation weights, including the anchor
coefficient, grew from 2.06 to 2.28. These results rule out advancing
that profile to a 32³ crossing.
[Executed controls, failure history and measurements](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-unbounded-results.json) ·
[Exact source and output arrays](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-unbounded-evidence.tar.gz).

A second revision bounded each completed interpolation update by the
previous values of its donor samples and the anchor. Its 8³ and 16³
endpoints both stayed inside the original component ranges. The field
errors were $2.70\times10^{-4}$ and $1.06\times10^{-3}$, respectively
2.47 and 7.94 times the corresponding original errors.
[Bounded control and measured comparisons](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-bounded-results.json) ·
[Exact source and output arrays](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-bounded-evidence.tar.gz).

The next probe used the four centroid images of each departure
tetrahedron. A manufactured REANA control reproduced a linear field
at an interior and a boundary point and exercised both donor bounds.
The evolution applied back-and-forth compensation and restricted each
update to the four donors' component ranges. The bound was active in
21,556 cell updates at 8³ and 287,770 at 16³.
[Linear control and measured comparisons](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-tetrahedral-results.json) ·
[Exact source, REANA receipts and output arrays](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-tetrahedral-evidence.tar.gz).

The quadratic probe estimated each donor gradient from the 24 nearest
periodic owners. A correction along each of the six tetrahedron edges
cancels the interpolation error for an exact quadratic. The executed
manufactured control had zero error in the original and the translated
periodic chart. Each replay retained the original mesh, total crossing
time, step count and stationary curl. It subdivided the crossing time
uniformly and clipped each completed update to the initial component
ranges.

<!-- replay: python3 tables.py tetrahedra -->

| Fixed jittered sphere | 8³ magnetic error | 16³ magnetic error |
| --- | ---: | ---: |
| Original low-dissipation transport | 109.13 | 133.82 |
| Bounded four-donor compensation | 124.14 | 145.35 |
| Quadratic tetrahedron | 96.57 | 97.30 |
| Compensated quadratic tetrahedron | 115.55 | 92.28 |

Entries are in $10^{-6}$ code units. At 16³ the two quadratic variants
reduced the original magnetic error by 27.3% and 31.0%. The direct
variant's error increased slightly on refinement. Compensation lowered
the field error by 20.1% between the two tested resolutions. It
triggered the range clamp in 31.0% and 34.9% of 8³ and 16³ cell
updates, respectively.
[Quadratic control and four measured replays](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-quadratic-tetrahedra-results.json) ·
[Exact source, receipts and arrays](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-quadratic-tetrahedra-evidence.tar.gz).

The same compensated source at 32³ gave a magnetic error of
$40.5804\times10^{-6}$, 2.92% above the original at that resolution.
The conservative 8³–32³ order was 0.755 against the registered 1.8
requirement. The finest potential error also rose by 30.6%. This
comparison covers the fixed original jitter seed.
[Finest result and measured order](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-quadratic-fine-results.json) ·
[Exact source, geometry lineage and finest output](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-quadratic-fine-evidence.tar.gz).

### Characteristic pullback from the initial samples

A separate endpoint reference reconstructs a periodic cubic spline
$S$ from the original stored centroid potential. It solves
$S(x_i)=A_i(0)$ and evaluates $S(x_i-U)$ at time one, using the
prescribed uniform velocity $U=(1,1/2,-1/4)$. A REANA control checked
the four literal spline weights on a half knot, exact periodic
chart translation and coefficient recovery from a jittered cloud. The
three fixed-mesh solves met their residual limit in 15–18 iterations.
The archived native curl then gives the cell field on the original
geometry.

<!-- replay: python3 tables.py pullback -->

| Fixed jittered sphere | 8³ magnetic error | 16³ magnetic error | 32³ magnetic error | Conservative order |
| --- | ---: | ---: | ---: | ---: |
| Original low-dissipation transport | 109.13 | 133.82 | 39.43 | 0.734 |
| Spline pullback and original curl | 98.28 | 52.15 | 10.10 | 1.641 |
| Same spline pullback and cubic shared-face curl | 77.27 | 16.36 | 2.123 | 2.593 |

Entries are in $10^{-6}$ code units. The finest potential error fell
by 99.82% and the magnetic error from the original curl by 74.38%.
The endpoint shift is an integer number of
auxiliary lattice cells at all three resolutions. The reference
samples the stored initial field once and measures the time-one
error for this prescribed translation. The report includes the
maximum excursion from the initial component range.
[Control, measured errors and solve residuals](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-spline-pullback-results.json) ·
[Exact source, original geometry lineage and output arrays](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-spline-pullback-evidence.tar.gz).

Three additional REANA replays used the same saved spline potentials
and original polygons with the independently controlled cubic
shared-face reconstruction. The 32³ magnetic error fell by 94.6%
relative to the original crossing. The combined endpoint diagnostic
exceeds the 1.8 order requirement on this fixed original jitter seed.
[Combined control, intervals and provenance](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-cubic-pullback-results.json) ·
[Exact shared-face source and three output arrays](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/fixed-jittered-cubic-pullback-evidence.tar.gz).

### Fractional displacement on fixed and deforming meshes

Six further REANA cases use $t=3/5$, where all three components of
$NUt$ are fractional at all three resolutions. The fixed and shearing
cases use byte-identical initial centroid samples at each resolution.
The deforming cases rebuild the Voronoi polygons from the original
generator velocities and evaluate the characteristic at the actual
volume centroids. The largest displacement at 32³ was 0.05190 box
lengths. The analytic cell means are integrated independently on
each rebuilt geometry with a maximum component interval width of
$7.65\times10^{-9}$ across the six cases.

<!-- replay: python3 tables.py shared -->

| Original jitter seed at $t=3/5$ | 8³ magnetic error | 16³ magnetic error | 32³ magnetic error | Conservative order |
| --- | ---: | ---: | ---: | ---: |
| Fixed | 68.14 | 16.66 | 2.259 | 2.457 |
| Prescribed shear | 73.11 | 16.39 | 2.225 | 2.519 |

Entries are in $10^{-6}$ code units. Applying the same cubic curl to
the exact centroid potential gives a 32³ error of $2.120\times10^{-6}$
on both geometries. The volume-weighted norm of the curl of the
potential error is $2.09\times10^{-7}$ on the fixed mesh and
$1.75\times10^{-7}$ on the deforming mesh.

The independent divergence uses the arithmetic mean of the two
adjacent magnetic cell fields on each oriented polygon. Its
volume-weighted RMS rises on the first refinement and falls on the
second, reaching $6.91\times10^{-4}$ and $6.87\times10^{-4}$ at 32³.
The volume-weighted magnetic mean is within $10^{-21}$ per component
there. The 32³ half-peak potential sets each have one component with
zero winding. Each case retains the energy, extrema and analytic
level-set comparison alongside the raw arrays.
[Fractional phase measurements and workflow identities](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/sphere-fractional-spline-cubic-results.json) ·
[Exact source, field arrays and analytic enclosures](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/sphere-fractional-spline-cubic-evidence.tar.gz).

### Cubic reconstruction with one fit per cell

The cellwise variant fits one cubic per centroid. For each shared
polygon it integrates the two incident polynomials using the right
owner's periodic image. Their arithmetic mean supplies one shared
face value and one equal-and-opposite curl exchange. REANA controls
checked translated cubic triangle moments, a constant field, equal
distance stencil selection on a Cartesian lattice, and the literal
interior cell average of the curl of $A_z=x^3$.

<!-- replay: python3 tables.py cellwise -->

| Original jitter seed at $t=3/5$ | 8³ magnetic error | 16³ magnetic error | 32³ magnetic error | Conservative order | 32³ reconstruction time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed | 67.40 | 12.04 | 1.204 | 2.903 | 35.69 s to 7.19 s |
| Prescribed shear | 73.62 | 11.55 | 1.082 | 3.044 | 35.01 s to 6.97 s |

Entries are in $10^{-6}$ code units. Each case replayed the facewise
field byte for byte and timed three paired evaluations on the same
geometry and spline samples. The reconstruction timings include
stencil fitting, integration and scatter. The median speed ratios
range from 4.24 to 5.13. The 32³ errors fell by 46.7% and 51.3%
relative to the facewise fits. The 8³ shearing error rose by 0.70%.
These endpoint results support a trial of the cellwise operator in a
staged kinematic evolution.
[Timing samples, controls and observed field errors](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/sphere-fractional-cellwise-curl-results.json) ·
[Exact source and output arrays](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/sphere-fractional-cellwise-curl-evidence.tar.gz).

### Native staged characteristic pilot

The opt-in `openmhd-f02-characteristic-cellwise-v1` example fits a
periodic cardinal cubic spline $S$ to the initial centroid potential.
The fit solves the irregular sampling problem with a separable periodic
tridiagonal preconditioner on the auxiliary lattice. Each accepted mesh
epoch uses the world centroid $c_i(t)$ and prescribed constant flow $U$.
For harmonic field $B_h$ and reference velocity $V$, the stored potential
and gauge offset are

$$
a_i(t)=S(c_i(t)-Ut)+t\big[(U-V)\times B_h\big],
\qquad
g(t)=t(V\times B_h).
$$

The native operator fits a cubic on each centroid stencil, integrates its
moments on the actual polygon fans and applies one shared curl exchange.
A deforming epoch carries its source and target time, the owner rows and
the face fans. The driver records the input digest and native receipt for
each accepted epoch. The independent reviewer rebuilds those inputs and
recomputes the final analytic enclosures and field measurements from the
observed output.
[Native example](../../../crates/mhd-vector-pot/examples/m2c-characteristic-box.rs) ·
[REANA driver](../../../reana/m2c_characteristic_box.py) ·
[Trajectory and output review](../../../reana/m2c_characteristic_review.py).

The first two frozen builds passed formatting and stopped at strict
Clippy. The fixes give each weighted-fit column its own allocation
and check the complete shared metric record before assembling the
cubic map. [Original terminal build records](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-build-attempts.json).
On the corrected snapshot `c3887037aa`, REANA passed formatting, strict
Clippy, the release build and compile-only test discovery. The observed
Linux binary and test catalog are retained with their frozen source and
workflow records.
[Build results](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-build-results.json) ·
[Binary and build evidence](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-build-evidence.tar.gz).

Two original compact-driver controls passed on the updated Python
entry point. They exercise imposed-mean rejection and retention of
partial output after an interrupted evolution.
[Compatibility executions and log hashes](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-compatibility.json).

All six native controls passed on separate REANA workflows. The
three Rust checks cover the periodic spline and literal triangle
moments. The epoch driver preserved the imposed harmonic field
within $1.22\times10^{-14}$, reproduced the prescribed gauge
offset exactly, and rejected an incoming frame with a stale source
time after one accepted epoch. At $t=3/5$ on the deforming $8^3$
mesh, the native field and the independently measured spline and
cellwise curl differed by at most $3.91\times10^{-18}$ in the
magnetic field and $1.06\times10^{-17}$ in mean-face divergence.
[Control results](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-control-results.json) ·
[Control inputs and artifacts](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-control-evidence.tar.gz).

Ten pilot crossings on the original jitter seed reached time 1 in
six equal stages. Ten separate REANA reviewers reproduced the
geometry frames and the volume-reference comparisons. The largest
stage mean-field residual was $1.84\times10^{-19}$. The largest
comoving discrete potential and field drifts were $1.15\times10^{-15}$
and $1.02\times10^{-14}$, respectively.

<!-- replay: python3 tables.py pilot -->

| Pilot pair | $8^3$ magnetic $L_1$ | $16^3$ magnetic $L_1$ | Two-resolution order |
|---|---:|---:|---:|
| Fixed sphere | 79.57 | 11.11 | 2.841 |
| Comoving sphere | 79.46 | 10.40 | 2.933 |
| Deforming sphere | 72.08 | 11.48 | 2.650 |
| Deforming axial tube $z$ | 46.87 | 31.22 | 0.586 |

Errors are in $10^{-6}$ code units. The tube gate uses a strict
decrease in the enclosed error at each refinement. Both other axial
orientations also completed the deforming $8^3$ crossing.
The four measured pairs support extending those families to $32^3$
with the same profile.
[Pilot results and reviewer decisions](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-pilot-results.json) ·
[Saved fields, stage records, and review artifacts](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-pilot-evidence.tar.gz).

#### First complete characteristic ladders

Four $32^3$ crossings and their separate REANA output reviews
completed with the same binary and six-stage schedule. Independent
ladder workflows applied the registered enclosure rules to the original
$8^3$ and $16^3$ outputs and the new finest outputs.

<!-- replay: python3 tables.py characteristic -->

| Original jitter seed | $32^3$ magnetic $L_1$ | Lower bound on three-resolution order | Registered result |
|---|---:|---:|---|
| Fixed sphere | 1.053 | 3.1200 | Pass, order at least 1.8 |
| Comoving sphere | 1.059 | 3.1144 | Pass, order and discrete drift |
| Deforming sphere | 1.056 | 3.0466 | Pass, order at least 1.8 |
| Deforming axial tube $z$ | 14.960 | 0.8237 | Pass, strict decrease at both refinements |

Errors are in $10^{-6}$ code units. The largest $32^3$ stage mean-field
residual was $1.33\times10^{-18}$. On the finest comoving sphere the
potential drift was $1.87\times10^{-15}$ and the magnetic field drift was
$3.51\times10^{-14}$ against the $10^{-10}$ bound.

![Measured magnetic error for three sphere motions and the deforming axial tube at 8³, 16³ and 32³](../../../docs/images/m2c_moving/f02-characteristic-refinement.png)

[Convergence decisions and workflow identities](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-fine-results.json) ·
[Saved finest fields and review artifacts](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-fine-evidence.tar.gz) ·
[Figure source](plot_characteristic_refinement.py).

#### Complete characteristic campaign launch

The full characteristic campaign uses all 144 registered selections
and carries forward the 14 independently reviewed pilot crossings.
The other 130 selections have distinct REANA workflow IDs and the same
two-thread, 8-GiB, two-hour envelope as the original campaign. The initial
submission recorded 129 verified starts and one lost start response.
Two fresh observations found the original workflow still created with
zero jobs. After all 22 uploaded inputs matched byte for byte, the same
UUID started and entered the queue.
[Verified workflow identities](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-campaign-launch.json) ·
[Frozen selection and launch evidence](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-campaign-launch-evidence.tar.gz).

F02 remains open against the registered sphere and tube rules. C01
physical evolution is gated on F02 and the coupled-stage review.
[Coupled-stage review](../../../docs/galaxy/M2C_C01_STAGE_REVIEW.md).

#### Scoped characteristic qualification

The named profile `openmhd-f02-periodic-kinematic-characteristic-v1` passed all 144 registered periodic sphere and
tube crossings and all 48 three-resolution comparisons on REANA. The corpus
contains 130 new runs with separate independent reviews and 14 carried cases
with matching workflow identities. The conservative sphere orders range
from **3.008–3.183** across 12 families. All 36 tube families decrease on both
refinements. The fixed fresh-A axial-z reduction used a separate workflow
with the original 32 input and specification bytes. The archive retains the
original pending allocation alongside the measured recovery.
The qualification covers prescribed kinematic transport for the
registered fixed, comoving and deforming meshes. The coupled C01 trajectories
follow this measured scope. [Qualification](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-qualification.json) ·
[Measured results](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-campaign-results.json) ·
[Workflow and reduction receipts](../../../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-campaign-evidence.tar.gz).
