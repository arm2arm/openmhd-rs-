# Oblique Alfvén wave reference

The [C02 specification](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies) prescribes a circularly polarized travelling wave and a standing wave in a periodic unit cube. This reference supplies point values at the moving cell centroid and volume averages over the cell's actual polyhedron. Both quantities matter on an irregular mesh.

The [B01 opening diagnosis](../../../tests/reference/m2c_oblique_wave/opening-divergence-20261220/README.md)
explains why the compact curl improves magnetic accuracy while increasing
the raw divergence on the 8³ grid. It bounds the accuracy attainable at
the earlier arithmetic-face divergence for any field on those cubes.

## Fields and conserved quantities

Use code units with $\mu_0=1$, $\rho=1$, $p=0.1$ and $\gamma=5/3$. Let $\boldsymbol k=(1,2,3)$, $\boldsymbol n=\boldsymbol k/\sqrt{14}$, $\boldsymbol e_1=(2,-1,0)/\sqrt5$ and $\boldsymbol e_2=\boldsymbol n\times\boldsymbol e_1$. The transverse amplitude is $a=0.1$, and the parallel velocity $u$ is zero for the travelling wave and one for the standing wave. The common endpoint is $T=1/\sqrt{14}$.

$$
\theta=2\pi[\boldsymbol k\cdot\boldsymbol x+\sqrt{14}(1-u)t],\qquad
\boldsymbol b=a(\boldsymbol e_1\sin\theta+\boldsymbol e_2\cos\theta).
$$

$$
\boldsymbol B=\boldsymbol n+\boldsymbol b,\qquad
\boldsymbol v=u\boldsymbol n+\boldsymbol b,\qquad
\boldsymbol A=\boldsymbol b/(2\pi\sqrt{14}),\qquad\phi=0.
$$

In this periodic gauge $\nabla\times\boldsymbol A=\boldsymbol b$. With initial phase zero, the travelling wave rotates from $\boldsymbol e_2$ to $\boldsymbol e_1$ at the origin in a quarter period. The standing wave is stationary at every fixed physical point. A moving cell can still change its average. The total energy density throughout both solutions is

$$
E=\frac{p}{\gamma-1}+\frac{u^2+1}{2}+a^2.
$$

The conserved cell entries are $V(1,\langle\boldsymbol v\rangle,E)$. Thermodynamic pressure remains 0.1. The pressure recovered from cell-averaged velocity and magnetic field includes unresolved fluctuations and is reported separately. The evolved potential is sampled at the geometric centroid in this reference gauge. The volume-averaged potential has its own diagnostic field.

## Fourier integral over a polyhedron

Supply the vertices in a common unwrapped chart and the outward oriented face cycles of a convex cell. The code checks each face is a supporting plane, validates its convex traversal, and pairs every directed edge before integrating. It joins each face triangle to an interior point. Exact signed determinants give the tetrahedron volumes.

For one tetrahedron write $\theta=\sum_{j=0}^3\lambda_j z_j$ in barycentric coordinates after subtracting a common, integer number of turns. On that simplex the mean of the exponential is

$$
\left\langle e^{i\theta}\right\rangle
=\sum_{m=0}^{\infty}\frac{6\,i^m}{(m+3)!}\,h_m(z_0,z_1,z_2,z_3),
$$

where $h_m$ is the complete homogeneous polynomial of degree $m$. This follows by expanding the power and integrating each barycentric monomial. Coincident vertex phases are allowed. For $R=\max_j|z_j|$ the real-axis exponential remainder after degree $m$ is at most $R^{m+1}/(m+1)!$. The code combines this bound with a rational Machin interval for $2\pi$ and rounds each result outward to 128 binary fractional bits. Formation of the physical state vectors from the sine and cosine midpoints uses binary64. A second clock evaluation distinguishes the nominal fraction of the ideal period from the physical time actually represented by the binary64 endpoint.

## Registered reference checks

Run a source-hashed import preflight and each of the ten direct test methods independently on REANA. They cover the analytic simplex integral with coincident phases, separable sinc factors, a skew tetrahedron, periodic chart shifts, closure and orientation errors, pressure from cell averages, phase at a measured time, separation of point and mean samples, the sign of the curl and all eight conservative ideal-MHD residuals. The sign-reversed time derivative must fail the travelling-wave residual check. The central derivative uses a five-point stencil. Its absolute residual limit is $2\times10^{-8}$, and the deliberately reversed residual must exceed 0.1.

After the controls pass, export each solution in its own workflow for an asymmetric cell crossing the periodic seam and a skew tetrahedron. Retain the represented physical time, the symbolic fraction, exact vertices, volume, both harmonic enclosures, centroid potential, volume-mean field, five conserved quantities and pressure diagnostic at $0,T/4,T/2,T$. Require each sine and cosine enclosure to have width at most $2^{-90}$. Each job requests one CPU, 2 GiB and 15 minutes. This benchmark evaluates prescribed analytic states. C02 solver evolution still requires the registered kinematic field tests, coupled uniform state and face-exchange tests, and the full resolution/motion families.

## Measured analytic references

The import preflight, ten individual controls and both analytic exports passed on REANA at revision `a79e223`. In a quarter period, the travelling wave changed the volume-mean field by 0.11855 on the seam-crossing box and 0.11180 on the skew tetrahedron. The standing wave retained the same field at all four sampled times on each fixed cell. All values below use the unit system above. [Travelling-wave samples](../../../tests/reference/m2c_oblique_wave/a79e223d68/travelling.json) · [Standing-wave samples](../../../tests/reference/m2c_oblique_wave/a79e223d68/standing.json).

| Cell | Volume | Initial magnitude of the difference between centroid and volume-mean B | Initial pressure recovered from cell averages |
| --- | ---: | ---: | ---: |
| Seam-crossing box | 15/16384 | 0.01617 | 0.10198 |
| Skew tetrahedron | 31/32768 | 0.02095 | 0.10250 |

The thermodynamic pressure is 0.1 throughout both waves. The recovered pressures include the subcell velocity and magnetic variance in the exact total energy. Across both clocks, both cells and both waves, the widest sine or cosine enclosure was 1.45 × 10⁻²⁹ or less. The retained outputs include all four physical times and their ideal-period counterparts. [Original workflow records](../../../tests/reference/m2c_oblique_wave/a79e223d68/index.json) · [Raw logs and artifacts](../../../tests/reference/m2c_oblique_wave/a79e223d68/evidence.tar.gz).

The first local assembly stopped at the import-only checkpoint after the ten controls finished. Separate checkpoint directories allowed assembly to resume from the original workflow results. The two wave exports then each ran once. To reproduce the table from the retained artifacts, run

```sh
python3 -B benchmarks/m2/alfven/review_reference.py tests/reference/m2c_oblique_wave/a79e223d68
```

## Coupled solver

The `m2c-alfven` executable takes the original generator positions, windings and prescribed mesh velocities in the [motion catalog format](../../../crates/moving-mesh/src/three_d/motion_io.rs). For example, these commands initialize the travelling wave and evolve the standing wave on the supplied periodic mesh with four threads.

```sh
cargo run --release -p mhd-vector-pot --example m2c-alfven -- initial travelling catalog.txt 4
cargo run --release -p mhd-vector-pot --example m2c-alfven -- evolve standing catalog.txt 4 128
```

The final argument of `evolve` sets the timestep cap to $T/128$ in this example. The solver also applies its CFL limit and clips the last step to the common represented time $T=1/\sqrt{14}$. The native smooth-step route accepts rigid motion, noncrossing Cartesian products of moving planes, and intervals with certified fixed vertex supports. A general deforming path needs coverage of interior topology events. The all-pairs periodic builder supports up to 512 owners. The large-geometry profile uses the indexed periodic builder for larger irregular clouds.

The REANA build at `55629f5` passed formatting, strict Clippy, release compilation and test discovery. Three individual controls passed. A 27-cell jittered mesh with affine motion preserved a uniform magnetized state through both stages. An exhausted image budget preserved the last accepted state, and a periodic wrapping control preserved the lifted face supports while rejecting an actual topology change. [Build, individual workflow receipts and output hashes](../../../tests/reference/m2c_oblique_wave/c02-certified-advance-55629f5cb6/verification.json)

Initialization integrates $\rho$ and $\rho\mathbf v$ over each oriented Voronoi cell. For both waves the total energy density is uniform,

$$
E=\frac{p}{\gamma-1}+\frac{v_\parallel^2+1}{2}+0.1^2 .
$$

The solver stores $V_i E$ and samples the potential at the cell centroid. It then recovers pressure using the magnetic field reconstructed by the shared-face curl. This preserves the analytic total energy, including unresolved velocity and magnetic variation inside the cell. The native sampler integrates the sine and cosine on a fan of oriented tetrahedra in each owner's periodic chart. The native controls compare a seam-crossing box and a skew tetrahedron against the independently measured references above. [Sampler](../../../crates/mhd-vector-pot/src/benchmarks/oblique3.rs) · [Solver and reference controls](../../../crates/mhd-vector-pot/tests/m2c_coupled/oblique_wave.rs)

The output begins with the wave, thread count, cap count, final time, EOS, field scale, guide field, reference velocity and conservation scales. `SNAPSHOT` records identify the initial and final times. `CELL` retains the owner, winding, generator, centroid offset, volume, actual conserved state, potential, cleaning scalar, reconstructed field, density, pressure, analytic conserved state, analytic mean field, analytic centroid potential and three independent divergences. `POLYGON` retains every outward face fan in that owner's chart, with its peer and periodic image. `STAGE` records each accepted predictor and corrector with its true solve residual, GCL residual, minimum density and pressure, five gas totals, mean magnetic field, auxiliary origin, gauge offset and signed and absolute magnetic-energy transfers. Floating-point values use their binary64 hexadecimal words. The physical convergence campaign follows F01, F02 and C01. [C02 validation criteria](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies)

### Topology changes inside a timestep

At revision `e557e10`, nine separate REANA selections passed for exact
owner-local face presence and physical clock selection. A face was detected
between two absent endpoints. The controls covered an even-multiplicity
contact, macro endpoints, periodic self images, resource exhaustion, exact
midpoint ties and a positive interval with no admissible stage. The first
preflight's Clippy failure is retained. [Source, runtime and per-case evidence](../../../tests/reference/m2c_oblique_wave/c02-face-topology-e557e10af0/verification.json)

The paired implementation passed three independent REANA controls at
`5180727`. It paired the self images of a wrapping periodic owner, put all
compulsory stages on the actual coupled branch of a 27-cell moving product
mesh, and preserved the shared dyadic step comparison with the smooth
solver. The irregular transient branch still requires calibration and all
coupled refinements before the wave campaign. [Native outcomes](../../../tests/reference/m2c_oblique_wave/c02-paired-events-518072705f/verification.json) · [Geometry and phase certificate](../../../docs/galaxy/CERTIFIED_LINEAR_PATH_EVENT_SPEC.md#owner-local-face-presence-implementation)

### Fixed-mesh initialization campaign

Use the cell-centered cubic lattice of side $N$ and the G02 lattice with independent displacements up to $0.15/N$ per axis. The jitter uses the original SHA-256 counter and seed 20261122. The eight-per-axis calibration binds all 512 owner IDs, position words and windings to the accepted G02 input. Each geometry is shared by the travelling and standing wave. Each wave and mesh combination runs as a separate initialization-only workflow with four threads and 16 GiB. [Catalog generator](fixed_mesh.py) · [G02 geometry archive inventory](../../../tests/reference/m2a_static_geometry/acceptance.json)

Compare each initial state to the circular wave on its physical cell. Require positive density and thermal pressure, full owner and face coverage, finite results for all three divergence operators and the registered normalized mean-field bound of $10^{-9}$. Compare analytic cell volume, mass, momentum and total energy against the stored integrals to $2\times10^{-11}$ per unit volume. Compare centroid potential and the reported analytic mean field to the same absolute tolerance in code units. Reconstruct pressure from the stored energy, momentum and discrete magnetic field at that tolerance. Report the volume-weighted magnetic error separately for the spatial ladder. A single initialization cannot establish its convergence order.

The independent eight-per-axis reference reconstructs every jittered vertex from its three archived G02 supporting planes. It checks each vertex against the exact halfspaces, closes the oriented surface, and compares volume and centroid to the previously measured rational enclosures. The regular reference uses the six exact square faces. Both integrate the oblique Fourier mode over the reconstructed volume before reading native output. Integer arithmetic evaluates the simplex series at 120-bit fixed-point vertex phases. The reference includes the phase-rounding error and a Taylor remainder at most $2^{-98}$, then rounds the harmonic interval outward. A direct control also compares the regular-cell result with the product of three sinc factors.

The comparison checks both outward traversals of every shared polygon, including its periodic image, and compares the solver's conserved state and centroid potential with the independent harmonics. It also reports magnetic error and all three divergence RMS values on the actual cells. [Independent geometry and harmonics](initial_geometry.py) · [Native-output comparison](review_initial.py) · [Sensitivity controls](test_initial_wave.py)

The G02 output for this exact 512-owner jittered mesh recorded 1,907,489,046 predicate operations. Its accepted large-geometry profile allows 2,500,000,000. Use `m2c_smooth_build.py --oblique-wave-large-geometry` to compile and test the wave executable with that existing Cargo feature. The regular cubic case uses the default build. Both profiles retain the same geometry and field comparisons. [M2a geometry acceptance](../../../tests/reference/m2a_static_geometry/acceptance.json)

The regular $32^3$ standing-wave initialization used 852,764 KiB peak resident memory on REANA. The finest registered run uses the large-geometry profile for a complete $64^3$ Cartesian product, with eight threads, 32 GiB and a 12-hour limit. Each axis uses its periodic midpoint planes, and each shared face has two outward incidences. The default product capacity is $32^3$. The all-pairs geometry supports 512 generators. The checkpoint reader uses the product capacity of its executable. [Measured calibration](../../../tests/reference/m2c_oblique_wave/53556f97e7/initial-n32-regular.json) · [Periodic product builder](../../../crates/moving-mesh/src/three_d/oracle/product.rs)

The large-mesh build passed formatting, strict Clippy, release compilation and test discovery. All 33 selected native tests then passed as independent workflows, including the 34,816-cell capacity test and eight spatial controls. Two starts lost their transport acknowledgments. REANA still showed the original workflows as unstarted, and all four uploaded files in each matched their released bytes. Starting those same two UUIDs completed those tests. [Verified build, selectors and results](../../../tests/reference/m2c_oblique_wave/f359b93e52/large-controls.json) · [Original receipts and recovery records](../../../tests/reference/m2c_oblique_wave/f359b93e52/large-controls.tar.gz)

The default native build passed workspace formatting, strict all-target Clippy, release compilation and test discovery. All six wave controls and 19 coupled-solver regressions then passed in separate REANA workflows. Two additional workflows generated the fixed 512-cell catalogs. The jittered catalog reproduced every position word, winding and persistent ID from the accepted M2a input. [Native test results and build commands](../../../tests/reference/m2c_oblique_wave/7a0d20b0ca/native-controls.json) · [Mesh inputs and original workflow IDs](../../../tests/reference/m2c_oblique_wave/1ef448a3a0/fixed-n8-catalogs.json)

### Measured fixed-mesh initial states

Each regular $8^3$ run covered 512 physical cells, 1,536 shared faces and 3,072 outward polygons. The independent reference reproduced every polygon and cell volume exactly. Its largest component difference in the initialized conserved quantities per unit volume was $3.47\times10^{-17}$ for the travelling wave and $1.11\times10^{-16}$ for the standing wave. The field error below compares the actual shared-face curl with the analytic magnetic volume average. The analytic transverse amplitude is 0.1.

| Mesh | Wave | Scaled gas budget error | Scaled mean-field error | Magnetic $L_1$ error / amplitude | Minimum recovered pressure |
| --- | --- | ---: | ---: | ---: | ---: |
| Regular $8^3$ | Travelling | $3.87\times10^{-18}$ | 0 | 0.639285 | 0.103909 |
| Regular $8^3$ | Standing | 0 | 0 | 0.639285 | 0.103909 |
| Regular $16^3$ | Travelling | $2.40\times10^{-18}$ | 0 | 0.132264 | 0.100246 |
| Regular $16^3$ | Standing | 0 | 0 | 0.132264 | 0.100246 |
| Regular $32^3$ | Travelling | $3.78\times10^{-18}$ | 0 | 0.011066 | 0.100206 |
| Regular $32^3$ | Standing | 0 | 0 | 0.011066 | 0.100206 |
| Regular $64^3$ | Travelling | $2.06\times10^{-18}$ | 0 | 0.00074348 | 0.100068 |
| Regular $64^3$ | Standing | 0 | 0 | 0.00074348 | 0.100068 |

The six independent reference controls passed, including replay of a cell from the accepted jittered mesh and rejection of a singular support, reversed face traversal and point-sampled momentum. Each measured row covers time zero. [Regular outputs, both comparisons and resource use](../../../tests/reference/m2c_oblique_wave/53556f97e7/initial-n8-regular.json) · [Native and independent geometry data](../../../tests/reference/m2c_oblique_wave/53556f97e7/initial-n8-regular.tar.gz) · [Independent reference controls](../../../tests/reference/m2c_oblique_wave/53556f97e7/initial-reference-controls.json)

The $64^3$ comparison covered 262,144 cells and both outward incidences of all 786,432 shared faces. The independent reference reproduced every face polygon and cell volume. The magnetic error fell from 63.9% to 13.2%, 1.11% and 0.0743% of the transverse amplitude as the resolution doubled. All eight regular-grid initializations recovered the prescribed volume-mean guide field. The registered C02 convergence decision uses the evolved fields at $T=1/\sqrt{14}$. [Measured $16^3$ fields](../../../tests/reference/m2c_oblique_wave/53556f97e7/initial-n16-regular.json) · [Measured $32^3$ fields](../../../tests/reference/m2c_oblique_wave/53556f97e7/initial-n32-regular.json) · [Measured $64^3$ fields, original artifacts and workflow IDs](../../../tests/reference/m2c_oblique_wave/53556f97e7/initial-n64-regular.json)

![Oblique Alfvén wave on three regular grids at time zero](../../../docs/images/m2c_moving/oblique-wave-initial-fields.png)

The curves show the transverse field along one periodic line. Each error beneath a panel includes every cell in the cube. [Plotting script](plot_initial_fields.py) · [REANA figure and input hashes](../../../tests/reference/m2c_oblique_wave/53556f97e7/initial-profiles-render.json)

### Independent geometry for the finer jittered grids

Three REANA workflows produced the fixed jittered catalogs with 4,096, 32,768 and 262,144 generators at $16^3$, $32^3$ and $64^3$. Each uses seed 20261122 and a maximum displacement of $0.15h$ per axis. The archive contains the original decimal coordinates, persistent IDs, winding and mesh velocity. [Catalog checksums and workflow IDs](../../../tests/reference/m2c_oblique_wave/1ef448a3a0/fixed-jitter-catalogs.json) · [Original inputs](../../../tests/reference/m2c_oblique_wave/1ef448a3a0/fixed-jitter-catalogs.tar.gz)

The C02 generator places one site in every cube of side \(h=1/N\). The reference checks this property on the actual binary64 coordinates. For each bin \(b\) with site \(p_b\) and coordinate bounds \([l_{ba},u_{ba}]\), define

\[
 R^2=\max_b\sum_a\max(p_{ba}-l_{ba},\,u_{ba}-p_{ba})^2 .
\]

Every point in the periodic cube has a generator within \(R\). A point on a Voronoi face therefore lies within \(R\) of both sites that define it. Their separation can be at most \(2R\). The same argument includes edge and vertex contacts. The reference retains the six axial self-image planes and visits every bin whose minimum distance permits a site within \(2R\), including equality. It constructs the bisectors with dyadic integers and walks their intersections with exact rational arithmetic. Each resulting vertex must lie inside the radius bound. This last check also proves that every omitted bisector lies strictly outside the computed polyhedron.

Each owner exports the supporting-plane triples for its vertices, the oriented polygons, volume, centroid and Fourier enclosures. The two owners must reproduce identical rational vertex cycles after translation to the same periodic chart and reversal. Directed 128-bit bounds on the sum of the cell volumes must enclose one. The first full comparison uses all 512 cells of the existing \(8^3\) G02 reconstruction. It checks every polygon, cell volume, centroid and both harmonic enclosures before releasing a finer resolution. [Reference implementation](jitter_geometry.py) · [Whole-mesh checks](jitter_reference.py) · [Regression tests](test_jitter_reference.py)

All six reference controls passed on REANA. They include an exhaustive all-image comparison, exact diagonal contact across three periodic seams, replay of vertex support triples, and rejection of mismatched shared polygons. The full $8^3$ run reproduced the G02 volumes, centroids and oriented polygons in all 512 cells. Every old and new sine and cosine enclosure overlapped. [Test results and import workflow](../../../tests/reference/m2c_oblique_wave/9ed3b34e69/jitter-reference-controls.json)

| Jittered mesh | Cells | Shared faces | Planes per owner, including six self-image planes | Workers | Wall time |
|---|---:|---:|---:|---:|---:|
| [$8^3$](../../../tests/reference/m2c_oblique_wave/9ed3b34e69/jitter-n8.json) | 512 | 4,063 | 45–58 | 4 | 12.6 s |
| [$16^3$](../../../tests/reference/m2c_oblique_wave/9ed3b34e69/jitter-n16.json) | 4,096 | 32,404 | 42–57 | 4 | 99.2 s |
| [$32^3$](../../../tests/reference/m2c_oblique_wave/9ed3b34e69/jitter-n32.json) | 32,768 | 258,850 | 42–59 | 4 | 335.1 s |
| [$64^3$](../../../tests/reference/m2c_oblique_wave/9ed3b34e69/jitter-n64.json) | 262,144 | 2,070,686 | 42–61 | 8 | 3,252.2 s |

At all four resolutions, both owners reproduced the same oriented face polygon after chart translation and reversal, and the sum of the cell-volume enclosures included the unit box volume. The $64^3$ workflow produced 1,884,493,702 bytes of independent cell geometry and Fourier reference data. Its archive inventory gives the part order, sizes and checksums for reconstructing the complete file. [Complete $8^3$ reference](../../../tests/reference/m2c_oblique_wave/9ed3b34e69/jitter-n8.tar.gz) · [Complete $16^3$ reference](../../../tests/reference/m2c_oblique_wave/9ed3b34e69/jitter-n16.tar.gz) · [$32^3$ archive inventory](../../../tests/reference/m2c_oblique_wave/9ed3b34e69/jitter-n32.json) · [$64^3$ archive inventory and original REANA workflow](../../../tests/reference/m2c_oblique_wave/9ed3b34e69/jitter-n64.json)

### Native geometry for irregular periodic meshes

The coupled solver uses the Cartesian-product geometry when the sites fill a product grid and the all-pairs periodic reference for irregular meshes of up to 512 generators. For larger irregular catalogs, the large-geometry build can clip up to $64^3$ generators. The indexed builder bins the original binary64 positions using exact dyadic comparisons in the physical box. It halves the number of bins per axis until every bin contains a site. Within each bin it selects the site with the smallest maximum squared distance to the bin's corners. The largest of those distances supplies the global squared covering radius $R^2$. This construction also works for rectangular periodic boxes and bins containing several sites.

The native builder retains every image within $2R$, including equality, and clips the owner's polyhedron in persistent-ID and image order. It checks all final vertices against $R^2$. Before releasing an exact polygon, it matches the opposite owner's vertex cycle in the same periodic chart. The final canonical face order supplies both incidence signs and all active supporting planes used by the moving-curl derivative. The implementation applies the existing predicate budget per 512 owners and rejects a mesh if it exceeds 65,536 candidate images per owner, 1,048,576 unmatched vertices or 4,194,304 shared faces. The seven regression controls exercise all-pairs comparisons, contacts across periodic seams, clustered catalogs, thread and input ordering, failure modes and the coupled-solver entry point above 512 sites. [Native bin search](../../../crates/moving-mesh/src/three_d/oracle/indexed.rs) · [Exact face pairing](../../../crates/moving-mesh/src/three_d/oracle/assembly.rs) · [Regression controls](../../../crates/mhd-vector-pot/tests/m2c_coupled/irregular_spatial.rs)

The large-geometry build passed all 141 selected REANA workflows, including the seven irregular-mesh controls and ten explicitly selected release-scale tests. On the default build all 15 native tests reported a pass. REANA marked 14 workflows finished and one failed after its workflow service logged a database hostname lookup error. The original failed workflow and its native output are both retained. [Large-geometry results](../../../tests/reference/m2c_oblique_wave/69e5e1d2ea/large-controls.json) · [Default-build outcomes](../../../tests/reference/m2c_oblique_wave/69e5e1d2ea/default-original-outcomes.json)

The affected default-build selector ran again on the same executable and input files. REANA finished the job and the test passed. The 14 original finished workflows and this rerun cover all 15 selectors. [Per-selector results and original failure](../../../tests/reference/m2c_oblique_wave/69e5e1d2ea/default-reconciled-controls.json).

At $16^3$ the indexed build initialized both the travelling and standing waves on the jittered mesh. An independent comparison checked all 4,096 cells and 32,404 shared faces in each state. The maximum relative volume difference was $2.70\times10^{-16}$. Both comparisons recorded zero scaled mean-field error. The volume-weighted magnetic field error relative to the analytic wave was 0.34554 of its amplitude at the initial time. [Initial measurements, native outputs and independent comparisons](../../../tests/reference/m2c_oblique_wave/69e5e1d2ea/initial-n16-jitter.json).

At $32^3$ both waves again passed the independent initial-state comparison on all 32,768 cells and 258,850 shared faces. The magnetic error fell to 0.045491 of the wave amplitude, and both scaled mean-field errors were zero. The largest relative cell-volume discrepancy was $2.84\times10^{-16}$. The endpoint convergence gate applies after one wave period. [Measurements and original REANA workflows](../../../tests/reference/m2c_oblique_wave/69e5e1d2ea/initial-n32-jitter.json)

## Mesh motion and timestep caps for full-period evolution

Each of the eight measured generator catalogs supplies three trajectories. The fixed trajectory preserves every byte of the original catalog. The rigid trajectory gives every generator the same velocity $(2,-1,0.5)$ in the unit periodic cube. The deforming trajectory follows the M02 prescribed shear. For a generator initially at $(x_0,y_0,z_0)$ its constant velocity is

$$
\boldsymbol w=0.05\left(\sin(2\pi y_0),\sin(2\pi z_0),\sin(2\pi x_0)\right).
$$

Only the generator velocity changes. The travelling and standing waves keep their respective laboratory-frame gas and magnetic initial conditions. The input preparer verifies the published parent checksum and original REANA workflow, then preserves each persistent ID, coordinate, winding and sound-speed placeholder. The launcher independently reconstructs the fixed-catalog checksum from the moving input. [Measured parent catalogs](../../../tests/reference/m2c_oblique_wave/1ef448a3a0/fixed-n8-catalogs.json) · [M02 shear definition](../motion/README.md#m02-periodic-shear) · [Input preparer and launch checks](evolution_inputs.py)

At each resolution $N$, both waves have two runs with maximum timesteps $T/(16N)$ and $T/(32N)$, where $T=1/\sqrt{14}$. The solver also applies its CFL limit and clips the last step to reach the same endpoint. These choices give 24 mesh catalogs and 96 physical selections. The convergence analysis compares the two caps separately. Each eventual evolution through $32^3$ requests four threads, 16 GiB and four hours. The $64^3$ runs request eight threads, 32 GiB and twelve hours after calibration. The numerical release requires F01, F02 and C01. On deforming meshes, each accepted step must have a supported geometry path through its entire interval. [C02 gates](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies) · [Native integration and output](../../../crates/mhd-vector-pot/examples/m2c-alfven.rs)

All eight input-preparation controls passed in separate REANA workflows. They cover the parent catalog and coordinate words, the rigid and prescribed shear velocities, and the selection of wave, resource limits and timestep caps. [Control results](../../../tests/reference/m2c_oblique_wave/6b65d5afa4/evolution-input-controls.json) · [Inputs and outputs](../../../tests/reference/m2c_oblique_wave/6b65d5afa4/evolution-input-controls.tar.gz)

REANA prepared all 24 catalogs in separate workflows. Each pairs the original coordinates with a fixed, rigid or shearing generator velocity and records four selections for the standing and travelling waves. The 96 selections are ready for full-period evolution once its prerequisites pass. [8³ inputs](../../../tests/reference/m2c_oblique_wave/6b65d5afa4/motion-n8.json) · [16³ inputs](../../../tests/reference/m2c_oblique_wave/6b65d5afa4/motion-n16.json) · [32³ inputs](../../../tests/reference/m2c_oblique_wave/6b65d5afa4/motion-n32.json) · [64³ inputs](../../../tests/reference/m2c_oblique_wave/6b65d5afa4/motion-n64.json)

For example, the following command prepares the rigid $8^3$ catalog from the published regular mesh. It writes the catalog, its origin, the published index and the four matching selections into a fresh directory. Native execution also requires a qualified binary, build receipt and the released case descriptor.

```sh
python3 -B benchmarks/m2/alfven/evolution_inputs.py prepare 8 regular rigid \
  regular/outputs/catalog.txt regular/outputs/catalog.json \
  tests/reference/m2c_oblique_wave/1ef448a3a0/fixed-n8-catalogs.json prepared-rigid-8
```

### First evolving fixed and rigid wave cases

The scoped C01 qualification released all 16 registered $8^3$ fixed and
rigid cases. These cover both mesh families, standing and travelling waves,
and both timestep caps. Each case has a distinct REANA workflow and the
exact prepared catalog and resource declaration. The frozen independent
wave reviewer resolved the original geometry-reference modules before
the physical jobs were released. The launch archive also retains the
earlier import failure that identified the missing dependency.
Convergence and coupled deforming geometry remain separate gates.
[Verified wave launch and prerequisites](../../../tests/reference/m2c_oblique_wave/c02-n8-fixed-rigid-release-06821edea9/release.json)

The regular fixed and rigid runs at both coarse resolutions finished
their full periods and passed the independent gas-budget, positivity,
mean-field, GCL and projection checks. Both cap choices use the same
verified executable and independent reviewer.

| Resolution | Reviewed runs | Native time per case | Final magnetic error / transverse amplitude |
| --- | ---: | ---: | ---: |
| $8^3$ | 8 | 12.6–47.6 s | 66.7–69.1% |
| $16^3$ | 8 | 152–899 s | 30.4–74.5% |

For the travelling rigid case at the `16N` cap the error rose from 68.7%
to 74.5%. The other families showed smaller errors at $16^3$. All eight
registered regular $32^3$ workflows have verified starts. The
four-resolution ladders will determine the spatial verdict.
[Coarse measurements](../../../tests/reference/m2c_oblique_wave/c02-regular-coarse-06821edea9/coarse-wave-results.json) ·
[Verified $32^3$ release](../../../tests/reference/m2c_oblique_wave/c02-regular-coarse-06821edea9/n32-release.json)

The original rigid standing wave at the $T/1024$ cap reached its full
period on $32^3$ cells. The independent physical review passed. Its final
relative magnetic error was 14.40%, down from 57.65% on the matching
$16^3$ run. A separate fit found that the magnetic mode amplitude fell
from 98.88% of the analytic value to 85.47%, with a final phase lag of
0.0204 radians. The $64^3$ endpoint is still required for the registered
order and finest-error comparisons.
[Full original trace and both independent reviews](../../../tests/reference/m2c_oblique_wave/c02-rigid-standing-1024-06821edea9/verification.json)

All eight regular $32^3$ endpoints passed independent gas budget,
mean-field, positivity, GCL and projection checks. Each cap pair used
the same catalog. The two rigid $T/512$ endpoints used the separate
volume-rounding and screened-solve repair.

| Wave and mesh motion | Relative magnetic error, $T/512$ | Relative magnetic error, $T/1024$ |
| --- | ---: | ---: |
| Standing, fixed | 7.9449% | 7.9449% |
| Travelling, fixed | 15.0297% | 15.0268% |
| Standing, rigid | 14.4036% | 14.4037% |
| Travelling, rigid | 22.2923% | 22.2842% |

The rigid travelling error fell from 74.50% on the matching $16^3$ run.
Halving the cap at $32^3$ changed its error by about 0.008 percentage points.
This motivates the separate spatial face-reconstruction comparison below.
The registered finest-error and convergence gates remain open.
[All eight independently reviewed endpoints and original archives](../../../tests/reference/m2c_oblique_wave/c02-regular32-cap-comparison-20261202/verification.json)

The original travelling and standing rigid $32^3$ runs with the
$T/512$ cap both stopped after 154 accepted steps at time 0.0803872.
The same lowest-ID cell exceeded the normalized GCL limit of $10^{-12}$
with residual $1.1368649077692875\times10^{-12}$. The retained stage
words agree for the accepted clock in both runs. The volume replay
uses that exact history to examine the next step at the registered cap.
[Original failures and accepted stage records](../../../tests/reference/m2c_oblique_wave/c02-rigid-gcl-stop-06821edea9/verification.json)

The independent replay kept the exact periodic product volume equal to
one at both endpoints. With the original leading-bit half-gap conversion,
the rounded volume sum changed by $5/2^{57}$. Dividing by the anchor cell
volume gives $1.1368683772162397\times10^{-12}$, close to the native
rejection. The nearest-even replay gave equal volume sums at the two
endpoints. The product builder now rounds each exact dyadic half-gap to
nearest-even. The native regression uses the original cap word and checks
both Euler and Heun sweeps against the registered $10^{-12}$ limit.
[Both independent replay results](../../../tests/reference/m2c_oblique_wave/c02-rigid-gcl-stop-06821edea9/volume-replay.json)

On the frozen repaired REANA build, both native sweeps had a largest
normalized residual of $6.94\times10^{-18}$ at that step. The dyadic rounding
control and moving-face ledger control also passed in separate workflows.
[Native repair controls](../../../tests/reference/m2c_oblique_wave/c02-gcl-product-79505ab909/verification.json)

The geometry-only cap replay follows the represented rigid positions for
one period at each registered cap, with a shortened final step when needed.
It sums the exported volume words exactly at each endpoint, weighting each
distinct product of axis lengths by its multiplicity. The absolute change
in that sum, divided by the anchor cell volume, measures the residual a
grounded sweep must accommodate. A third calculation rounds the exact
cell volume once to help distinguish length rounding from product rounding.
This replay isolates volume compatibility on the cap schedule. The full
native stages still check the corrected per-cell swept-volume residual and
apply the evolving CFL limit. [Cap replay](review_rigid_volume_precision.py)

Both REANA replays reached the common endpoint. At the $T/512$ cap the
original conversion exceeded the anchor residual limit on 14 intervals.
The nearest-even half-gaps stayed below the limit on both paths, with
largest normalized volume mismatches of $9.09\times10^{-13}$ at $T/512$
and $4.55\times10^{-13}$ at $T/1024$. Rounding each exact cell volume
once gave $4.41\times10^{-13}$ and $2.81\times10^{-13}$ in the
independent calculation. [Both full represented paths](../../../tests/reference/m2c_oblique_wave/c02-cap-volume-8b6617b09e/verification.json)

Independent REANA diagnostics fitted the magnetic field, centroid potential
and velocity to the analytic circular mode at both saved endpoints of all
16 runs. Each fit used volume-weighted complex least squares against the
analytic cell or centroid values already checked in the original review.
The diagnostic retains the amplitude ratio, phase and residual vector RMS.

At $8^3$ the initial magnetic mode had 7.10% of the analytic amplitude.
After one period it ranged from 0.31% to 8.02%. At $16^3$ the initial
ratio was 85.64%, and the final amplitudes ranged from 18.92% to 69.03%.
The $16^3$ phase lag was 0.126–0.209 radians. Amplitude loss accounted for
most of the endpoint error at this resolution. Both timestep caps gave
similar measurements within each family. The final potential amplitude
ranged from 22.09% to 80.58% and the velocity amplitude from 25.30% to 71.21%.
[Fit control and all measured outcomes](../../../tests/reference/m2c_oblique_wave/c02-regular-harmonics-addbe03898/verification.json)

The diagnostic command `m2c-alfven induction-rates WAVE CATALOG THREADS`
exports the initial field and four contributions on each persistent
cell. It records the moving curl, curl of the raw potential derivative,
screened correction per unit time and finite-volume target reconstructed
from the stored stage defect. The state and mesh stay at time zero during
this calculation.

The independent rate comparison first checks that the generator positions,
volumes and both magnetic fields match the already reviewed initial
snapshot bit for bit. It projects each diagnostic rate onto the current
transverse magnetic mode. For the complex field $b=B_2+iB_1$ after
subtracting the guide field, the fitted coefficient is
$\sum_i V_i\dot b_i\overline b_i/\sum_i V_i|b_i|^2$. Its real part is
the initial fractional amplitude rate and its imaginary part is the
phase rate. The reference phase rate includes the prescribed rigid
mesh velocity. The sum of the geometry, raw and screened rates
describes the initial candidate update. The finite-volume target is
reported separately. [Rate comparison](review_induction_rates.py)

All four independent REANA comparisons matched the 4,096 original
initial-state cell records. The geometry term was zero at this instant.
The fractional amplitude rates below are in inverse code time.

| Wave and mesh motion | Raw potential curl | Screened correction | Update | Finite-volume target |
| --- | ---: | ---: | ---: | ---: |
| Standing, fixed | −4.156 | +3.860 | −0.296 | +0.416 |
| Standing, rigid | −4.725 | +2.344 | −2.381 | −1.967 |
| Travelling, fixed | −0.937 | −1.725 | −2.662 | −2.998 |
| Travelling, rigid | −5.827 | +1.045 | −4.781 | −4.638 |

The raw potential curl supplies the largest initial damping in both
rigid cases. The correction offsets some of it. For the fixed
travelling case the correction supplies the larger contribution.
These rates locate the initial error and the full-period measurements
remain the convergence test. Two travelling diagnostics used shorter
names after their first allocations exceeded the client limit and
recorded zero jobs.
[All four comparisons and original receipts](../../../tests/reference/m2c_oblique_wave/c02-initial-induction-40f065e3fe/verification.json)

The command `m2c-alfven induction-donor WAVE CATALOG THREADS` replays the
accepted stage and records the curls of the guide and cleaning source,
electromotive term, distortion and potential transport. It evaluates the
existing low-dissipation point donor with its $31/64$ downstream weight
and recomputes the screened correction against the same physical
finite-volume target. The reader matches the baseline solve and all
initial-state and rate words to the earlier measured diagnostic. It
checks the two raw decompositions and fits each rate to the same mode.
Full-period evolution remains a separate validation.
The coupled raw-rate, baseline predictor and two kinematic regressions
passed on the frozen REANA build. The independent reader passed its
decomposition and changed-transport control.
[Independent donor comparison](review_induction_donor.py) ·
[Five original controls](../../../tests/reference/m2c_oblique_wave/c02-donor-controls-56adcfcd56/verification.json)

All four $16^3$ REANA comparisons reproduced the baseline cell, rate and
solver words. The largest cellwise raw-rate recomposition error was
$1.41\times10^{-15}$. The fractional amplitude rates were

| Wave and mesh motion | Standard transport | Low-dissipation transport | Standard update | Low-dissipation update |
| --- | ---: | ---: | ---: | ---: |
| Standing, fixed | −5.126 | −0.0588 | −0.296 | +0.488 |
| Standing, rigid | −4.826 | −0.0428 | −2.381 | −1.641 |
| Travelling, fixed | −0.000138 | −0.00000145 | −2.662 | −2.662 |
| Travelling, rigid | −4.986 | −0.0480 | −4.781 | −4.017 |

The donor reduces the initial transport damping by about two orders of
magnitude in the rigid cases. The screened correction still drives the
total rate toward the finite-volume target. The fixed standing case
develops initial growth, and the fixed travelling case changes little.
Full-period comparisons must check both wave families.
[Measured terms and original workflow receipts](../../../tests/reference/m2c_oblique_wave/c02-donor-comparison-4aa505c3bb/verification.json)

### Low-dissipation full-period candidate

`m2c-alfven evolve-low-dissipation-point-v1 WAVE CATALOG THREADS CAP_COUNT`
uses the measured compact donor at initialization and reevaluates it on
the Heun predictor and accepted state. The same shared-face physical
fluxes, screening solve, GCL checks and dynamic timestep checks apply.
The benchmark descriptor records `induction_transport=low-dissipation-point-v1`
and the native trace carries the profile in its header. The reviewer
requires both and checks the profile across every resolution in a ladder.
Checkpoint format 2 records the donor and binds it to the rebuilt stage
witness. The ordinary `evolve` command continues to use linear upwind and
its format 1 checkpoint.

The first full-period comparisons use both waves on the registered
regular fixed and rigid catalogs at $8^3$ and $16^3$, with both
timestep caps. Measure the endpoint normalized magnetic error and all
stage checks against the matching linear-upwind runs. The $32^3$ and
$64^3$ refinements follow the calibrated cases. The registered finest-grid
2% error and finest-three order of 1.8 apply to this candidate.

The candidate passed its frozen build and five separate Rust and Python
controls. All sixteen matched coarse pairs completed on REANA and
passed independent checks through a full period. Each pair had
byte-identical initial snapshot records. A separate harmonic fit also
completed for each candidate endpoint.

| Wave and cap | Grid | Linear upwind error | Compact donor error |
| --- | ---: | ---: | ---: |
| Rigid standing, $T/128$ | $8^3$ | 69.00% | 73.82% |
| Rigid travelling, $T/128$ | $8^3$ | 68.67% | 64.14% |
| Fixed standing, $T/256$ | $16^3$ | 30.38% | 23.79% |
| Fixed travelling, $T/256$ | $16^3$ | 63.157% | 63.157% |

These are relative magnetic errors on the registered endpoint cells.
At both timestep caps, the donor reduced the $16^3$ fixed standing error
to 23.79%, increased both $8^3$ standing-wave errors, and left the
$16^3$ fixed travelling error near 63.15%. That travelling wave retained
31.30–31.31% of the analytic magnetic amplitude.
The finest-grid convergence gates remain open.
[Complete matched cohort and harmonic fits](../../../tests/reference/m2c_oblique_wave/c02-complete-evolved-donor-pairs-56ad9683a4/verification.json) ·
[First four comparisons and original controls](../../../tests/reference/m2c_oblique_wave/c02-first-evolved-donor-pairs-56ad9683a4/verification.json)

Independent harmonic fits measured 77.77% of the analytic amplitude on
the compact donor's $16^3$ fixed standing wave, compared with 69.03% on
the original. The $16^3$ fixed travelling case retained 31.30% in both
profiles. At $8^3$ the rigid travelling mode retained 7.07% with the
compact donor and 0.32% with linear upwind. Its final phase error fell
from 0.947 to 0.272 radians at the $T/128$ cap.
[Matched phase and amplitude fits](../../../tests/reference/m2c_oblique_wave/c02-first-evolved-donor-harmonics-56ad9683a4/verification.json)

### Quadratic reconstruction of conserved cell averages

The separately named `quadratic-cell-averages-v1` compares the physical
face flux on the same initial gas, magnetic field and mesh. It fits the five
conserved gas densities and the three reconstructed volume-mean magnetic
components. For a cell with centroid displacement $d$ and central covariance
$K=J/V$, a quadratic with owner mean $\bar Q_i$ predicts the sample average

$$
\bar Q_i+g_i\cdot d+\frac12 H_i:(dd^\mathsf{T}+K-K_i).
$$

The fit uses the existing periodic owner/image rows, weights of $1/|d|$,
and the interval-checked pivoted QR. Each shared face supplies its centroid
and surface covariance. The two recovered primitive traces feed one Riemann
solve whose gas and completed-induction fluxes enter the existing shared
exchange. If either recovered trace has invalid density or pressure, both
traces use limited linear reconstruction for that face. The smooth-wave
review checks the original physical bounds and counts every such fallback
at both Heun evaluations. It requires zero fallbacks for this comparison.

The first comparison uses `m2c-alfven induction-quadratic-cell-averages-v1`
on the four reviewed regular $16^3$ fixed and rigid catalogs. It measures
the initial finite-volume amplitude and phase rates and the response of the
screened curl, using the original trace to verify all initial cells. The
`evolve-quadratic-cell-averages-v1` selection reports the same physical
diagnostics through a full period. The C02 order and finest-error thresholds
also apply to this separately selected reconstruction.
[Cell-average fit](../../../crates/moving-mesh/src/three_d/fit/average.rs) ·
[Physical stage](../../../crates/mhd-vector-pot/src/moving3/stage.rs)

The independent reader passed its analytic rate control and both profile
and fallback controls. The first native build stopped on the Clippy check
for repeated vector capacity. The revised fit allocates each QR column
separately. The reader inputs have identical bytes across that revision.
[Original build and reader receipts](../../../tests/reference/m2c_oblique_wave/c02-face-preflight-history-20261202/verification.json)

The revised REANA build passed formatting, strict Clippy, release
compilation and test discovery. Three separate tests passed. They cover
exact quadratic face averages with varying cell covariances, a changed
shared physical flux with byte-identical restart, and the original compact
donor restart.
[Revised build and test receipts](../../../tests/reference/m2c_oblique_wave/c02-quadratic-face-controls-661fe267b4/verification.json)

All four independent comparisons reproduced their original 4,096 initial
cell records. The traces used zero fallbacks. Each measured phase-rate error
fell, and the magnitude of the finite-volume amplitude rate rose in every
case. The rates and phase-rate errors below are in inverse code time.

| Wave and motion | Limited linear target | Quadratic target | Limited linear phase error | Quadratic phase error |
| --- | ---: | ---: | ---: | ---: |
| Standing, fixed | +0.416 | +0.535 | 2.998 | 2.493 |
| Travelling, fixed | −2.998 | −3.859 | 3.141 | 0.756 |
| Standing, rigid | −1.967 | −2.746 | 2.873 | 1.915 |
| Travelling, rigid | −4.638 | −5.926 | 3.021 | 0.182 |

The travelling-wave target damping increased by 28.8% on the fixed mesh and
27.8% on the rigid mesh. The opt-in profile remains a measured comparator.
[Native traces, independent review and paired original rates](../../../tests/reference/m2c_oblique_wave/c02-quadratic-face-rates-661fe267b4/verification.json)

The separately named `compact-cell-averages-v1` uses that quadratic fit for
the Hessian. For each immediate neighbour, it subtracts
$\tfrac12 H_i:(dd^\mathsf{T}+K-K_i)$ from the difference between the two
cell averages. The existing face-area-weighted linear fit supplies the
slope from those corrected samples. The reconstructed owner mean and wide
Hessian are retained. The same shared-face solve and fallback checks
apply. The initial comparison uses the four original $16^3$ catalogs at
the same physical state and compares amplitude and phase rates against
both measured face reconstructions. The full-period selection is
`evolve-compact-cell-averages-v1`.

The compact build passed all three native controls and all three reader
controls. On that build the original fixed travelling wide-fit probe
reproduced its raw rate record byte for byte. The compact probes matched
all 4,096 initial cells per case without falling back on a face.

| Wave and motion | Compact finite-volume amplitude rate | Compact phase-rate error |
| --- | ---: | ---: |
| Standing, fixed | +0.270 | 2.795 |
| Travelling, fixed | −1.862 | 2.205 |
| Standing, rigid | −1.148 | 2.506 |
| Travelling, rigid | −2.906 | 1.918 |

Compared with limited linear traces, the compact traces reduced the
initial travelling-wave target damping by 37.9% on the fixed mesh and
37.3% on the rigid mesh. The phase-rate error also fell in every case.
This initial comparison released the four matching $16^3$ full periods
and their independent endpoint checks.
[Build, wide-fit replay, four raw probes and full-period selection](../../../tests/reference/m2c_oblique_wave/c02-compact-face-rates-f2e74fad28/verification.json)

All four $16^3$ runs at the $T/256$ cap reached the full period.
Independent reviews reproduced their initial states and passed all
conservation, positivity, mean-field, GCL and projection checks. Every
stage used the compact reconstruction without falling back.

| Wave and motion | Limited linear magnetic error | Compact magnetic error |
| --- | ---: | ---: |
| Standing, fixed | 30.38% | 26.14% |
| Travelling, fixed | 63.16% | 50.51% |
| Standing, rigid | 57.65% | 45.60% |
| Travelling, rigid | 74.50% | 63.42% |

The regular refinement campaign carries these four results and uses
both registered caps at $8^3$, $16^3$ and $32^3$. The $64^3$
accuracy and convergence checks remain open.
[Raw periods, independent outcomes and baseline links](../../../tests/reference/m2c_oblique_wave/c02-compact-face-periods-f2e74fad28/verification.json)

All eight $8^3$ cases passed their independent physical checks. The first
launcher rejected an index for a different geometry generation before the
wave binary ran. The replacement inputs restored the published index used
by the matching original cases. Their final magnetic errors ranged from
66.87% to 69.18%, with zero face fallbacks.
[Original launcher failures, index repair and eight complete periods](../../../tests/reference/m2c_oblique_wave/c02-compact-n8-index-recovery-f2e74fad28/verification.json)

All four $16^3$ cases at the smaller $T/512$ cap also passed their
independent physical checks with zero fallbacks. Halving the cap changed
the compact magnetic error by at most 0.0116 percentage points across
the four matched $16^3$ pairs.

The first $32^3$ result is the fixed travelling wave at $T/512$.
Its magnetic error fell from 15.03% on the limited-linear profile to
9.52% on the compact profile, again with zero fallbacks. At the $T/(16N)$
cap the compact errors at $8^3$, $16^3$ and $32^3$ were 66.87%,
50.51% and 9.52%. The last two give a pair order of 2.407.
The registered fit also needs the $64^3$ endpoint.
[First five refinement results and original workflow artifacts](../../../tests/reference/m2c_oblique_wave/c02-compact-refinement-first-f2e74fad28/verification.json)

A separate harmonic comparison found that the $32^3$ travelling wave
retained 91.97% of the analytic magnetic amplitude with the compact
reconstruction, up from 85.09% with limited linear traces. The relative
off-mode RMS fell from 0.0338 to 0.00404. The fitted final phase offsets
were $+0.03182$ and $-0.05747$ radians, respectively. The original compact
diagnostic stopped at the face-reconstruction records, and the repaired
parser reread the same native bytes after its count control passed.
[Measured harmonic pair and original diagnostic failure](../../../tests/reference/m2c_oblique_wave/c02-compact-harmonic-32-8ab802de2c/verification.json)

### Blended gradients for the fixed travelling wave

The harmonic fit on the original 64³ endpoint measured a magnetic
amplitude ratio of 0.990864, a phase lag of 0.020835 radians and a
relative residual RMS of 0.000788. The phase shift alone would give a
2.083% difference on a unit-amplitude mode. The fit used the unchanged
native trace and the independent full-period review.
[Measured 64³ phase, amplitude and residual](../../../tests/reference/m2c_oblique_wave/c02-fixed-travelling-n64-harmonics-20261203/verification.json)

The opt-in `blended-cell-averages-v1` profile averages the wide quadratic
gradient and the compact face-neighbour refit with equal weights. Both
estimates use the same cell mean and wide Hessian. The resulting face
average uses the same measured face covariance and the shared Riemann
solve. The comparison retains the existing fallback checks and has a
distinct checkpoint format.

The first physical measurement is the initial induction rate on the
same reviewed fixed travelling 16³ catalog. Compare the phase and
amplitude rates against both original reconstructions before committing
to a complete period. The 1.8 order and 2% finest-field gates apply to
the new profile's eventual ladder.

All three native controls, both separate reader controls and the
analytic fit control passed. The three rate comparisons matched all
4,096 initial cells and used zero face fallbacks.

| Reconstruction | Total amplitude rate | Absolute phase-rate error |
| --- | ---: | ---: |
| Wide quadratic | −3.4345 | 0.7558 |
| Compact | −1.6500 | 2.2048 |
| Blended | −2.5423 | 1.4803 |

The blended gradient reduces the initial compact phase-rate error by
32.9% and increases its damping. A single fixed 16³ period tests that
trade-off on the same initial conditions.
[Original rates, build and independent control results](../../../tests/reference/m2c_oblique_wave/c02-blended-face-rates-20261203/verification.json)

The matched full periods passed the independent physical checks on
the same initial state. The blended magnetic error was 64.62% of the
wave amplitude, compared with 50.51% for compact traces. The fitted
amplitude fell to 36.34% of the analytic value with the blend and
49.41% with compact traces. The final phase lag grew from 0.319 to
0.518 radians. The initial-rate improvement did not persist over the
period. The blended profile remains a comparator at this scope.
[Matched native, independent and harmonic full-period outputs](../../../tests/reference/m2c_oblique_wave/c02-blended-fixed-period-20261203/verification.json)

### Wide face mean with a compact jump

The opt-in `wide-center-compact-jump-v1` comparator separates the shared
face mean from the jump in the eight conserved and magnetic inputs to the
Riemann solve. Let $W_L,W_R$ and $C_L,C_R$ be the original wide and compact
cell-average traces at the same oriented face. The new pair is

$$
D = \tfrac12[(W_L-C_L)+(W_R-C_R)], \qquad
Q_L = C_L+D, \qquad Q_R = C_R+D .
$$

In exact arithmetic the pair mean is wide and the jump is compact. Both
inputs retain the same owner averages and wide curvature. Only the
gradient differences enter $D$. Primitive recovery and the same shared
Riemann solve still run on the resulting pair, so the wave speeds and
the measured damping can change. If recovery rejects either state, both
sides use the existing limited-linear fallback. Each face has one flux
and the original equal-and-opposite exchange.

Start with the same reviewed $16^3$ fixed travelling-wave catalog and
measure both the compact and new initial induction rates using the same
compiled executable. Require matched initial cell records and zero face
fallbacks. Release a single $16^3$ period at $T/256$ if the new absolute
phase-rate error is at most 90% of the compact error, the fitted amplitude
rate remains nonpositive and its damping magnitude grows by at most 5%.
The period must pass the existing physical checks and reduce the final
field error before release of a finer ladder. The registered order of 1.8
and finest-field error of 2% still govern that ladder.

The compact replay reproduced the previous rate output byte for byte.
The new reconstruction moved the initial absolute phase-rate error from
2.20483 to 0.75649, and the total amplitude rate moved from −1.65004 to
−1.64912. Both independent comparisons matched all 4,096 initial cells
and found zero fallbacks. The initial screen therefore released one
full period.

The independent period review passed its physical checks with zero
fallbacks. The final magnetic error was 62.94% of the analytic wave
amplitude, versus 50.51% in the compact period. The fitted amplitude
ratio rose from 0.49412 to 0.51267. The final magnetic phase lag grew
from 0.31896 to 0.69442 radians, and the velocity lag grew from 0.24324
to 0.55153 radians. The comparison missed the full-period screen for
finer runs. [Initial rates, full period and harmonic fit](../../../tests/reference/m2c_oblique_wave/c02-wide-center-compact-jump-20261203/verification.json)

### Phase through the fixed travelling period

The `--sample-phase` diagnostic records the magnetic field, velocity and
the geometric, raw, screened and finite-volume target rates on the accepted
fixed $16^3$ cells. It samples the initial state, steps 1, 2, 4 and 8,
every sixteenth accepted step and the final state. The independent reader
removes the sample rows and requires the ordinary period trace to match
the archived raw bytes. It reconstructs the rotating analytic basis from
the original initial cell averages and checks the initial and final
mode fits against the separate harmonic review.

The instantaneous phase rate is the imaginary part of the projected
magnetic derivative divided by the current complex magnetic coefficient.
The reader reports the contributions of the raw and screened rates and
the phase rate implied by the conservative target. It also integrates the
sampled rate errors by trapezoidal quadrature and records the actual
phase change from the samples.

Both replays matched their original ordinary traces byte for byte. The
first sampled negative phase-rate error occurred at $t=0.03341$ on the
compact trajectory and $t=0.01670$ on the wide-center trajectory.
Trapezoidal integration over the same 22 accepted-time samples gave the
following phase budget, in radians.

| Profile | Measured phase change | Integrated realized rate error | Integrated target rate error | Realized minus target |
| --- | ---: | ---: | ---: | ---: |
| Compact | −0.31896 | −0.31506 | −0.06631 | −0.24875 |
| Wide center with compact jump | −0.69442 | −0.68962 | −0.47359 | −0.21602 |

![Observed and finite-volume target phase errors over a fixed travelling wave period](../../../tests/reference/m2c_oblique_wave/c02-fixed-phase-samples-20261203/phase-comparison.png)

The realized-minus-target term accounts for about 79% of the compact
profile's sampled phase lag. The wide-center profile accumulates more lag
in the finite-volume target on its own trajectory. These integrals measure
the already evolved states. Changing the correction also changes later
states and fluxes. [Raw replays, independent reports and phase budget](../../../tests/reference/m2c_oblique_wave/c02-fixed-phase-samples-20261203/verification.json)

### Screened residual correction for the compact wave

The opt-in `compact-cell-averages-residual-correction-v1` uses the compact
face fluxes and the same screened matrix at each Heun stage. For the
physical defect $e$, curl $C$, volume weights $V$ and screened normal
matrix $H$, define $L=H^{-1}C^T V$. The rate correction is

$$
z_1=L e,\qquad z_2=L(e-Cz_1),\qquad
\dot A=r+z_1+z_2.
$$

On a fixed stage, $P=C L$ is self-adjoint in the volume-weighted inner
product. Its eigenvalues are in $[0,1)$ because $H=C^T V C+D$ includes
the positive diagonal $D$ on active columns. The remaining physical
defect is $(I-P)^2 e$. The second solve reduces the residual in attainable
modes while retaining the same shared-face curl and screening on both
solves. The same geometry and gas update feed the two solves. Each solve
must pass its own normal residual check. Restart stores the chosen
correction profile.

First compare the fixed travelling $16^3$ period at $T/256$ with the
archived compact run on the identical catalog. Require positive stages,
the original conservation and mean-field checks, zero face fallbacks,
and improvements in both full-field error and absolute magnetic
phase lag before advancing this variant to finer runs. The registered
spatial order and finest-field limits apply to any subsequent ladder.
[Measured compact baseline](../../../tests/reference/m2c_oblique_wave/c02-fixed-phase-samples-20261203/verification.json)

All three native REANA controls passed for the volume-weighted defect,
checkpoint/restart of the new method and the original restart. The
fixed $16^3$ period passed its separate physical review with zero face
fallbacks. The magnetic field error fell from 50.51% to 49.12% of the
analytic wave amplitude, and the final magnetic phase lag fell from
0.31896 to 0.20337 radians. The fitted amplitude ratio moved from
0.49412 to 0.48106. The phase improvement was sufficient to reduce the
full-field error on this coarse mesh. The reviewed period supplied the
$16^3$ endpoint for the ladder, and the $8^3$, $32^3$ and $64^3$
workflows were released separately at the original resource declarations.
[Actual REANA controls, physical review and ladder release](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/verification.json)

The $8^3$ endpoint passed its independent positivity, conservation and
mean-field checks. Its magnetic field error was 67.95%, compared with
66.87% for the original compact profile. The $32^3$ endpoint passed the
same checks, and its error fell from 9.52% to 8.55%. The independent
magnetic harmonic fit measured 0.02486 radians of phase lag, down from
0.05747 radians, and an amplitude ratio of 0.91586 versus 0.91975. The
four spatial levels used one frozen executable.
[Coarsest reviewed endpoint](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/ladder-n8/verification.json) · [Measured $32^3$ endpoint and harmonic fit](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/ladder-n32/verification.json)

At $64^3$, independent review passed all 2,050 stages and measured 1.658%
magnetic error, below the 2% limit. The exact Cartesian cross-check
reproduced the full review report byte for byte. The three finest grids gave order
2.444 (standard error 0.045), clearing the 1.8 order requirement.
The reducer passed the regular fixed travelling family at cap $T/(16N)$.
The original compact profile measured 2.254%. Other C02 wave families
require their own accuracy decisions.
[Four-resolution decision, measurements and original workflows](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/regular-fixed-travelling-ladder/verification.json)

At $64^3$, the independent travelling-wave harmonic fit measured phase
lag of 0.013629 radians with the correction and 0.020835 radians with the
original profile. The fitted amplitude ratios were 0.990319 and 0.990864,
respectively. [Measured harmonic fit and matched baseline](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/harmonic-n64/verification.json)

The separately reviewed regular fixed standing wave at the same cap
reached the period in 1,025 steps and 23,980 seconds of native time.
All physical checks passed. Its 2.102% magnetic error exceeds the
registered finest-grid limit of 2%. The independent four-grid reducer
measured a finest-three order of 1.560 (standard error 0.415) against the
minimum order of 1.8. [Native run and independent endpoint review](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/standing-n64/verification.json) · [Standing-wave ladder decision](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/regular-fixed-standing-ladder/verification.json)

The separately named mesh-scaled residual correction passed the
regular fixed standing-wave ladder at the same cap $T/(16N)$. The
four magnetic errors normalized by the wave amplitude were 50.36%,
16.99%, 2.223% and 0.2318%. The finest-three order was 3.098 against
1.8, and the finest error was below 2%. All four periods passed the
positivity, projection, geometric and material checks and recorded
zero endpoint mean-field drift. Newton jobs 537, 538 and 561 produced
the finest native result, independent review and ladder reduction.
[Original ladder, source identities and endpoint measurements](../../../tests/reference/m2c_oblique_wave/c02-slurm-regular-standing-ladder-20261205/verification.json)

A read-only harmonic reduction of the four original standing-wave
trajectories measured magnetic amplitude ratios of 0.96795 at $32^3$
and 0.99231 at $64^3$. The phase lag changed from 0.02059 to 0.01975
radians. At $64^3$ the phase component dominates the fitted mode error,
with a relative nonmodal RMS of 0.00135. The independent ladder verdict
remains failed. [Four harmonic fits and original trace identities](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/standing-harmonics/verification.json)

### Mesh-scaled induction screen pilot

The opt-in `compact-cell-averages-mesh-scaled-residual-v1` profile retains the
compact face traces, the shared-face curl $C$ and both residual solves. It
changes the positive screen in the normal system from $D$ to
$D_i(V_i/V_{\rm box})^{2/3}$, where $D$ is the diagonal of $C^T V C$ and $V$ is
the cell-volume weight. On a regular grid, $D_i$ scales as $V_i/h^2$. The new
factor gives a screen proportional to $V_i/L^2$, where $L=V_{\rm box}^{1/3}$.
For a reachable mode with curl magnitude $k_h$ on that grid, the fraction
left after two corrections is $[D_i^\star/(V_i k_h^2 + D_i^\star)]^2$.
This motivates testing the response to a smooth mode as the grid refines.

Validate the Fourier response and checkpoint continuation before running
separate fixed, regular standing-wave periods at $16^3$ and $32^3$. Use the
original catalogs and cap $T/(16N)$, with four CPU threads and 16 GiB each.
Retain the prior compact residual scheme as the same-grid comparator. Require
all independent physical checks, zero face reconstruction fallbacks and
smaller full-field magnetic error and absolute phase lag on both grids
before extending the pilot. Any later standing-wave qualification also
requires the original finest error limit of 2% and finest-three order of
at least 1.8 on one binary at all four registered resolutions.

The corrected build passed formatting, strict Clippy, release
compilation and test discovery. Independent workflows passed the
Fourier response and both restart controls. The original build failed
on the new test's scalar types before executing a control.

Four-step, four-thread calibrations projected 487 seconds at $16^3$ and
23,413 seconds at $32^3$, with zero reconstruction fallbacks. The
$32^3$ projection exceeds the four-hour allocation. Its separate
eight- and sixteen-thread timings compare the stage words and the final
checkpoint to the four-thread calibration before any larger allocation
is used. [Build, controls and original calibration decisions](../../../tests/reference/m2c_oblique_wave/c02-mesh-scaled-screen-controls-b19fec8c63/verification.json)

The $16^3$ run completed its period in 355 native seconds and passed
every independent physical check. Its magnetic error fell from 18.27%
to 16.99%, and the fitted absolute phase lag fell from 0.03334 to
0.01471 radians. The eight- and sixteen-thread $32^3$ runs reproduced
every calibrated stage and checkpoint word. Their projected periods
took 6.75 and 7.84 hours, compared with 6.50 hours on four threads.
Allow an eight-hour allocation for one four-thread, 16 GiB standing
period at $32^3$ and cap $T/512$. The original four-hour hold remains
part of the timing evidence. [Reviewed $16^3$ period, harmonic fit and thread timings](../../../tests/reference/m2c_oblique_wave/c02-mesh-scaled-screen-standing16-b19fec8c63/verification.json)

The complete $32^3$ period took 2,793 native seconds with all 1,026 Heun
stages and no reconstruction fallbacks. Every independent physical check
passed. The magnetic error fell from 3.767% to 2.223%, and the absolute
magnetic phase lag fell from 0.020593 to 0.000212 radians. The measured
full period was shorter than the four-step runtime projection. [Complete
$32^3$ period and harmonic](../../../tests/reference/m2c_oblique_wave/c02-mesh-scaled-screen-standing32-b19fec8c63/verification.json).

Both measured pilot grids meet the field and phase release checks. Round
out the fixed standing ladder at $8^3$ and $64^3$ using the same binary
and the registered $T/(16N)$ caps. Calibrate the $64^3$ case with 16 steps
on its registered eight threads and 32 GiB. Bill initialization and the
first four steps at their measured cost, then project the remaining
steps with the maximum of the next twelve. The twelve-hour allocation
and original validation thresholds apply to this ladder.

The first $8^3$ attempt stopped before native launch when its mesh-index
check received the per-resolution file. The grouped published $8^3$
index passed the input control with the same catalog, executable and
arguments. The replacement reached one period in 128 steps and passed
all independent physical checks. Its relative magnetic error was
50.356%. [Original input rejection, corrected release and reviewed
period](../../../tests/reference/m2c_oblique_wave/c02-mesh-scaled-screen-standing8-b19fec8c63/verification.json).

### Initial induction target with analytic magnetic cell means

On the registered fixed and rigid periodic $16^3$ jittered standing-wave
catalogs, evaluate the compact face-flux kernel at $t=0$ twice. Supply the
stored magnetic field for the first evaluation and the analytic magnetic cell
means for the second. Keep geometry, density, momentum and potential fixed,
and adjust each diagnostic total energy by
$\tfrac12 V_i (|B_{i,\mathrm{analytic}}|^2-|B_{i,\mathrm{stored}}|^2)$
to preserve gas pressure. Use the analytic transverse cell means as the
common reference for both fits.

| Mesh motion | Exact phase rate | Stored-field phase error | Analytic-field phase error | Stored-field residual RMS | Analytic-field residual RMS |
|---|---:|---:|---:|---:|---:|
| Fixed | 0 | 8.5317 | 0.000329 | 2.1824 | 0.6568 |
| Rigid | $3\pi$ | 4.8898 | 0.2531 | 4.1230 | 1.7144 |

Phase errors are absolute, and all rates use inverse code time. All 4,096
owner, position, volume and magnetic records matched the earlier diagnostic
for each motion. The directly observed stored-field targets agreed with the
earlier reconstructed targets to $2.23\times10^{-16}$ in maximum component
error. Pressure changed by at most $3.06\times10^{-16}$ and both
evaluations used zero face-reconstruction fallbacks.
[Earlier native targets](https://github.com/arm2arm/openmhd-rs-/blob/1b24f9a1dd843f6307caa5be2a7a38327c289cf8/tests/reference/m2c_oblique_wave/c02-mesh-scaled-jitter-rate-screen-20261206/verification.json)

The initial magnetic field error is 34.55% of the transverse amplitude.
Substituting the analytic means removes over 99.99% of the fixed phase error
and 94.8% of the rigid phase error in this initial target. The fitted rigid
amplitude rate changes from $-0.9446$ to $-2.2710$, so accurate initial
magnetic means alone leave a measurable damping error. The comparison covers
only $t=0$. A self-consistent initializer and evolved wave still require
their own validation.
[Native observations and matched review](../../../tests/reference/m2c_oblique_wave/c02-analytic-field-target-20261206/verification.json)

### Projected magnetic initialization

The `compact-cell-averages-projected-initial-v1` profile uses the
mesh-scaled residual correction and compact face reconstruction. Its
initializer starts from the analytic centroid potential, then applies
two screened corrections toward the analytic magnetic cell means. The
harmonic field is the prescribed mean, the cell field comes from the
discrete shared-face curl, and the conserved state uses the prescribed
mass, momentum and total-energy integrals. The solver checks the recovered
pressure before evolving the state.

The full-period command is
`m2c-alfven evolve-compact-cell-averages-projected-initial-v1 WAVE CATALOG THREADS CAP_COUNT`.
The checkpoint commands are `evolve-projected-initial-segment-v1` and
`resume-projected-initial-segment-v1` with the usual segment arguments.
The profile has a distinct trace name and checkpoint tag.

The matched standing-wave pilots cover the fixed and rigid periodic
jittered meshes. Compare complete $8^3$ periods at cap $T/128$ against
the sampled-potential mesh-scaled profile. On the original $16^3$ meshes,
compare the initial field to the retained cell-mean references and check
the first two accepted Heun steps at cap $T/256$. The C02 endpoint
thresholds apply to the full spatial ladders.

On both $16^3$ meshes, projection reduced the initial magnetic L1 error
from 34.55% to 1.91% of the transverse amplitude. The four measured Heun
stages per case passed conservation, mean-field, geometry, projection and
positivity checks. The fixed $8^3$ pair passed both independent full-period
reviews, with a final magnetic error of 41.81% for the projected profile
and 54.65% for the sampled-potential profile.
[Measured pilots and full-period dispatch](../../../tests/reference/m2c_oblique_wave/c02-projected-initial-20261206/verification.json)

Both rigid $8^3$ periods passed the same six physical checks. Projection
reduced the initial magnetic L1 error from 74.63% to 6.06% of the transverse
amplitude. The final error fell from 67.88% to 67.31%, and all three final
RMS divergence diagnostics increased. Jobs 651 and 652 completed the
sampled and projected rigid $16^3$ periods in 257 accepted steps. Each
passed all six physical checks. The final magnetic error fell from
60.57% to 48.48%. Final RMS divergence rose from 0.02846 to 0.03855
for cell least squares, from 0.03937 to 0.05406 for the arithmetic
face mean, and from 0.06579 to 0.09187 for the limited face field.

The fixed $16^3$ projected checkpoint after step 2 resumed for two steps.
All six recorded stage and reconstruction lines matched steps 3 and 4
from the uninterrupted run byte for byte. The sampled-potential command
rejected the same checkpoint before advancing a stage.
[Rigid periods and checkpoint controls](../../../tests/reference/m2c_oblique_wave/c02-projected-initial-20261206/rigid-periods-restart.json)

The matched fixed $16^3$ runs finished a full period in 257 accepted steps.
Both passed all six checks in the independent review. Projection reduced
the final magnetic L1 error from 32.33% to 14.14% of the transverse
amplitude. The four-step fixed $32^3$ comparison passed the same six
checks and reduced the initial error from 4.55% to 0.34%. The early timing
with four CPUs projects about 40 hours for a full projected period.
Job 678 continues accepted steps 5 through 36 from the verified step-four
checkpoint. Full-period spatial convergence remains open.

The matched $16^3$ FFT preconditioner trial passed the physical checks and
agreed with the diagonal preconditioner to a relative initial field
difference of $4.31\times10^{-12}$. Its two-step Heun time increased
from 26.48 to 32.52 seconds, so the working solver retains the diagonal
preconditioner for this case.
[Fixed-mesh results, continuation and FFT timing](../../../tests/reference/m2c_oblique_wave/c02-projected-scale-20261206/verification.json)

### Standing-wave amplitude and phase

Eight separate Slurm allocations replayed the native endpoints and all
accepted stages. Each reproduced its original six physical checks.
A complex volume-weighted fit gives an amplitude $a$ and phase $\phi$
relative to the analytic transverse cell-average mode. The squared
normalized magnetic RMS error is the sum of $(a-1)^2$,
$4a\sin^2(\phi/2)$ and the squared residual outside the fitted mode.

| Resolution and motion | Sampled initial potential | Projected initial potential |
| --- | ---: | ---: |
| $8^3$ fixed | 20.61% | 39.61% |
| $8^3$ rigid | 2.07% | 4.43% |
| $16^3$ fixed | 64.81% | 85.16% |
| $16^3$ rigid | 33.99% | 47.21% |

The table reports the fitted magnetic amplitude after one period. The
amplitude deficit accounts for 87.3%–99.5% of the squared magnetic error
across the eight endpoints. At $16^3$ the projected fixed and rigid
magnetic phase lags are 0.00795 and 0.07468 radians. The projected velocity
mode retains 85.17% of its analytic amplitude on the fixed mesh and 47.26%
on the rigid mesh, close to the corresponding magnetic amplitudes. Both
fields attenuate during rigid evolution. The spatial gate requires the
finer results.
[Native and replay identities and measured mode fits](../../../tests/reference/m2c_oblique_wave/c02-standing-period-harmonics-20261206/verification.json)

### Evolving a rigid mesh in its rest frame

The opt-in `--rigid-rest-frame` option applies a uniform Galilean
transformation to a mesh-scaled full-period run or checkpoint segment.
All catalog generators
must have the same nonzero velocity $w$. The run keeps their original
positions and transforms the gas, generator and reference velocities
by $-w$. The stored gas mass $m$, momentum $p$ and energy $E$ obey

$$
x'=x-wt,\qquad p'=p-mw,\qquad
E'=E-w\cdot p+\tfrac12 m|w|^2 .
$$

The magnetic field and gas pressure are invariant. The analytic
reference uses the same translated phase and reference velocity.
The stationary generators let the existing stationary geometry path
reuse its geometry and curl operators at both Heun stages. The output
identifies the frame, and the reducer requires the same frame at all
four spatial resolutions.

Use the same frame option on every segment of a checkpointed run.

```sh
m2c-alfven --rigid-rest-frame evolve-projected-initial-segment-v1 standing catalog.txt 4 128 47 first.bin
m2c-alfven --rigid-rest-frame resume-projected-initial-segment-v1 standing catalog.txt 4 128 81 first.bin final.bin
```

The rest-frame checkpoint tag joins the catalog bytes, cap, wave and
induction profile in the case identity. The laboratory-frame and
rest-frame commands reject each other's checkpoints before a step.
The segment reducer checks continuous stage times and exact parent
checkpoint hashes. The known $8^3$ jittered case uses a 47-step split
at cap $T/128$ for comparison with the uninterrupted raw stream.
The Newton ladder reader retains each native allocation in a completed
checkpoint chain. It checks the ordered checkpoint links against the
independent period review and uses the executable digest and source
revision for the same-build check across resolutions.

Both the sampled and projected rest-frame profiles reproduced all 128
accepted steps and the final checkpoint byte for byte after the split.
The projected trace also matched the earlier unsegmented run. Resuming
its step-47 checkpoint on the other Newton node reproduced the original
Heun stages, final checkpoint and complete trace.
[Restart, rejection and cross-node receipts](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/verification.json)

The projected $32^3$ standing wave reached its second accepted step in
job 769. Initialization took 349.59 seconds and the two Heun advances
took about 135 seconds each. The independent review passed all six
pertinent checks through the checkpoint. The initial magnetic L1 error
was 0.3445% of the transverse amplitude. The ladder reader passed five
controls covering the chain and the existing ordinary period formats.
[Calibration, continuation and reader controls](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/calibration.json)

The $16^3$ standing wave reached one period in 257 steps at cap $T/256$.
The six physical checks passed across all 514 stages. Review job 760 calculated and
saved the physical report, then failed while publishing its manifest
link. Slurm canceled admission 771. Job 780 passed the new publication
regression, verified the original raw trace and published the same
physical report from job 760. The recovered admission 781 released
job 782 on Newton's second node from the original step-two checkpoint
with a 32-step limit.

Job 782 completed through step 34 in 4,674 native seconds. All 64
predictor and corrector stages passed the partial checks. The maximum
normalized material and mean-field errors were $1.34\times10^{-14}$
and $1.01\times10^{-14}$. Job 820 loaded the exact step-34 checkpoint.
[First continuation, stage records and checkpoint link](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/standing-continuation-and-travelling-admission.json)

Job 820 continued to step 66 at $t=0.03445164$ in 4,900 native seconds.
Independent replay of the retained 64 stage records reproduced the
maximum normalized gas-budget error of $1.67\times10^{-14}$, the mean-field
drift of $1.03\times10^{-14}$ and the zero GCL residual. The next allocation,
852, loaded the exact step-66 checkpoint.
[Second continuation and next allocation](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/standing-second-continuation.json)

Independent job 825 verified the chain through step 34 using the
calibration's `native.json` and the continuation's `result.json`.
The full-period entry point rejected that prefix and produced no
terminal result. The full physical review requires the period endpoint.
[Chain reader](review_slurm_rigid_chain.py) ·
[Prefix and terminal guard receipts](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/rigid-chain-review-preflight.json)

The rigid spatial ladder uses one binary at every resolution. Standing
reviews 783 and 785 passed the six physical checks on the calibrated
binary. The new $16^3$ standing wave reproduced job 759's scientific
trace byte for byte. Travelling review 806 passed the same checks from
the $8^3$ native job 805. It used the corresponding rigid jitter
catalog and cap $T/(16N)$, with only the wave selection changed.

| Wave | Resolution | Accepted steps | Final magnetic L1 error over wave amplitude |
| --- | ---: | ---: | ---: |
| Standing | $8^3$ | 128 | 67.31% |
| Standing | $16^3$ | 257 | 48.48% |
| Travelling | $8^3$ | 128 | 69.43% |
| Travelling | $16^3$ | 257 | 64.70% |

Job 807 reached the full $16^3$ travelling period. Independent job 808
passed all six physical checks across 514 stages and released job 822,
the $32^3$ travelling calibration. Job 822 passed through step two
using the same rigid catalog and executable as the standing calibration.
Review 823 used the standing-wave reference velocity and rejected the
travelling header. Slurm cancelled its dependent comparison 824.
Review 831 used the travelling-wave reference and passed all six bounds
on the original four stages and checkpoint. The initial magnetic L1
error was 0.3445% of the transverse amplitude.

Preflight 833 checked the continuation arguments and reproduced the
stage diagnostics from the original native trace. Job 832 compared
steps three and four at four and eight workers from the reviewed
checkpoint. Both runs produced byte-identical scientific output and
step-four checkpoints. Median Heun time fell from 138.39 to 86.67
seconds. Admission job 834 released an eight-worker, 64-step
continuation from the identical step-four state. Job 835 began the
first segment of the full period.
The $32^3$ and $64^3$ full-period endpoints are required for the
spatial tests.
[Coarse same-build results and native trace hashes](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/coarse-periods.json)
[Completed $16^3$ travelling period and independent review](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/travelling16-period.json)
[Original $32^3$ calibration, review correction and continuation preflight](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/travelling32-calibration-recovery.json)
[Matched worker counts and first travelling continuation request](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/travelling32-eight-worker-admission.json)
[Complete coarse review, recovery and allocation receipts](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/period-admission.json)

Job 788 timed the next two $32^3$ steps from the same accepted
checkpoint at four, eight and twelve workers in one allocation on
Newton's second node. Median Heun times were 180.52, 100.49 and
77.44 seconds. The twelve-worker run was 2.33 times as fast as the
four-worker run on these steps. All three reproduced the scientific
trace and the step-four checkpoint byte for byte.
[Matched worker counts and original timing records](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/thread-sweep.json)

Job 869 replayed the same two $32^3$ standing-wave steps with 16, 12 and
24 workers in one 24-CPU allocation. The median Heun step times were
60.76, 89.11 and 51.85 seconds. All three raw scientific traces and
step-four checkpoints matched the original run byte for byte.
The 24-worker run was 1.72 times as fast as the matched 12-worker run.
The 16-worker layout used the fewest allocated CPU-seconds per measured
step. These measurements cover steps three and four.
[Exact inputs, CPU affinity and output checks](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/worker-ceiling.json)

Timed replay 804 measured the screened projections and rate
reconstruction inside the same $32^3$ Heun steps. The projections
used a median 97.21% of the time on steps three and four, taking
136.52 and 138.13 seconds. Rate reconstruction took about 1.4 seconds
per step. The new executable created its own step-two checkpoint
after job 802 recorded the cross-build restart rejection. Both new
segments reproduced the original scientific trace and checkpoint
state bytes.
[Phase timings, build checks and restart evidence](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/heun-phase-profile.json)

In job 814, two runs per compiler target used the same $16^3$
catalog, four cores and two steps. The portable and `x86-64-v3`
builds produced the same scientific bytes and saved state. Their
median Heun times were 8.47 and 9.49 seconds. The tuned build's
12.08% slowdown missed the prospectively registered speed gate
for a larger trial.
[Compiler target, measured phase times and original controls](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/compiler-target-timing.json)

An experimental spatial block Jacobi preconditioner used principal
blocks of the screened normal operator for periodic $4\times4\times4$
groups of cells. Job 819 passed the algebraic control. Job 821 compared
two matched four-core runs per preconditioner on the $16^3$ rigid
standing wave over two steps. The bounded physical checks passed.
Median Heun time increased from 7.21 to 12.13 seconds and the four
stage solves took 14,604 iterations versus 11,280 with the diagonal
preconditioner. The trial missed its speed gate for $32^3$. The
ongoing runs use the diagonal preconditioner.
[Trial and verification records](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/spatial-block-trial.json) ·
[Tested experimental patch](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/spatial-block4.patch)

A second trial cached the screen diagonals and formed both scalar
sums as it updated the residual. Job 836 passed
formatting, strict Clippy, release build and all six screened-curl
controls. In job 837, the four matched two-step $16^3$ runs each
used 5,640 iterations and produced the same scientific trace and
restart payload. Median Heun time fell from 6.78 to 6.72 seconds.
The 0.88% reduction fell below the 10% trial threshold for $32^3$.
[Measured trial and native controls](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/fused-cg-trial.json) ·
[Tested patch](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/fused-cg.patch)

The periodic averaged-row preconditioner passed the seven screened-curl
controls in build 870. Comparison 871 stopped on the missing activation
marker after the first candidate prefix. Its build selected the new
preconditioner only for cubic magnetic reconstruction. The matched
jittered standing-wave fixture uses the quadratic shared-face route.
Build 904 and comparison 905 use a separate stage that selects the
preconditioner on that route after attempting the exact periodic solve.
The original comparison has no paired timing verdict.
[Original activation rejection and follow-up job identities](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/averaged-screen-activation-rejection.json)

In the repaired comparison on the $16^3$ jittered standing wave, job 905
passed all four bounded physical checks and both exact within-build
repeats. The FFT approximates the inverse using the periodic average
of the curl rows. Each PCG iteration still uses the original
screened normal operator. The median Heun time fell from 7.73 to
3.15 seconds, a 59.3% reduction. The accumulated stage-solve
iterations fell from 11,280 to 3,632 across the matched samples.
The largest compared state difference was $1.61\times10^{-11}$
against $10^{-8}$. Jobs 904 and 905 establish this two-step result.
Job 911 compares the same executables on the calibrated $32^3$
jittered standing-wave selection on 16 physical cores.
[Exact build and timing records](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/averaged-screen-n16-trial.json) · [Tested quadratic-route patch](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/averaged-screen-quadratic.patch)

In job 911 the diagonal baseline reached step two. Its reader rejected
the header because the saved calibration declared four workers and
this allocation used 16. The retained baseline output reproduced the
rejection with the old worker count and passed with the actual worker
count. The corrected replay checked all 32,768 initial cells and
the four Heun stage records. Job 912 repeats the full matched timing
comparison with the same binaries, scientific inputs and gates.
[Original prefix, corrected replay and replacement receipt](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/averaged-screen-n32-reader-replay.json)

The repaired $32^3$ comparison in job 912 passed on 16 physical
cores. Median Heun time fell from 65.76 to 26.76 seconds, a 59.3%
reduction. Across the two repeats per build, stage-solve iterations
fell from 22,712 to 6,808. The physical checks and both within-build
raw and checkpoint repeats passed. The largest compared state
difference was $2.42\times10^{-12}$ against $10^{-8}$.
This two-step result qualifies the candidate for a separate full-period
calibration.
[Verified $32^3$ comparison and candidate checkpoint](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/averaged-screen-n32-trial.json)

Job 921 resumed the verified step-two checkpoint on the same candidate
binary. The first 128-step segment passed through step 130 at $0.253906T$
in 62.35 minutes on 16 physical cores. The saved trace contains all 256
predictor and corrector stages. Recomputing its extrema gave a maximum
normalized gas error of $1.42\times10^{-14}$, normalized mean-field
error of $1.06\times10^{-14}$ and projection residual of
$1.00\times10^{-11}$. The recorded geometric conservation residual
was zero. Minimum density and pressure were 0.99642 and 0.099351,
and no reconstruction fallback occurred. The checkpoint hash matches
its trace receipt. Independent job 922 passed all six physical checks
through step 513 at one period. The final relative magnetic $L_1$ error
was 9.2893% on this $32^3$ mesh.
[First segment, checkpoint lineage and raw artifact identities](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/averaged-screen-n32-period-progress.json)
[Complete standing-period review](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/averaged-screen-n32-standing-period.json)

The matched $32^3$ rigid jittered travelling trial used the same two
executables on eight physical cores. Job 1101 ran each executable twice
for two steps. The averaged screen reduced median projection time from
93.33 to 34.04 seconds and median Heun time from 96.50 to 37.16 seconds
per step, a 61.5% reduction. Stage-solve iterations decreased from
22,742 to 6,818. The largest compared state difference was
$2.45\times10^{-12}$, and all four trials passed the physical checks.
[Measured travelling comparison and checkpoint identities](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/averaged-screen-n32-travelling-trial.json)

A second Fourier preconditioner averaged the normal matrices of 64
spatially sampled curl rows and retained the exact mean positive screen.
The same sparse normal system and residual checks governed every solve.
Job 1193 repeated the two-step $32^3$ travelling comparison on eight
physical cores. The largest checked state difference was
$1.26\times10^{-12}$. The sampled preconditioner reduced the iteration
count from 6,818 to 6,446 and median Heun time from 30.63 to 29.32 seconds.
The 4.3% time reduction falls below the 10% gate for finer calibration.
[Matched measurements, eight Rust controls and source replay](../../../tests/reference/m2c_oblique_wave/c02-sampled-normal-20261206/verification.json)

A separate trial seeded the two corrector solves from their matching
predictor solutions when both stages used the same geometry epoch. The
actual sparse normal residual certified each seed. The new build passed
eight Rust controls, including rejection of a deliberately poor seed.
In job 1228 all four runs passed their physical checks, and the largest
state difference was 1.75e-13. The iteration count fell from
6,818 to 6,302, while median Heun time changed
from 39.491 to 39.472 seconds per step. The
0.047% reduction fell below the 10% gate for finer calibration.
[Corrector-seed comparison and source receipts](../../../tests/reference/m2c_oblique_wave/c02-corrector-seed-20261206/verification.json)

Another trial parallelized the vertical FFT columns by tiles. Its
controls reproduced the serial FFT binary64 words at sides 16, 17,
32 and 64. In job 1233 all four physical checks passed and both
executables produced identical stdout and checkpoint payloads. The
first comparison included the build fingerprint in the envelope
equality test. The preserved scientific payload hashes match. Both
executables used 6,818 iterations. Median Heun time changed
from 37.387 to 37.259 seconds per step, a
0.344% reduction against the 10% calibration gate.
[FFT tiling comparison and original checkpoint receipts](../../../tests/reference/m2c_oblique_wave/c02-fft-column-tiles-20261206/verification.json)

A separate comparison tested a smaller averaged Fourier shift, from
$1/16$ to $1/64$. The first two runs completed on the same eight-core
allocation. The comparison script then reused the cell-table variable for
a timing counter and stopped. The independent read-only recovery checked
the two original traces and checkpoints. Their largest state difference was
$1.83\times10^{-12}$. The smaller shift increased the solve count from
3,409 to 5,328 iterations and the median Heun step from 37.745 to 57.062
seconds. The retained pair covers two steps of each selection, and the
smaller shift missed the performance threshold for finer calibration.
[Retained traces and recovered comparison](../../../tests/reference/m2c_oblique_wave/c02-pcg-screen-retained-pair-20261207/verification.json)

#### Search for a resolution-independent preconditioner (8 December 2026)

On 7 December 2026 the owner asked for a screened-projection
preconditioner whose iteration count does not grow with resolution.
The study assembled the actual screened normal operator
$A = C^{\mathsf T} V C + S$ on the registered jittered catalogs at
$8^3$, $16^3$ and $32^3$. It used the production stopping rule
$\lVert r\rVert \le 10^{-11}\lVert b\rVert$, with the true residual
checked at exit and a zero initial guess. An ignored Rust probe and
Python scripts on the dumped sparse rows gave the same Fourier counts.

| Preconditioner | $8^3$ | $16^3$ | $32^3$ |
| --- | ---: | ---: | ---: |
| Diagonal | 298 | 701 | 1,407 |
| Averaged Fourier, shift $D/16$ (production) | 117 | 223 | 419 |
| Averaged Fourier, exact screen | 205 | 694 | 2,446 |
| Multiplicative Schwarz, radius 1, with the production Fourier preconditioner | 65 | 123 | 232 |
| Multiplicative Schwarz, radius 3 (343 cells), with the production Fourier preconditioner | — | 80 | 146 |
| Gradient auxiliary space with exact auxiliary solve | 73 | 131 | — |
| Smoothed-aggregation AMG | 208 | 430 | — |

Every variant grew by 1.8–2.2 times per doubling of $N$. Frequency-weighted
shifts, longitudinal penalties and two-level Jacobi–Fourier cycles
did the same. The jittered quadratic shared-face curl has three exact
kernel vectors at $8^3$, against 528 on the regular lattice. It
therefore has no exact discrete gradient. Its near-kernel of about
$N^3$ modes sits at high lattice frequency and differs from the
averaged operator's kernel. The lowest preconditioned eigenvalue fell
from 0.058 to 0.018 between $8^3$ and $16^3$. At $8^3$, 24% of the
eigenvalues lie below 0.2, so deflation would need a large basis.
Auxiliary-space and multigrid theory for curl problems needs an exact
or $h$-accurate discrete gradient. The averaged and jittered row
gradients both have curl norms that grow with $N$.

Radius-3 patches cut the $32^3$ count 2.9 times. Each iteration then
needs two extra operator applications and dense patch solves, so the
trial is not cheaper than the production preconditioner. The jittered
fixed reruns therefore keep the averaged-screen executable. A
resolution-independent solver needs a research coarse space, such as
local spectral (GenEO-type) modes, or a curl with an exact discrete
gradient. The second option changes the method. The owner closed the
item with this study and pursues neither option.
[Measurements, spectra and decision](../../../tests/reference/m2c_oblique_wave/c02-screen-preconditioner-study-20261208/study.json) ·
[Rust probe patch](../../../tests/reference/m2c_oblique_wave/c02-screen-preconditioner-study-20261208/probe.patch) ·
[Analysis scripts](../../../tests/reference/m2c_oblique_wave/c02-screen-preconditioner-study-20261208/analysis/)



Job 1124 compared eight and sixteen physical cores in alternating
order from the same travelling-wave step-two checkpoint. The four
replays of steps three and four produced identical scientific traces
and checkpoints. Median Heun step time fell from 41.06 to 30.79 seconds
on sixteen cores.
[Same-checkpoint layout comparison](../../../tests/reference/m2c_oblique_wave/c02-averaged-travelling-thread-layout-20261206/verification.json)

The next standing and travelling calibrations use the registered $64^3$
rigid jittered catalog with all 262,144 original generators. Each native
job starts the averaged-periodic-screen executable tested in job 1101
and takes two accepted steps at cap $T/1024$. Each allocation has 16
physical cores and 48 GiB. Separate jobs check the original cell words,
four Heun stages, six physical limits and final checkpoint. This gives
an initial setup, memory and per-step cost measurement before committing
to either complete period.
[Registered inputs and Slurm release receipts](../../../tests/reference/m2c_oblique_wave/c02-rigid-jitter64-averaged-calibration-20261206/release.json)

Both $64^3$ calibrations passed all six independent physical checks.
The standing steps took 460–477 seconds and the travelling steps took
378–392 seconds. The screened projections accounted for 92.4–93.7% of
step time. Each projection took 1,603 or 1,604 iterations. Geometry and
operator reuse made their measured per-step costs negligible. At the
measured step rates, a cap-limited 1,025-step period would take about
134 hours for standing and 110 hours for travelling, above the 12-hour
registered budget. These estimates use the two-step calibrations.
[Fine timing, stage iterations and physical reviews](../../../tests/reference/m2c_oblique_wave/c02-rigid-jittered-fine-measurements-20261206/verification.json)

Four coarse registrations now use the same averaged-screen binary as
those fine calibrations. Both $8^3$ cases passed their independent checks
through 128 steps and both $16^3$ cases passed through 257 steps.
The largest absolute change in normalized magnetic error across the
four cases was $4.26\times10^{-14}$ relative to the preceding build.
[All four coarse period reviews](../../../tests/reference/m2c_oblique_wave/c02-rigid-jitter-averaged-common-ladder-20261206/coarse-periods-verified.json)

Job 1169 checked the original
step-four travelling checkpoint at $32^3$, then released job 1170 for
the first 128-step segment on 16 physical cores. The measured prefix
gives an estimated native period time of 4 hours 35 minutes.


Job 1205 advanced the same checkpoint chain through step 260
(50.78% of the period). The 256 additional Heun stages passed the
recorded gas, magnetic-mean, GCL and projection checks. Neither face
reconstruction side used a fallback. The largest true projection
residual was 1.01e-11. The controller released job 1252 from
the verified step-260 checkpoint.
[Second accepted segment and continuation receipts](../../../tests/reference/m2c_oblique_wave/c02-rigid-jitter-averaged-common-ladder-20261206/n32-segment002-verification.json)

The original $32^3$ travelling simulation reached the full period at
step 513. Its first independent reviewer passed a raw trace to a gzip
reader. The replacement verified the same stitched bytes and passed
all six physical checks. Its archived exporter lacked the segmented
Slurm provenance reader. The current reader published the unchanged
measurement with a final magnetic error of 14.58%. Both failed
allocations and the completed measurement are archived.
[Coarse periods, released continuation and original review receipts](../../../tests/reference/m2c_oblique_wave/c02-rigid-jitter-averaged-common-ladder-20261206/verification.json)
[Recovered original travelling period](../../../tests/reference/m2c_oblique_wave/c02-rigid-jittered-fine-measurements-20261206/original-travelling-period.json)

The averaged-screen build also completed all 513 steps of the same
travelling period. Its four continuation jobs took 4 hours 12 minutes
of native time. Independent job 1301 passed all six physical checks
through 1,026 Heun stages. The final magnetic error was 14.5808%.
The largest absolute difference across the reported endpoint fields
and diagnostics was $1.06\times10^{-13}$ relative to the original period.
This confirms the faster preconditioner reproduces the measured
$32^3$ evolution. The finest-grid accuracy and order gates remain open.
[Averaged-screen period and verified predecessor records](../../../tests/reference/m2c_oblique_wave/c02-rigid-jitter32-averaged-full-period-20261207/verification.json).

### Full rigid jittered periods at 64³

Both $64^3$ rigid jittered waves continue from the independently reviewed
two-step calibrations in jobs 1150 and 1152. The chain reuses their
averaged-screen executable, case, catalog and step-two checkpoints. Each
segment resumes the previous checkpoint on 16 cores and rechecks the gas
budget, mean field, GCL, projection residual, positivity and reconstruction
fallbacks before it submits the next segment. The last segment submits the
same independent full-period reviewer used for the $32^3$ chain.

| Wave | Seed job | First segment | Steps per segment | Native time estimate |
| --- | ---: | ---: | ---: | ---: |
| Travelling | 1427 | 1428 | 38 | 119.6 h |
| Standing | 1430 | 1431 | 31 | 146.5 h |

The calibrations exceeded the 12-hour planning envelope, so the native
budget was revised to 160 hours before launch. The final time, cap
$T/1024$ and all thresholds are unchanged. The first standing seed (job
1429) stopped before any native step because it checked the initial header
with the travelling-wave reference velocity. Its records are archived with
the corrected launch.
[Driver, receipts and seed qualifications](../../../tests/reference/m2c_oblique_wave/c02-rigid-jitter64-averaged-period-20261207/release.json) ·
[Gate status](../../../docs/galaxy/M2C_GATE_STATUS.md#c02-family-matrix)

A harmonic fit on both completed $32^3$ rigid jittered periods found
99.998% of the analytic amplitude at initialization. At one period,
attenuation of the fitted mode dominates the volume-weighted field
error on both traces.

| Wave | Final amplitude / analytic amplitude | Phase shift (rad) | Squared field error in fitted mode |
| --- | ---: | ---: | ---: |
| Standing | 90.53% | −0.00280 | 98.93% |
| Travelling | 85.10% | −0.00360 | 99.69% |

The first reader rejected the rigid-rest-frame headers. The corrected
replay matched both full native trace hashes, all 1,026 Heun stage records
per trace and the independently measured magnetic L1 errors. The finest
endpoints still determine the registered convergence decision.
[Harmonic fits and replay source](../../../tests/reference/m2c_oblique_wave/c02-rigid-jitter32-period-harmonics-20261206/verification.json)

On the original $16^3$ rigid jittered catalogs, jobs 1199 and 1200
measured the response to halving the compact face jump. They evaluated
the same Riemann flux using
$Q'_L=(3Q_L+Q_R)/4$ and $Q'_R=(Q_L+3Q_R)/4$. The pair mean and face
orientation are preserved. Each probe matched the original projected
and analytic magnetic words for all 4,096 cells.

| Wave | Original amplitude rate | Half-jump amplitude rate | Reduction in initial damping |
| --- | ---: | ---: | ---: |
| Standing | −2.230 | −1.127 | 49.46% |
| Travelling | −3.968 | −1.996 | 49.69% |

Both tangent comparisons passed the residual, volume-integrated field
and zero-fallback checks. The extra phase-rate error was at most
0.0055 radians per code time. Both probes meet the registered screen
for a bounded evolution comparison. These measurements cover the
initial time.
[Paired probes, face control and replay source](../../../tests/reference/m2c_oblique_wave/c02-projected-half-jump-20261206/verification.json)

Both matched $32$-step evolutions passed every independent physical
check at the same endpoint, approximately $T/8$. The standing magnetic
error fell from 7.98% to 5.17% of the analytic amplitude, and the
travelling error fell from 12.63% to 7.58%. Restarting at step 16
reproduced the uninterrupted native traces and checkpoints exactly.
Jobs 1223 and 1225 started the full-period continuations from the
passing step-32 checkpoints. Independent reviews 1224 and 1226 follow
those exact runs.
[Matched windows, restart controls and full-period release](../../../tests/reference/m2c_oblique_wave/c02-projected-half-jump-window-20261206/verification.json)

Both $16^3$ rigid jittered continuations reached $T$ at step 257.
The independent reader binds the measured catalog to the registered
original case and the evolved trace to the actual half-jump arguments.
Jobs 1230 and 1231 passed all six physical checks on the two original
runs. The first review attempts refused the short-window invocation
label. The replacement reviews reassembled the same trace bytes.

| Wave | Original normalized magnetic error | Half-jump error | Error reduction | Half-jump amplitude / reference | Half-jump phase (rad) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Standing | 48.48% | 30.08% | 37.96% | 67.73% | −0.06691 |
| Travelling | 64.70% | 43.84% | 32.24% | 53.96% | −0.18130 |

The magnetic errors are volume-weighted $L_1$ divided by the imposed
wave amplitude. A read-only fit on the original full-period traces
measured reductions in harmonic amplitude deficit of 38.87% for standing
and 34.33% for travelling. Absolute phase error also fell, by 0.00777 and
0.00645 radians respectively. The $32^3$ and $64^3$ accuracy and
convergence measurements for this candidate remain open.
[Full-period measurements and original execution receipts](../../../tests/reference/m2c_oblique_wave/c02-projected-half-jump-full16-20261206/verification.json)

At $32^3$, both eight-step windows passed their bounded physical checks.
The half-jump change lowered the harmonic amplitude deficit by 48.60% for
standing and 49.15% for travelling. Total normalized magnetic error fell
by 3.12% and 8.54%, below the 15% continuation threshold for both waves.
The initial magnetic error was 0.3445% of the wave amplitude in all four
runs, and the paired runs used the same projected initial field.
[Standing review](../../../tests/reference/m2c_oblique_wave/c02-half-jump-window32-20261206/standing.json) ·
[Travelling review](../../../tests/reference/m2c_oblique_wave/c02-half-jump-window32-20261206/travelling.json)

A separate standing-wave diagnostic reapplied the screened fit on the
same $32^3$ initial geometry. The first two corrections reproduced the
original magnetic error. Eight corrections lowered it from 0.3445% to
0.2490% of the wave amplitude, a 27.72% reduction. The independently
matched snapshot retained the same 32,768 cells, prescribed gas
integrals and magnetic mean, and all initial pressures were positive.
This diagnostic measures the starting field for the next paired
evolution comparison.
[Initial fit and regression controls](../../../tests/reference/m2c_oblique_wave/c02-rigid-initial-eight-fits-20261207/verification.json)

Two controls failed on both the original and the diagnostic builds. The
unprojected low-beta split had nonpositive recovered thermal pressure,
and the exact standing lattice gave a zero residual in the restart test.
The revised controls require the pressure rejection on that same input
and exercise an iterative restart with a dyadically displaced generator.
The projected low-beta event still checks the full incoming and outgoing
exchange. All 31 moving-3D controls passed on the updated branch after
formatting and strict Clippy.
[Branch control results](../../../tests/reference/m2c_oblique_wave/c02-revised-regression-controls-20261207/verification.json)

Compare two full $8^3$ jittered standing periods at cap $T/128$ on the
same build and registered rigid catalog. Both use projected initial
cell averages. Each runs in a separate four-CPU, 16 GiB allocation on
the same compute node. The independent comparison reconstructs both
sets of physical checks and transforms positions, winding, conserved
gas and magnetic fields into the laboratory frame. Require the same
accepted-step count, the established $10^{-8}$ normalized field and
gas comparison, and at least a factor of two in native wall time before
using this path at finer resolutions. The registered full-period error
and convergence thresholds still apply.

The matched runs accepted 128 steps. Native wall time fell from 443.72
to 38.28 seconds on `nnew002`, a factor of 11.59. The final normalized
state difference was $1.11\times10^{-14}$, and the maximum transformed
geometry difference was $2.61\times10^{-14}$. Both endpoints passed the
six physical checks. The first rest-frame review compared the projected
potential with the unprojected centroid formula. Job 756 replayed the
unchanged native trace with the corrected projected-initial check, and
job 757 passed the pair comparison. Job 759 advances the projected
$16^3$ rigid standing wave, with its independent review in job 760.
[Build and original release](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-frame-20261206/release.json) ·
[Matched result, replay and finer release](../../../tests/reference/m2c_oblique_wave/c02-rigid-rest-frame-20261206/verification.json) ·
[Frame comparison](review_slurm_rigid_frame.py) ·
[Existing boost norms](#joint-fluid-and-mesh-boosts).

### Contiguous coefficients for the screened curl transpose

Store each column's gradient coefficients next to its source row indices.
The transpose still sums the original oriented terms in the same order.
On the fixed jittered $16^3$ standing wave, alternate two measurements per
build on the same four reserved CPUs. Each measurement starts from the
original mesh and takes two accepted steps at cap $T/256$. Median Heun
time fell from 28.18 to 15.00 seconds, a 46.8% reduction. Peak resident
memory rose by 6.5%. All six physical checks passed in each run, with
identical scientific traces and iteration counts.

The original whole-file checkpoint comparison failed across the two
builds. The separate audit verified identical saved state bytes and
validated both build fingerprints and the envelope checksum in each
file. Each executable rejected the other executable's checkpoint before
a stage. Both resumed their own checkpoint and produced the same
third-step trace.

At $32^3$, job 690 repeated the two-step comparison with 32,768 cells
and 258,850 faces on four CPUs. Heun time fell from 607.17 to 271.74
seconds (55.25%) and total wall time fell from 1,145.86 to 628.82
seconds (45.12%). Peak resident memory rose by 6.37%. Independent job
691 passed the physical and timing checks and verified exact matches
in the scientific output, solver iteration counts and checkpoint state.
The period controller, job 702, accepted that review and released job
709 from the packed build's own second-step checkpoint. It completed
accepted steps 3–34 in 4,551 seconds. The partial conservation,
geometric and positivity checks passed. Job 758 continues from the
step-34 checkpoint. The full-period physical review remains pending.
A follow-up trial stored both curl actions in contiguous arrays with
one offset per row or column. Jobs 717 and 718 reproduced the scientific
trace, solver iteration counts and checkpoint state exactly on the same
two $32^3$ steps. Heun time decreased by 6.27% against the registered 10%
threshold. Peak resident memory increased by 0.29%. The implementation
retains the qualified packed transpose layout.
[Timing, restart audit and larger comparison](../../../tests/reference/m2c_oblique_wave/c02-packed-transpose-20261206/verification.json)

### Fourier solve for the mesh-scaled screen

The original eight-thread $64^3$ calibration completed 16 accepted steps.
Its forecast was 275,433 seconds, above the 43,200-second allocation.
Each of the first two Heun stages needed 390 conjugate-gradient iterations
across the two screened solves. [Original calibration and runtime hold](../../../tests/reference/m2c_oblique_wave/c02-scaled-64-standing-calibration-b19fec8c63/hold.json).

For a uniform periodic lattice the rows of the shared curl are translates.
Map the actual owners to lattice indices and transform one assembled row.
For each Fourier mode with stencil symbol $g$, set $w=\sqrt V g$.
The corresponding screened normal matrix is
$Q-ww^\ast$, where $Q=\operatorname{diag}(|w|^2+S_i)$ and $S$ is the
original mesh-scaled screen. Solve this diagonal plus rank-one system in
Fourier space using the same scalar screen, then evaluate the relative
residual against the full assembled sparse matrix. A direct result must
meet $10^{-11}$. The sparse conjugate-gradient path handles other meshes
and any Fourier candidate that misses this tolerance. Both normal solves
still run for each stage of the mesh-scaled profile.

First compare the two solves on shuffled owners of the same regular mesh.
Check that a deliberately different sparse row triggers the fallback and
that the Fourier coefficients match at one and four threads. Use the same
published $64^3$ standing catalog, 16-step calibration, cap, eight threads,
and 32 GiB as before. Recompute the wall-time forecast by charging setup
and the first four accepted timesteps at their measured cost, then
projecting the remaining timesteps with the maximum of the next twelve
accepted-step costs. Release a full period only after the actual build,
solver checks, positivity, conservation, mean field, geometry and runtime
checks pass. Reuse the original published catalogs for the four spatial
levels, all on the new binary. The original 2% error and 1.8 order
thresholds govern the complete ladder.

The Newton build passed formatting, strict Clippy for the MHD package, and
locked metadata checks for both the workspace and MPI build. All seven
screened-solver controls passed. The fixed $8^3$ standing period passed all
independent physical checks through 256 stages. It used zero conjugate-gradient
iterations, and its final magnetic error agreed with the original
mesh-scaled run to $2.22\times10^{-16}$.

Slurm job 494 was submitted for the matched $64^3$ calibration on the
alternate volume and was pending at submission. The original 16-step
calibration's 275,433-second forecast was reproduced by the independent
calibration reader. The new $64^3$ runtime and full standing-wave ladder
still require measured results. [Build, controls and calibration release](../../../tests/reference/m2c_oblique_wave/c02-mesh-scaled-fourier-3aa56f2d/verification.json).

The compute-node check found that GNU time was unavailable. Job 494 was
cancelled before allocation, and job 495 keeps the original executable,
catalog, 16-step request and resource limits. Its launcher measures
elapsed time and child peak RSS with Python. The corrected launcher
completed four $16^3$ steps with eight checked stages and no
conjugate-gradient iterations. The new $64^3$ timing remains pending.
[Corrected launch and timing checks](../../../tests/reference/m2c_oblique_wave/c02-mesh-scaled-fourier-3aa56f2d-portable-timing/verification.json).

Job 495 reached the compute node and exited before its first accepted
step. The default executable admitted 32,768 generators, and the
$64^3$ catalog contains 262,144. Build the large-mesh executable with
the existing geometry budget feature and check both reported capacities
before staging the calibration.

```sh
cargo build --locked --release -p mhd-vector-pot --example m2c-alfven \
  --features moving-mesh/large-geometry-budget
target/release/examples/m2c-alfven geometry-limits
```

The two limits are the product-mesh and indexed-mesh generator counts.
The $64^3$ continuation pins the feature-enabled binary throughout
calibration, the four resolution runs and any checkpoint restarts.
[Original failure and verified feature build](../../../tests/reference/m2c_oblique_wave/c02-large-geometry-budget-20261205/verification.json)

The original Fourier build completed the $16^3$ fixed standing period in 37.46
seconds on the Newton login host. Independent review passed all 514
stages and reproduced the published magnetic error and phase to within
$2.3\times10^{-16}$. The four-step $32^3$ test also used zero
conjugate-gradient iterations. Slurm job 496 completed that build's full
$32^3$ period in 822 seconds. Its separate review, job 497, passed all
1,026 stages and measured 2.2234% relative magnetic L1 error.
[Standing-wave review and original submission receipts](../../../tests/reference/m2c_oblique_wave/c02-mesh-scaled-fourier-standing16-32-3aa56f2d/verification.json).

The feature-enabled $8^3$ and $16^3$ periods passed their independent
reviews and matched the previous magnetic error and phase within
$2.3\times10^{-16}$. The feature-enabled $64^3$ calibration, Slurm
job 522, completed its 16 accepted steps in 243 seconds with zero
conjugate-gradient iterations and 8.37 GiB peak RSS. The same 16-step
forecast rule gave 3.68 hours for a full period, compared with 76.51 hours
from the previous calibration.

Job 523 finished the feature-enabled $32^3$ period. Review job 524
passed the physical checks and then failed when its older reducer
received the final Newton receipt command. The corrected reducer
replayed the retained review and reproduced all 1,026 stages and the
2.2234% magnetic error. Job 536 independently replayed the original
native output and closed the missing receipt.
[Verified feature-enabled $32^3$ period](../../../tests/reference/m2c_oblique_wave/c02-fourier-standing-newton-reducer-recovery-20261205/review536/verification.json).

Jobs 525 and 526 were still unstarted and were canceled. Job 537 runs
the original $64^3$ input after job 536 succeeds. Job 538 uses the
verified reducer and its matching input module to review the $64^3$
output after successful native exit.
[Measured calibration and original submissions](../../../tests/reference/m2c_oblique_wave/c02-fourier-standing-newton-20261205/verification.json) ·
[Retained failure, receipt replay and new scheduler identities](../../../tests/reference/m2c_oblique_wave/c02-fourier-standing-newton-reducer-recovery-20261205/verification.json).

Use the same convergence reducer for Newton login controls and Slurm
periods. Attach each independently measured period to its exact digest
receipts before evaluating the four resolutions.

```sh
python3 -B benchmarks/m2/alfven/review_evolution.py newton-period \
  case.json review.json inputs.sha256 origin.json period.json
python3 -B benchmarks/m2/alfven/review_evolution.py ladder \
  n8/period.json n16/period.json n32/period.json n64/period.json ladder.json
```

The origin records the digests of the input manifest, native stdout and
review as `input_manifest_sha256`, `native_stdout_sha256` and
`review_sha256`. Set `kind` to `login` for the Newton controls or to
`slurm` with the distinct decimal `native_job_id` and
`review_job_id` strings. The reducer checks four complete endpoints on
the same binary, then applies the registered 2% error and 1.8 order
thresholds. [Verified Newton 8³ and 16³ inputs to the ladder](../../../tests/reference/m2c_oblique_wave/c02-mesh-scaled-fourier-newton-ladder-3aa56f2d/verification.json).

The feature-enabled $8^3$, $16^3$ and $32^3$ reads reproduced their
archived period reports byte for byte with the same reducer staged for
$64^3$. Their relative magnetic errors were 50.356%, 16.994% and
2.223%. Slurm job 561 waits for the successful $64^3$ review in job
538, checks the original finest input and review receipts, then
applies the unchanged full-period convergence gates.
[Verified inputs and reduction dependency](../../../tests/reference/m2c_oblique_wave/c02-standing-period-ladder-20261205/verification.json)

### Mesh-scaled checkpoint segments

The mesh-scaled profile can advance a bounded number of accepted steps per
allocation. Keep the wave, catalog, timestep cap and executable pinned
throughout the chain.

```sh
m2c-alfven evolve-mesh-scaled-residual-segment-v1 standing catalog.txt 8 1024 128 first.bin
m2c-alfven resume-mesh-scaled-residual-segment-v1 standing catalog.txt 8 1024 128 first.bin next.bin
```

Record stdout and stderr separately for each segment. Use
`stitch_residual_segments.py CASE period.raw STDOUT STDERR CHECKPOINT ...`
in allocation order to verify the parent hashes and reconstruct the
complete raw period. A segmented spatial qualification uses one binary
for all four grid sizes.

On Newton the $8^3$ standing period split after 47 steps and finished
after 81 more. The verified combined trace matched the uninterrupted
2,592,398-byte output. The original residual commands reproduced their
scientific trace, and four rejection checks covered wrong profiles, a
changed timestep cap and a checkpoint from another executable.
[Restart, replay and compatibility evidence](../../../tests/reference/m2c_oblique_wave/c02-mesh-scaled-segment-control/verification.json).

Slurm selects the resume command from the registered reconstruction
profile. The integrated worker passed 43 Python controls and all 92
coupled Rust tests. On the fixed jittered $8^3$ mesh, the projected
standing wave advanced steps 1 through 64 in one Slurm array and steps
65 through 128 in another. The separate physical review passed all six
checks. The stitched 6,592,157-byte trace reproduced the earlier complete
period byte for byte, including the 41.81% final magnetic L1 error.
[Integrated build, checkpoint receipts and full-period review](../../../tests/reference/m2c_oblique_wave/c02-integrated-projected-slurm-a31a7346/verification.json).

### Fixed jittered continuation

On the fixed jittered $64^3$ mesh, both waves reached the first checkpoint
after 128 steps and 256 Heun stages. Both reproduced the verified calibration
prefix. Each used eight threads and peaked at 21.42 GiB. The native standing
and travelling runs took 4.92 and 5.01 hours, including setup, or 138.4 and
141.0 seconds per accepted step. The acquired checkpoint and trajectory
digests were independently verified against the receipts. Full-period
integration continues from these checkpoints before the endpoint accuracy review.
[First checkpoint and timing evidence](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-first-checkpoints-20261204/verification.json)

Newton job 412 continued the fixed jittered standing wave from step 444
through step 589 with eight threads. Its native run took 3 hours 26 minutes,
or 85.33 seconds per accepted step across this interval. The acquired
trace, parent linkage and sealed checkpoint were verified on the alternate
shared volume. The full-period endpoint comparison remains open.
[Acquired traces, timing and restart identity](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-standing-checkpoint-589-20261204/verification.json)

The travelling task closed its next checkpoint after 145 steps, from
step 438 to 583. Its native run averaged 86.86 seconds per step with
eight threads. The raw trace and sealed checkpoint verified on the
alternate volume. The controller had aged out the task record by
collection time. [Travelling restart and native output evidence](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-travelling-checkpoint-583-20261204/verification.json)

Newton array 493 resumes these two fixed jittered waves from steps 589
and 583. Each task allows up to 256 accepted steps on eight cores with
32 GiB and a 12-hour Slurm limit. Both parent traces passed the stage-clock
reader, and the compute-host preflights verified the original executable
and loader. The shared reader also reproduced all 6,592,415 bytes of an
archived 128-step period. The two native continuations write to node-local
scratch and publish their checked outputs to the staged volume.
[Continuation cases, preflights and Slurm submission](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-next-residual-lnnew26-20261204/verification.json)

Both array 493 tasks exited before evolution because the scratch copy
omitted three files listed in the input manifest. The launcher now copies
every shared manifest member and the selected case, then checks the
copied bytes. Both scratch preflights reproduced their original case,
parent checkpoint and dynamic library selections before native execution.
Array 542 queues the same two continuations from steps 589 and 583.
[Original failures, scratch preflights and replacement array](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-scratch-recovery-20261205/verification.json).

Both tasks in array 542 exited at scratch input verification. The
submission reused the original working directory, which made Slurm
resolve the relative worker filename to the original script. Array 558
specifies the corrected worker, its working directory and its log
destination explicitly. The submitter verified the script stored by
Slurm byte for byte before releasing the held array. Both cases retain
the same scientific inputs and checkpoints.
[Failed launch evidence and verified replacement](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-batch-binding-20261205/verification.json) · [Bound submission](submit_slurm_residual_array.py)

Each task now has a dependent continuation controller. Standing
controller 609 depends on successful task `558_0`, and travelling
controller 610 depends on `558_1`. The controller checks the original
worker's exit receipt and file hashes, replays its accepted stage
clock and links the sealed checkpoint. If the wave still has time
remaining, it runs the original program and loader preflight and
releases one new allocation for that task. The allocation retains
eight CPUs, 32 GiB and the original 12-hour limit.

Both archived parents at steps 589 and 583 passed the preparation and
loader preflights. The checks reproduced the original resume requests,
rejected a changed parent digest and rejected an out-of-array task.
The first check exposed a duplicate hold-flag constraint in the
submitter. The final controller accepts the original held receipt and
places one hold flag in the submitted successor command.
[Preflight and original dependency receipts](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-after558-20261206/verification.json) · [Continuation controller](advance_slurm_residual_segment.py)

Standing job 796 and travelling job 803 both reached the exact period
$T=1/\sqrt{14}$ after 1,025 steps. The missing intermediate REANA segments
were recovered from their original allocations. Their native traces and
all 120 checkpoint pieces match the recorded hashes and the checkpoints
used by Slurm. Job 923 compared the two final magnetic fields with their
native exported references and measured relative errors of 1.164% and
1.719%, respectively. Job 920 independently certified the shared periodic
tessellation and checked all 262,144 cells and 2,070,686 shared faces in
each final snapshot. Both final magnetic errors pass the registered 2%
limit, at 1.16366% for standing and 1.71862% for travelling. Both endpoints
and their final-segment stages passed the six physical checks.
[Independent finest endpoint review](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-period-recovery-20261206/finest-endpoint-pair.json)

Job 936 checked the original initial snapshots, all six linked native
segments per wave and the full predictor and corrector clocks. Job 937
joined that evidence to the exact final snapshots. Both full periods
passed all six physical checks across 2,050 stages per wave. The highest
normalized gas and mean-field errors were $6.95\times10^{-14}$ and
$4.68\times10^{-14}$, respectively. The largest projection residual was
$9.04\times10^{-12}$. Both waves maintained positive density and
pressure with zero geometric-conservation residual and zero face
fallbacks.
[Full-period physical checks and all 12 original execution identities](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-period-recovery-20261206/finest-full-periods.json)

The earlier coarse replays used a different binary. The new $8^3$ replays
use the exact finest executable and both passed all six independent
physical checks. Both matching $16^3$ replays also passed those checks
through 257 accepted steps. Their relative magnetic errors were 35.49%
for standing and 67.94% for travelling. Both matching $32^3$ runs
completed 513 accepted steps with the same $T/(16N)$ timestep cap
and passed all six checks.
[Native endpoints and read-only recovery](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-period-recovery-20261206/verification.json) · [Independent 16³ reviews](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-period-recovery-20261206/coarse16.json)

The two common-executable fixed jittered wave ladders passed from
$8^3$ through $64^3$. The orders fitted over the finest three grids
were 2.465 for standing and 2.652 for travelling, above the 1.8
threshold. The finest relative magnetic errors were 1.164% and
1.719%, both below 2%. All eight original full periods passed their
individual physical checks.
[Measured ladders](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-period-recovery-20261206/common-binary-ladders.json) · [Coarse and finest evidence receipts](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-period-recovery-20261206/common-binary-ladder-receipt.json)

![Measured magnetic error and phase lag for oblique Alfvén waves on fixed 3D meshes](../../../docs/images/m2c_moving/fixed-wave-residual-correction.png)

The figure uses the archived numerical reports and harmonic fits.
[Plotting script](plot_fixed_wave_results.py)

### Coarse fixed and rigid wave matrix

Each endpoint passed its own independent full-period physical review with
zero face fallbacks. The $8^3$ jittered rigid waves used cap $T/128$. Each
other row contains both registered caps.

| Resolution and mesh | Motion | Reviewed periods | Magnetic error / transverse amplitude |
| --- | --- | ---: | ---: |
| $8^3$ regular and jittered | Fixed | 8 | 65.35–69.09% |
| $8^3$ regular | Rigid | 4 | 68.54–69.17% |
| $8^3$ jittered | Rigid | 2 | 68.45–68.76% |
| $16^3$ regular | Fixed | 4 | 18.27–49.12% |
| $16^3$ regular | Rigid | 4 | 40.82–60.60% |
| $16^3$ jittered | Fixed | 4 | 35.49–67.94% |

The matrix reused the previously reviewed regular fixed travelling
endpoint at each resolution. The finest-error and order decisions use
the independently reviewed spatial ladders for each wave, mesh, motion
and timestep cap. [12 reviewed $8^3$ endpoints](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/coarse-n8-fixed-regular-rigid/verification.json) · [2 reviewed jittered rigid $8^3$ endpoints](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/n8-jitter-rigid-lower-cap/verification.json) · [8 reviewed regular $16^3$ endpoints](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/coarse-n16-regular/verification.json) · [4 reviewed jittered fixed $16^3$ endpoints](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/n16-jitter-fixed/verification.json)

With the translated covering boxes, the jittered rigid $8^3$ standing
wave passed independent review at both registered caps. Its lower-cap
trace matched the original executable byte for byte. The travelling
wave at the upper cap also passed independent review.
[Three additional reviewed periods](../../../tests/reference/m2c_oblique_wave/c02-shifted-cover-rigid-n8-matrix-20261203/verification.json)

At cap $T/512$, the $32^3$ regular fixed standing wave measured 3.77%
magnetic error. The regular rigid standing and travelling waves measured
7.71% and 12.32%, respectively. All three passed independent positivity,
gas budgets, geometric conservation, mean field, projection and zero
fallback checks. [Fixed standing and rigid travelling reports](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/n32-fixed-standing-rigid-travelling/verification.json) · [Rigid standing report and original workflows](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/n32-regular-rigid-standing/verification.json)

For the regular rigid $64^3$ entries, calibrate the projected-initial
residual profile in the rigid mesh rest frame. Use the original
regular rigid catalog, the already reviewed checkpoint-control
executable and cap $T/1024$. Each wave gets 16 accepted steps on
eight cores with 32 GiB. The independent reviews check the initial
catalog and conservation baseline, positivity, projection, GCL,
mean field and face coverage for all 32 stages. Retain the timing
breakdown and checkpoint for the subsequent full-period decisions.
[Registered regular rigid catalogs and full-period resources](../../../tests/reference/m2c_oblique_wave/6b65d5afa4/motion-n64.json).

The matching regular rigid $8^3$ and $16^3$ waves use the same
executable and projected initialization for their full periods at
cap $T/(16N)$. The $32^3$ waves first measure 16 accepted steps to
set the continuation budget. Each run has a separate original
catalog binding and independent physical reviewer.

The four same-build coarse periods passed their independent physical
checks. At $8^3$ the final magnetic errors were 64.93% for standing and
72.13% for travelling. At $16^3$ they fell to 33.30% and 53.25%.

Both finer resolutions passed the independent review of the first 16
accepted steps for each wave. The original travelling review used the
standing-wave header. Reviews 1029 and 1030 consumed the same native
traces and checkpoint receipts with the travelling-wave header. The
first continuation allocations start at step 16 and each can accept
up to 256 additional steps before saving another checkpoint.

| Resolution | Standing first segment | Travelling first segment | Standing estimated native period | Travelling estimated native period |
| --- | ---: | ---: | ---: | ---: |
| $32^3$ | 1039 | 1040 | 14 min | 14 min |
| $64^3$ | 1041 | 1042 | 5 h 05 min | 3 h 44 min |

The estimates use the slowest measured accepted step, initialization
and the registered timestep cap. On the regular rigid $64^3$ prefixes,
Heun advances took over 99% of the timed per-step work after geometry
and operator reuse. The four refined endpoints and their independent
reviews still determine the convergence result.
[Coarse periods, calibration and exact checkpoint releases](../../../tests/reference/m2c_oblique_wave/c02-regular-rigid-checkpoint-release-20261206/verification.json)

Both $32^3$ waves completed 513 accepted steps with zero face fallbacks.
Independent reviews 1059 and 1069 passed the full-period physical
checks. The final magnetic errors were 5.66% for standing and 10.53%
for travelling, each lower than at $16^3$. The $64^3$ endpoints are
required for the finest-grid error and spatial order tests.
[Full-period physical reviews and verified trace identities](../../../tests/reference/m2c_oblique_wave/c02-regular-rigid-checkpoint-release-20261206/n32-periods.json)

Slurm jobs 1125 and 1126 attach to the original $64^3$ checkpoint
sequences. The preparation rechecked the six independently reviewed
coarse periods. Each controller releases its spatial fit after the
original finest-period review succeeds. The reducer uses all four
registered resolutions and applies the finest-three order cut at 1.8
and the finest relative field-error limit of 2%.
[Exact scheduler dependencies and six coarse period identities](../../../tests/reference/m2c_oblique_wave/c02-regular-rigid-ladders-20261206/verification.json)

Both finest waves passed the third checkpoint segment through step 784.
Jobs 1130 and 1129 copied the corresponding checkpoints for the final
native segment. Their convergence controllers waited on those exact jobs.
[Passing checkpoints and final segment releases](../../../tests/reference/m2c_oblique_wave/c02-regular-rigid-ladders-20261206/last-native-block-started.json)

Both regular rigid ladders passed. Independent jobs 1166 and 1164
reviewed the $64^3$ standing and travelling waves at one period after
1,025 steps. The fitted orders were 2.738 and 2.613 against the 1.8
minimum. Their respective finest magnetic errors were 0.748% and
1.423% against the 2% limit. All eight physical reviews used the common
projected-initial rest-frame executable.
[Independent reviews and four-resolution reductions](../../../tests/reference/m2c_oblique_wave/c02-regular-rigid-full-period-ladders-20261206/verification.json)

![Standing and travelling Alfvén-wave magnetic error on regular rigid meshes](../../../docs/images/m2c_moving/regular-rigid-full-period-ladders.png)

The owner made `compact-cell-averages-projected-initial-v1` the single C02
configuration on 7 December 2026. The regular fixed families were then
rerun with it at all four resolutions, on the same qualified executable
(source `63e37d09`, binary `8c2813ee`). Each case ran one uninterrupted
full period (jobs 1436–1450, even numbers), followed by an independent
replay review (the next odd job) and a ladder fit (1452 standing, 1453
travelling). Both ladders passed. The finest-three orders were 2.907
(standing) and 2.702 (travelling) against the 1.8 minimum. The $64^3$
magnetic errors were 0.169% and 0.991% against the 2% limit. The $64^3$
periods took 14,257 s and 13,413 s.
[Reviews, ladder fits and the archived case records](../../../tests/reference/m2c_oblique_wave/c02-regular-fixed-projected-20261208/verification.json)

The jittered fixed families were rerun with the same profile on the
averaged-screen executable of the jittered rigid ladders (source
`61f817a0`, binary `2b7edc30`). The $8^3$ and $16^3$ periods ran in one job
each (jobs 1458–1465). The $32^3$ and $64^3$ periods ran as checkpointed
chains after an $8^3$ fixed-frame restart control (job 1466). Every
reviewed period passed the budget, mean-field, GCL, projection, positivity
and face-coverage checks.

| Wave | $8^3$ | $16^3$ | $32^3$ | $64^3$ |
| --- | ---: | ---: | ---: | --- |
| Standing | 41.81% | 14.14% | 1.989% (jobs 1467, 1471, 1495; review 1500) | stopped at 3.3% of the period |
| Travelling | 70.61% | 52.79% | 10.32% (jobs 1468, 1472, 1496; review 1506) | stopped at 3.8% of the period |

On 8 December 2026 the owner closed M2c with a scoped qualification, and the
$64^3$ chains were cancelled. Neither jittered fixed family therefore has a
projected-initial ladder verdict. The earlier residual-correction ladders
for both families still pass.
[Jittered fixed periods and stopped chains](../../../tests/reference/m2c_oblique_wave/c02-jitter-fixed-projected-20261208/verification.json) ·
[Scoped close](../../../docs/galaxy/M2C_GATE_STATUS.md#scoped-close-owner-decision-8-december-2026)

The fixed standing wave on the same $32^3$ catalog also passed its physical
review at cap $T/1024$. Magnetic errors at $T/512$ and $T/1024$ were
3.76723% and 3.76740% of the wave amplitude, respectively. Both runs used
the same executable and initial cell data.
[Matched timestep and independent reviews](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/n32-fixed-standing-timestep-comparison/verification.json)

The fixed travelling wave on its $32^3$ regular catalog also passed at
both caps. The executable and starting snapshot matched byte for byte.
Halving the cap changed the final magnetic error from 8.55222% to
8.55499% of the wave amplitude, a relative change of 0.0323%. This
measures timestep sensitivity on one grid. The spatial qualification
uses the original finest-three order and $64^3$ error limits.
[Travelling-wave comparison and independent reviews](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/n32-fixed-travelling-timestep-comparison/verification.json)

Both fixed jittered $32^3$ waves also completed 513 steps at cap $T/512$
and passed the independent physical checks. The initial magnetic error
was 4.55% in both cases. The final errors were 6.16% for the standing wave
and 13.96% for the travelling wave. These are intermediate spatial
refinements. Both ladders still require the $64^3$ result.
[Jittered full-period reports and original workflow receipts](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/n32-jitter-fixed-periods/verification.json)

The fixed-jitter reviewer certifies the periodic tessellation once when the
stored endpoint positions and windings agree exactly. It checks each
snapshot's field values, oriented polygons and shared-face handles against
that geometry. Three REANA controls covered the shared reconstruction,
corruption in either snapshot and a rigid boundary crossing. Four
alternating reviews of the original $16^3$ travelling period reproduced
its report byte for byte. Median review time fell from 221.20 to 112.41
seconds in the same four-CPU allocation.
[Fixed-jitter review measurements and control receipts](../../../tests/reference/m2c_oblique_wave/c02-fixed-jitter-reviewer-reuse-20261203/verification.json)

### Cost of the screened solve

Each Krylov iteration in the screened induction solve applies the shared-face
curl and its volume-weighted transpose. The curl evaluates one output cell
per sparse row. The transpose stores the incoming row and term indices in
the original accumulation order so its output cells can run independently
on the same Rayon team. Both actions keep their per-cell sums in order, and
the Krylov dot products still reduce in cell order.
On the frozen REANA build, the $8^3$ control reproduced the original
scatter's binary64 words, the serial correction, iteration count and
residuals with one and two threads. The independent face-action residual,
moving-face ledger and captured rigid GCL regression also passed.
[Screened curl](../../../crates/mhd-vector-pot/src/moving3/projection.rs) ·
[Four original controls](../../../tests/reference/m2c_oblique_wave/c02-screen-parallel-068c4741cd/verification.json)

A screened solve now reuses the weighted curl, normal-action and
preconditioned-residual work vectors across its Krylov iterations. The
row, transpose and scalar reduction orders are unchanged. Four separate
REANA controls passed, including an independently accumulated normal
action and two restart controls. In the paired fixed-mesh trials, both
executables reproduced the original science words through four accepted
steps.

| Fixed mesh | Median baseline Heun time | Median reused-buffer Heun time |
| --- | ---: | ---: |
| Jittered $16^3$ | 19.81 s | 16.28 s |
| Regular $32^3$ | 27.61 s | 25.68 s |

[Matched trials and exact control results](../../../tests/reference/m2c_oblique_wave/c02-screen-buffer-20261203/verification.json)

### Resume an ordinary residual-correction period

The residual-correction executable can save an accepted step and resume it
with the same mesh catalog, wave, timestep cap and executable. Each
checkpoint binds the accepted step number, time, solver state and geometry
rebuild witness. The resumed trace continues the original stage numbers and
writes the final snapshot when it reaches the common end time.

A fixed jittered $8^3$ travelling wave at cap $T/128$ ran in two REANA
workflows, with a checkpoint transfer at accepted step 47. The independent
review verified both original workflows and their checkpoint link, then
recomputed the full-period geometry and physical checks. The assembled
128-step trace reproduced all 6,592,415 bytes of the earlier reviewed
period. A separate fresh-process control reproduced the uninterrupted
trace and rejected six invalid continuations or fragment orders.
[Workflow identities, raw fragment hashes and physical review](../../../tests/reference/m2c_oblique_wave/c02-residual-checkpoint-chain-20261203/verification.json)

Four fresh processes also reproduced all 6,592,543 bytes of the earlier
independently reviewed jittered rigid $8^3$ period at cap $T/128$.
[Rigid restart and native build records](../../../tests/reference/m2c_oblique_wave/c02-rigid-restart-and-matched-cost-20261203/verification.json)

A spatial ladder can now use both ordinary full periods and independently
reviewed periods assembled across checkpoints. The reducer checks every
checkpoint link and lists the original native workflow IDs for each
resolution. All four resolutions still use the same executable, wave,
mesh and cap family, and the same accuracy and conservation gates. Four
REANA controls passed, including a replay of the report from the actual
128-step period across two workflows.
[Ladder controls and the original chain replay](../../../tests/reference/m2c_oblique_wave/c02-checkpoint-ladder-reader-20261203/verification.json)

A mixed REANA and Slurm review now follows the same checkpoint chain.
Pass the original workflow directories and the Newton case directories in
order to `review_residual_segments.py`, with `--slurm-from` set to the
zero-based index of the first Slurm case. The review verifies the Slurm
submission, staged inputs, executable, runtime libraries and native output
receipts. Each accepted checkpoint retains its producer's workflow or job
identity. The spatial reducer applies the same convergence and error limits
to the resulting period.

On Newton, the original 47-step REANA segment and the 81-step Slurm
continuation reproduced all 6,592,415 bytes of the $8^3$ travelling wave.
Using the same reader and allocation, the mixed and REANA-only chains
produced identical physical measurements and passed all six checks. One
stage mean-field diagnostic differed from the archived REANA report by
one binary64 ULP. The initial import failure, cross-platform comparison
and five passing reader controls are recorded with the matched result.
[Mixed-scheduler review and original receipts](../../../tests/reference/m2c_oblique_wave/c02-slurm-mixed-period-20261204/verification.json)

Both fixed jittered $64^3$ two-step restart checks finished on Newton
with eight threads each. They reproduced the original REANA stage and
face-reconstruction traces byte for byte and wrote hash-verified Slurm
checkpoints. The earlier attempts reached the 1,800-second child timeout
before writing a stage trace. With the child limit increased to 7,200
seconds, the same checks completed in 1,866 and 1,869 seconds. Slurm
released the two 145-step continuations after both short checks passed.
Full-period accuracy requires the independent review.
[Restart inputs, traces and checkpoint hashes](../../../tests/reference/m2c_oblique_wave/c02-slurm-jitter64-restart-20261204.json)

### Short runs for thread and resource calibration

The coupled stages compute cell fits, gradients, limited traces and face
Riemann fluxes on the same Rayon team. Face results are collected in
bounded batches. The incidence updates and diagnostic callbacks keep
their original face and owner order. Each shared face still produces one
flux, and both cells receive the original ordered contributions.

`m2c-alfven calibrate-compact-cell-averages-v1 WAVE CATALOG THREADS CAP_COUNT STEPS`
advances the requested number of ordinary Heun steps with the same CFL
and timestep cap as the full-period run. Its compact trace records the
two stage diagnostics, checkpoint digest, separate initialization time
and time spent inside each accepted step. The short run measures runtime
and permits comparisons across thread counts before a full-period
allocation. The final magnetic error and spatial order use the separate
full-period outputs.

Prefix an ordinary wave evolution, checkpoint segment or compact
calibration with `--time-stages` to record wall time on stderr.
`C02_INIT_WALL` records
solver initialization. Each `C02_STEP_WALL` line gives the accepted step
number and four binary64 hexadecimal times in seconds, in order of path
preparation, endpoint tessellation, geometry operators and the Heun
advance. Each `C02_HEUN_WALL` line for the timed certified advance gives
the accepted step number and four durations inside the Heun advance.
They cover the predictor projection, predictor rates, corrector
projection and accepted-state rates in that order. The full Heun
duration also includes the two trial updates, swept volumes and the
accepted state capture. The scientific trace remains on stdout.

Three four-step measurements reproduced the archived residual-correction
stage words exactly. In the $8^3$ rigid jittered run, tessellation took
93.04% of the recorded step time and operator construction took 4.76%.
On the fixed jittered runs, the stationary epoch was reused and the Heun
advance accounted for more than 99.9% of the recorded step time. These
short measurements concern the start of each period.
[Timing streams, matched cases and regression controls](../../../tests/reference/m2c_oblique_wave/c02-wave-phase-timing-20261203/verification.json)

The residual-correction command
`m2c-alfven calibrate-compact-cell-averages-residual-correction-v1 WAVE CATALOG THREADS CAP_COUNT STEPS`
times four steps of the repeated solve. The standing-wave calibration
reproduced the recorded stage values of the original $32^3$ run bit for
bit. At $64^3$ on eight threads, the four accepted steps took 26.12–28.46
seconds each and peak RSS was 8.34 GiB. Initialization plus 1,025 steps at
the slowest measured rate projects 8 hours 7 minutes. This released the
full-period standing wave on the original residual-correction binary
at cap $T/1024$ with eight threads, 32 GiB and 12 hours.
[Actual calibration records and standing-wave release](../../../tests/reference/m2c_oblique_wave/c02-residual-standing-calibration-20261203/verification.json)

On the $32^3$ fixed jittered mesh with 258,850 shared faces, initialization
took about eight minutes and the accepted steps took 21.93–23.60 seconds.
The four-step projections were 3 hours 28 minutes for the travelling wave
and 3 hours 30 minutes for the standing wave. Both full periods started on
the original residual-correction binary at cap $T/512$ with four threads,
16 GiB and four hours per workflow. [Actual jittered timing and release](../../../tests/reference/m2c_oblique_wave/c02-residual-jitter-fixed-calibration-20261203/verification.json)

On the earlier residual-correction executable, both $16^3$ jittered rigid
waves reached the four-hour native limit at cap $T/256$. The standing wave
recorded 52 complete steps through $0.203125T$. The travelling wave
recorded 60 through $0.234375T$. The short initial calibration had projected
about 2 hours 16 minutes for a period. Future allocations for these rigid
cases need timing from later in the trajectory.
[Original timeout receipts and retained stage records](../../../tests/reference/m2c_oblique_wave/c02-rigid-jitter-walltime-20261203/verification.json)

A checkpointed continuation reproduced all 52 accepted steps of the
original jittered rigid standing prefix, then reached $T$ in 257 steps
across nine workflows. The independent physical review passed all six
checks over 514 Heun stages. Its final magnetic error was 62.16% of the
transverse amplitude. The full C02 accuracy gate remains open.
[Nine native segments, original timeout and independent review](../../../tests/reference/m2c_oblique_wave/c02-rigid-jitter-standing-period-20261203/verification.json)

A harmonic fit paired this period with the fixed jittered standing wave
at the same $T/256$ cap. All 4,096 initial generator positions matched,
and both initialized the magnetic mode at 0.6273 of its reference
amplitude. The final ratios were 0.6154 on the fixed mesh and 0.3233 on
the rigid mesh. Phase lags were 0.0299 and 0.1232 radians, respectively.
Attenuation accounted for over 98.9% of the squared fitted mode error
in both trials. The initial fitted potential amplitude matched the
analytic mode. Its final amplitude ratios were 0.9779 and 0.5146, while
the normalized magnetic-to-potential mode gain spanned
0.6273–0.6293 across the four snapshots. The two executable revisions
used the named residual-correction reconstruction.
[Fitted fields, initial geometry and independent endpoint identities](../../../tests/reference/m2c_oblique_wave/c02-jitter-standing-harmonics-20261203/verification.json)

A matched initial-rate comparison used the same compact residual
reconstruction and reproduced all 4,096 initial cell records for each
motion. On the rigid mesh, the low-dissipation donor changed the fitted
amplitude rate of the raw transport term from −10.148 to −0.083 per
unit of code time. With the common finite-volume target and the screened
correction, the total rate moved from −1.946 to −1.879. The fixed-mesh
total changed from 0.949 to 1.005. The donor choice is diagnostic at the
initial state. The original review workflows stopped on a missing archive
manifest. Both independent reviews passed after receiving that manifest
with the same probe outputs.
[Measured terms, input identities and review receipts](../../../tests/reference/m2c_oblique_wave/c02-compact-residual-donor-20261203/verification.json)

The regular standing ladder's mesh-scaled screen was also checked at
$t=0$ on the same fixed and rigid jittered $16^3$ catalogs. Both screens
used one binary and reproduced all 4,096 initial records, geometry
rates, raw transport rates and finite-volume target words within each
pair. Comparison with the earlier executable found identical initial
geometry and a maximum magnetic word difference of $1.11\times10^{-16}$.

| Motion | Residual screen | Amplitude rate | Phase-rate error | Off-mode RMS rate |
| --- | --- | ---: | ---: | ---: |
| Fixed | Original | 0.9491 | 13.3685 | 1.8774 |
| Fixed | Mesh-scaled | 1.0661 | 13.4897 | 3.5115 |
| Rigid | Original | −1.9464 | 13.0773 | 3.3605 |
| Rigid | Mesh-scaled | −1.7923 | 13.2246 | 6.3613 |

The analytic phase rates are zero in the fixed case and $3\pi$ in the
rigid case. The finite-volume target's phase-rate errors were 13.4966
and 13.2190. The mesh-scaled solve moved the initial result closer to
the finite-volume target and increased the off-mode rate on both
meshes. This separates the target's spatial error from the effect of
tighter screening. The screen covers the initial rates. Each
full-period candidate has its own accuracy and convergence gates.
[Four native probes, matched input identities and measured rates](../../../tests/reference/m2c_oblique_wave/c02-mesh-scaled-jitter-rate-screen-20261206/verification.json)

The original $32^3$ regular rigid travelling wave at cap $T/1024$ also
reached the four-hour native limit. Its trace contains 788 complete
intervals through $0.76953125T$.
[Original tight-cap timeout receipt](../../../tests/reference/m2c_oblique_wave/c02-residual-n32-rigid-tightcap-walltime-20261203/verification.json)

Matched initial four-step trials on that same $16^3$ mesh preserved all
stage words. Median travelling-wave time changed from 150.08 to 140.46 s.
Median standing-wave time changed from 474.85 to 490.03 s. Each wave used
its own allocation and paired both executables there. These measurements
cover the initial steps.
[Paired runtime and exact stage checks](../../../tests/reference/m2c_oblique_wave/c02-rigid-restart-and-matched-cost-20261203/verification.json)

All six short runs completed and the fixed $16^3$ full-period replay
reproduced the archived native bytes. The paired short runs matched
checkpoint digests and stage words across their thread layouts.

| Mesh | Threads | Time for four accepted steps |
| --- | ---: | ---: |
| Fixed $32^3$ | 1 / 4 | 24.60 / 14.56 s |
| Fixed $64^3$ | 4 / 8 | 117.94 / 93.68 s |
| Rigid $64^3$ | 4 / 8 | 369.59 / 287.25 s |

These are wall times from the individual REANA allocations. The first
fixed travelling $64^3$ period uses eight threads, 32 GiB and the
registered $T/1024$ cap. The slower measured rigid steps project
beyond the full-period 12-hour allocation. Each ladder uses one frozen
executable for all four resolutions.
[Measured calibrations, byte replay and first full-period release](../../../tests/reference/m2c_oblique_wave/c02-parallel-stage-calibration-e2c7f5f8c6/verification.json)

The regular fixed travelling wave completed the four-resolution ladder
at cap $T/(16N)$. The final magnetic errors for $N=8,16,32,64$ were
66.87%, 50.51%, 9.52% and 2.254% of the transverse amplitude. The
finest-three order was 2.243. All four endpoints passed the independent
physical checks. The ladder failed the registered 2% finest-error
limit, so the C02 accuracy gate remains open. The 64³ workflow reached
$T=1/\sqrt{14}$ in 1,025 steps with a normalized gas-budget drift of
$2.94\times10^{-19}$ and zero recorded mean-field drift.
[Four original endpoint reviews and failed ladder verdict](../../../tests/reference/m2c_oblique_wave/c02-fixed-travelling-four-resolutions-20261203/verification.json)

![Fixed travelling Alfvén wave magnetic error across four resolutions. The 64³ point is above the 2% accuracy limit.](../../../docs/images/m2c_moving/fixed-travelling-wave-ladder.png)
[Plot source](plot_spatial_ladder.py)

With batched screened-curl setup, four accepted steps at eight threads
took 83.29 s on the fixed mesh and 258.44 s on the rigid mesh. The paired
allocations used the same inputs and retained exact stage and fallback
records. The original cross-build check required equal complete
checkpoint hashes. Those envelopes bind each executable, and their
hashes differ. The four regular fixed and rigid 8³ wave runs reproduced
every cell, polygon and accepted stage record across the two builds.
The 64³ per-cell cross-build comparison remains pending.
[Timing records and original check](../../../tests/reference/m2c_oblique_wave/c02-screened-short-comparison-952ee51705/verification.json)
· [Complete 8³ native replay](../../../tests/reference/m2c_oblique_wave/c02-screened-short-comparison-952ee51705/n8-full-period-cross-build.json)

### Geometry over the timestep

The fixed-support certificate follows each exact vertex of the initial cell
through the affine generator path. The determinant of its three defining
planes must keep a strict sign on the closed interval. Each remaining plane
must keep a strictly positive slack or stay incident to that vertex for the
whole interval. The test catches a transient or tangent contact even when
both endpoints agree. [Exact vertex-support certificate](../../../crates/moving-mesh/src/three_d/kinetic/contact/predicates.rs).
Five independent REANA controls passed on the frozen `f0c51bf17f` build.
[Workflow and artifact manifest](../../../tests/reference/m2c_oblique_wave/c02-vertex-support-f0c51bf17f/verification.json).

The periodic index uses the occupied spatial bins to bound the initial
covering radius by $R$. In the frame of a common generator drift, let $M$
bound the displacement of any generator during a step. An image that can
touch an owner cell must have initial separation at most $2R+4M$ from
that owner. The index compares the squared initial separation against the
exact dyadic bound $8R^2+32M^2$. The remaining sites retain the full path
image inventory, including winding and self-images. [Moving index](../../../crates/moving-mesh/src/three_d/oracle/indexed/motion.rs).
Both moving-index controls and both static indexed regressions passed on the
frozen `80c92cef57` build. [Workflow and artifact manifest](../../../tests/reference/m2c_oblique_wave/c02-motion-index-80c92cef57/verification.json).

The wave driver uses the indexed certificate when the rigid and Cartesian
proofs do not apply. It checks every cell over the affine interval and
compares the rebuilt endpoint's supporting planes by persistent ID and
continuous image. The unchanged-support path reuses the coupled predictor,
corrector and per-face geometric correction. [Coupled advance](../../../crates/mhd-vector-pot/src/moving3.rs).

On stationary meshes, the solver can reuse the geometry, metric operators
and reconstruction fits when every generator retains its original
coordinate words and winding. Three REANA controls passed on `42e8174f61`.
The stationary 27-cell wave control reproduced the checkpoints and
predictor and corrector exchanges from three steps with fresh geometry.
The moving-face ledger and restart controls also passed.
[Original build and control records](../../../tests/reference/m2c_oblique_wave/c02-stationary-42e8174f61/verification.json)

The deforming C02 campaign still requires a controller that advances through
support changes and includes each transient face in the accepted time
integration. [Certified event intervals](../../../docs/galaxy/CERTIFIED_LINEAR_PATH_EVENT_SPEC.md).

The indexed witness query certifies the owner and peer on a single
represented periodic cloud. It reuses the occupied-bin cover and exact
half-space clipping, then matches both polygons in their shared lifted
chart. The event planner can cache that index per rounded stage time and
query the face associated with each continuous lifetime. Each eventual
fluid stage still builds and checks its complete geometry.
[Indexed face queries](../../../crates/moving-mesh/src/three_d/oracle/indexed.rs) ·
[Certified event planner](../../../crates/mhd-vector-pot/src/moving3/event.rs)

The calibration command
`m2c-alfven event-clock WAVE CATALOG THREADS CAP_COUNT` uses the actual
initial wave CFL bound and the selected timestep cap. It records the
continuous lifetime bounds, rounded witness times and the number of
intervals in each of the three refinement schedules. Its resource limits
use the registered small event reference. The command stops before the
first fluid update. Full deforming-wave validation still needs independent
event and flux evidence along the evolution.

On the regular $8^3$ shear cloud, the coupled initialization rejected a
non-simple moving periodic vertex before producing a clock. The geometry
probe `m2c-alfven geometry-clock WAVE CATALOG THREADS CAP_COUNT` uses the
same nominal cap and certifies the path before constructing gas or curl
rates. It has a separate output schema and a velocity-bound certificate.
A fluid branch checks the certificate's velocity words against the
accepted state. A coupled stage at the cubic start still needs a
validated path derivative and a consistent magnetic reconstruction.
[Original initialization refusal](../../../tests/reference/m2c_oblique_wave/c02-regular-shear-start-073028f6cc/verification.json)

REANA completed both initial $8^3$ shear clocks on the registered
$T/128$ interval. The jittered case constructed the coupled initial
state and applied its CFL bound before planning.

| Catalog | Positive face components | Rounded witness clouds | Intervals at levels 8 / 9 / 10 | Native time |
| --- | ---: | ---: | ---: | ---: |
| Regular geometry | 3,036 | 1 | 256 / 512 / 1,024 | 284.8 s |
| Jittered coupled initial state | 4,068 | 8 | 270 / 526 / 1,038 | 1,670.8 s |

The archive audit checks each rounded stage against the printed root
bounds and reconstructs the three schedules with their guard knots.
Seven jittered components have a bound inside the macro interval.
The measurements stop before the first physical step.
[Clock traces and verified input receipts](../../../tests/reference/m2c_oblique_wave/c02-first-shear-clocks-20261202/verification.json)

### Coupled step at the initial Cartesian split

`m2c-alfven metric-event-step WAVE CATALOG THREADS CAP_COUNT LEVEL`
uses the periodic metric-supported shared-face curl from initialization
onward. On a certified branch, the old stage uses the outgoing tangent
at a Cartesian split. If the predictor ends on a split, it uses the
incoming tangent there. The accepted state on the same geometry stores
the outgoing rate for the next interval. Both directions use the same
cell-average curl and screened solve at the split. Smooth stages use the
metric tangent. A non-Cartesian derivative failure still stops the trial.
[One-sided geometry and field reconstruction](../../../docs/galaxy/CURL_3D_MEAN_SPEC.md#one-sided-polygon-moments-at-a-cartesian-departure).

The first coupled pilot uses the archived regular $8^3$ shear catalog
with each analytic wave, a cap of $T/128$ and event level 8. It plans the
same complete geometry interval and advances its first certified Heun
step. The trace retains both meshes, the derivative sides, both screened
residuals and all predictor and corrector shared-face exchanges. Check
both stage pressure and density, the configured mean within $10^{-9}$
of the initial magnetic scale, gas conservation within $10^{-10}$ of
its registered scales, and the geometric volume closure within $10^{-12}$
of each cell volume. These are first-interval checks. Complete event
coverage, refinement and the full-period accuracy gates follow.

The metric checkpoint records the magnetic reconstruction, the donor
and the accepted curl tangent. The restart control approaches a
Cartesian root from a sheared cloud and checks the incoming update,
then restarts the accepted state and checks the outgoing rate.

The compiled restart control measured an $8.67\times10^{-19}$
maximum potential residual for the incoming corrector. Substituting
the outgoing rate produced a $7.17\times10^{-10}$ residual on the
same predictor. The checkpoint rebuilt byte for byte and the next
step used the outgoing tangent. Both ordinary restart and stationary
geometry regressions passed on the same build. The independent first
step reader passed its exact exchange and changed-ledger controls.
[Build, controls and both physical start receipts](../../../tests/reference/m2c_oblique_wave/c02-metric-event-step-controls-180081c92c/verification.json).

Both original first-step attempts stopped at the rebuilt endpoint when
rounded face vertices gave a nonpositive fan weight. Neither completed
a physical step. [Original attempts and captured output](../../../tests/reference/m2c_oblique_wave/c02-metric-event-step-original-nonpass-180081c92c/verification.json).

On these meshes the static clipper
had already validated the exact orientation and positive area. The
moving derivative now uses the checked triangle areas and displacements
from the exact fan anchor on such faces. Each of these displacements is
rounded directly. The registered first shear knot is also a separate
regression. It checks that the original rounded computation collapses
at least one triangle, the retained areas recover the same face area,
and the oriented area rates close around every cell. The independent
reader also integrates the exact rational polygons. It compares every
positive face area within $10^{-10}$ relative error before checking
its flux. The separate thin-triangle control covers identical rounded
vertices with a nonzero exact area.

The repaired source passed formatting, strict Clippy, release build and
test discovery. Its three restart and stationary controls passed. The
512-cell shear control hit the 600-second child timeout. A separate
allocation uses the same binary and test selector with a 1,800-second
child limit.
[Build and timeout receipts](../../../tests/reference/m2c_oblique_wave/c02-face-preflight-history-20261202/verification.json)

The longer allocation passed. The endpoint contained 3,087 positive-area
faces and three triangles whose rounded vertices gave a nonpositive area.
The retained weights recovered each face area and the largest normalized
oriented area-rate residual was $1.13\times10^{-16}$. The same build then
released both original $8^3$ wave inputs for the corrected first step.
[Measured geometry, verified uploads and both workflow starts](../../../tests/reference/m2c_oblique_wave/c02-512-fan-control-e73d5e4481/verification.json)

The indexed clipping comparison uses the same registered 512-cell
endpoint and its original prescribed velocities. It times both builders
with four threads and compares every cell and shared face, including the
oriented vertex-support cycles and both owners' incidences. Relative
volume and area differences, absolute metric differences in the unit
box and absolute motion-rate differences must stay within $10^{-10}$.
The motion comparison covers the face flux, cell volume and centroid
rates and the area-vector and covariance derivatives.

On the four-thread REANA allocation the all-pairs geometry took
264.36 seconds and the indexed geometry took 1.25 seconds. The
3,087 faces matched in vertex support and orientation. The measured
differences in the exported volumes, areas, metrics and derivatives
were zero. The periodic metric trial uses the indexed rebuild for
the irregular 512-owner endpoint.
[Timed geometry and motion-rate comparison](../../../tests/reference/m2c_oblique_wave/c02-indexed-shear-b9e4b70ec8/verification.json)

The first reruns each emitted a complete two-stage ledger and 3,087
shared-face exchanges. Their analytic endpoint writer then rejected a
negative tetrahedron volume from rounded vertices after seven cells.
The benchmark now uses the checked fan area $A_{\triangle}$ and bisector
distance $d$ to evaluate $A_{\triangle} d / 3$ on those faces. The owner
chart determines the triangle order. The exact reviewer still checks
the full endpoint against independently reconstructed polygons.
[Both complete ledgers and partial endpoint records](../../../tests/reference/m2c_oblique_wave/c02-first-step-reference-export-nonpass-e73d5e4481/verification.json)

Both repaired wave runs completed their first interval and exported both
512-cell states. Independent review found 1,551 born faces among the 3,087
shared exchanges. The largest relative face-area discrepancy was
$3.35\times10^{-16}$ and the largest corrected volume discrepancy was
$1.26\times10^{-14}$. Both cellwise gas ledgers reproduced the accepted
conserved states at the recorded precision. The repaired workflows took
472–474 seconds. The earlier attempts took approximately 995 seconds and
stopped at the analytic export. The result qualifies the recorded first
intervals. Continued topology evolution and full-period convergence have
their own gates.
[Verified first steps, native controls and independent results](../../../tests/reference/m2c_oblique_wave/c02-metric-first-verified-9ddeaf111d/verification.json)

`m2c-alfven metric-event-window WAVE CATALOG THREADS CAP_COUNT LEVEL`
advances the same private branch through every interval on the certified
plan, including compulsory face samples. It records both stage ledgers
and the recomputed mesh at each accepted knot. The closing
`EVENT_WINDOW_END` record identifies the verified interval count and
the terminal tick. One such window covers one capped timestep of the
wave. The separate `metric-event-step` command still captures the first
interval with the original trace format.

The indexed event planner can use the configured indexed geometry limit.
Each owner's exact proof retains the same image, root and basis limits.
The next resolution check uses the registered regular and jittered
deforming standing-wave catalogs with 4,096 owners and a cap of 256.
Each first-step check requires a complete geometry clock from the same
executable and catalog. The independent reader links the actual two
weighted stages and face ledger to that clock, rebuilds both periodic
meshes from the recorded coordinates and verifies the gas budgets and
mean field. This check covers one coupled interval. The whole-window,
full-period and convergence gates are evaluated separately.
[Scaled first-step reader](review_scaled_metric_event_step.py)

The scaled build passed formatting, strict Clippy, release build and
compile-only test discovery on REANA. Four focused controls passed.
The rigidly translating 16³ product fixture checked 12,288 canonical
faces at their certified rounded stages in 115 seconds with four threads.
[Scaled build and control receipts](../../../tests/reference/m2c_oblique_wave/c02-scaled-event-d6df38a703/verification.json)

The regular deforming 8³ replay reproduced all 532,090 native clock
bytes, including 3,036 face witnesses and all three refinement counts.
Peak child RSS was 49.3 MiB in the scaled run and 2,164 MiB in the
original. The two measured native times were 476 s and 285 s,
respectively. Both runs declared four threads. This was an exact
clock replay across two builds and allocations.
[Clock replay and measured resources](../../../tests/reference/m2c_oblique_wave/c02-scaled-event-d6df38a703/replay.json)

The next indexed implementation certifies face components with exact
normal-triple determinants and augmented quadruple determinants. Every
vertex of a bounded full-dimensional cell has an independent normal
triple. Cramer's rule gives the sign of each remaining plane's slack
from the triple and the corresponding augmented determinant. The
roots of these polynomials delimit all changes in vertex feasibility
and in the incident planes. The public exhaustive classifier retains
its full minor inventory. Three REANA controls checked equality with
its exact component endpoints and stage choices, certified outer
pruning, and a compulsory weighted flux stage.
The 8³ replay again matched the whole original trace. This allocation
measured 213 seconds and 42.0 MiB of peak child RSS with four threads.
[Vertex-basis controls](../../../tests/reference/m2c_oblique_wave/c02-face-basis-3398813e4e/verification.json) ·
[Exact replay](../../../tests/reference/m2c_oblique_wave/c02-face-basis-3398813e4e/replay.json)

The same 8³ geometry clock was replayed in a separate eight-thread REANA
allocation with the same executable and catalog. Apart from the thread
count in its header, all 532,090 output bytes matched the four-thread
replay. Native wall time was 408 seconds with eight threads and 213
seconds with four. Both allocations requested 16 GiB. Keep four threads
for the current larger-clock runs based on this measured pair.
[Clock bytes and resource comparison](../../../tests/reference/m2c_oblique_wave/c02-basis-worker-replay-3398813e4e/verification.json)

A separate build expanded each augmented determinant along its offset
column using cached exact normal cofactors. All four selected controls
passed, including a direct coefficient comparison and the coupled
weighted-flux-stage control. The four-thread replay matched all
532,090 original clock bytes. It took 338 seconds versus 213 seconds
in the earlier allocation. Retain the earlier geometry path for the
current 16³ runs.
[Exact control and performance trial records](../../../tests/reference/m2c_oblique_wave/c02-cached-normal-clock-26ff01b128/verification.json)

At 16³, the original scaled regular and jittered runs reached the
3,420-second native cap before producing a complete face plan. Their
peak child RSS was 78.2 and 85.5 MiB. Both cases were resubmitted with the
verified basis executable, using the same catalogs, runner and REANA
resources. The original reports and new workflow identities are retained
together. [Timeout and recovery evidence](../../../tests/reference/m2c_oblique_wave/c02-scaled-n16-original-d6df38a703/verification.json)

Both basis runs also reached 3,420 seconds with only the clock header
and no face witnesses. The subsequent allocations allow 7,200 seconds
of native time. Each keeps four threads, 16 GiB, the exact executable,
catalog and numerical arguments. The signed-off uploads differ only in
the native and outer duration limits.
[Captured timeouts and replacement inputs](../../../tests/reference/m2c_oblique_wave/c02-basis-n16-extended-3398813e4e/verification.json)

Both longer 16³ geometry clocks completed on the original selections.
The regular and jittered clocks retained 26,428 and 32,421 face
components, respectively. Their native times were 2,919 and 5,240
seconds. The regular coupled first interval then passed independent
review on all 4,096 cells, including 14,488 newly opened faces. The
largest relative volume discrepancy was $4.97\times10^{-14}$. The
normalized gas-budget drift and configured magnetic-mean drift were
zero at the recorded precision. Its native time, including event
planning, was 1,965 seconds.
[Original clocks and regular first physical interval](../../../tests/reference/m2c_oblique_wave/c02-n16-clock-and-regular-first-step-20261203/verification.json)

The jittered first interval also passed independent review on all 4,096
cells and 32,404 shared faces. It advanced by $2.55\times10^{-7}$ in 4,577
native seconds, including event planning. The largest relative volume
discrepancy was $3.95\times10^{-15}$ and the largest scaled face exchange
difference was $4.11\times10^{-16}$. The normalized gas-budget drift and
configured magnetic-mean drift were zero at the recorded precision.
Both first intervals had zero compulsory interior face samples. The
full-period wave gates require their own output comparisons.
[Jittered first physical interval and independent review](../../../tests/reference/m2c_oblique_wave/c02-n16-jitter-first-step-20261203/verification.json)

To prepare another capped interval, use
`m2c-alfven metric-event-checkpoint WAVE CATALOG THREADS CAP_COUNT LEVEL OUTPUT`.
The driver records the clock and its exact face witnesses in the native
stream and writes the branch endpoint to a fresh checkpoint file
only after every interval completes. The final record gives the file
length and SHA-256. A level-ten checkpoint can be read with
`m2c-alfven metric-event-resume WAVE CATALOG THREADS CAP_COUNT LEVEL INPUT OUTPUT`.
The restart requires the same executable, wave, cap count and catalog
bytes. The solver rebuilds the mesh and checks the derived state before
advancing the next window from the saved physical time. A final step
that would leave an unresolved remainder is split into two intervals,
both below the original cap, so the clock reaches the represented wave
period. Scientific use of the checkpoint requires independent coverage
and physical exchange comparisons of the three refinements.

On REANA, a deforming 27-cell travelling wave completed 1,024 substeps at
level 10, saved its state, and then advanced another 257 substeps at level 8.
The resumed initial snapshot reproduced every cell and polygon word at the
previous endpoint. The terminal-clock control reached the exact represented
end time at all three refinement levels. Eight independent controls checked
the checkpoint words, winding, face coverage and comparisons.
[REANA controls and exact boundary snapshots](../../../tests/reference/m2c_oblique_wave/c02-checkpoint-controls-089d7e5048/verification.json)

The optional exact comparison of the first window hashes every physical
record against the original reviewed trace. It changes only the profile
heading and excludes the added clock, witness and checkpoint records.
The checker validates those new records separately against the original
witness schedule and the sealed endpoint before carrying forward the
independent measurements.
[Trace comparison source](reuse_first_window_review.py)

Both checkpointed 8³ traces reproduced every physical word of their
original 256-interval windows. The travelling original independently
passed all 3,036 compulsory face checks. The largest relative volume
discrepancy was $5.74\times10^{-14}$, and the normalized gas-budget
residual was $1.11\times10^{-18}$. The original standing review
recorded a transfer timeout before starting. The same workflow
resumed with its verified inputs and passed all 256 intervals and
3,036 compulsory face checks.
[Travelling review and both physical trace matches](../../../tests/reference/m2c_oblique_wave/c02-first-window-travelling-20261202/verification.json)
· [Recovered standing review](../../../tests/reference/m2c_oblique_wave/c02-first-window-standing-20261203/verification.json)

The separate travelling checkpoint review passed all 256 intervals and
3,036 face witnesses. It validated the endpoint checkpoint and joined
the byte-identical physical records to the original independent review.
The 512- and 1,024-interval refinements were submitted from that verified
case while the standing checkpoint evaluation was still uploading.
[Checkpoint and refinement submissions](../../../tests/reference/m2c_oblique_wave/c02-checkpoint-first-travelling-20261203/verification.json)

The separate standing checkpoint review also passed 256 intervals and
3,036 face witnesses. Its two finer runs were submitted from that verified
case. [Standing checkpoint and refinement submissions](../../../tests/reference/m2c_oblique_wave/c02-checkpoint-first-standing-20261203/verification.json)

Both original 512-step and both original 1,024-step workflows completed.
The recovered records bind the exact raw traces, native wall times and
four endpoint checkpoints. The two 1,024-step traces are 5.69 GB each
before compression. These are native completion receipts. Each wave
needs both independent refinement comparisons before the next window
can use its finest checkpoint.
[Four original native traces and checkpoint identities](../../../tests/reference/m2c_oblique_wave/c02-checkpoint-finer-native-20261203/verification.json)

The checkpoint reviewer can emit `--pair-records pair-records.gz` while
it reads the full trace. The file preserves the binary64 physical
face rates, stage areas and geometric conservation corrections for every
interval. It includes the original final cell words used by the paired
comparison. The review binds it to the full native digest, the initial
snapshot digest and the checked interval ledger. The comparison can use
either form of reviewed input with the same exact arithmetic and gates.
[Record format](checkpoint_pair_data.py) · [Controls](test_checkpoint_pair_data.py)

All twelve selected controls passed on REANA. On the independently
reviewed first 8³ travelling-wave step, the compact file retained all
3,087 faces and 512 endpoint cells. This reduced the compressed
comparison input from 1,493,315 to 610,470 bytes. A separate three-part
transfer verified complete reconstruction by digest.
[Byte measurement, REANA controls and release evidence](../../../tests/reference/m2c_oblique_wave/c02-pair-records-b45b0bc0fe/verification.json)

For the next checkpoint window, use the streaming transfer packer with
4 MiB parts. It checks each original member while producing the gzip
archive and reads one checked part at a time during staging. Two REANA
controls verified the exact round trip and rejection of changed files.
A separate REANA workflow restored an 8,389,385-byte prefix of the actual
standing-wave trace and its metadata byte for byte through the existing
archive reader. The three uploaded archive parts measured 4,194,304,
4,194,304 and 9,490 bytes. [Streaming implementation](stream_review_input.py) ·
[Controls and actual restored bytes](../../../tests/reference/m2c_review_transfer/streamed/verification.json)

Both deforming waves passed their independent 256-to-512-step comparisons
of the first checkpoint window. Each comparison covered 1,611,726
face/time bins. The largest scaled absolute-net exchange difference,
including the clock bound, was $2.55\times10^{-6}$ for the standing wave
and $3.43\times10^{-6}$ for the travelling wave, below the registered
$10^{-4}$ limit. The final gas and magnetic differences also passed.
Both original 1,024-step independent reviews passed all 3,036 compulsory
face witnesses. The compact records recovered by digest supplied the two
512-to-1,024-step comparisons. Each covered 3,222,312 face/time bins and
passed. The largest scaled signed flux, final gas and final magnetic
differences all stayed below the registered $10^{-4}$ limit.

| Wave | Signed exchange with clock bound | Final gas | Final magnetic vector |
|---|---:|---:|---:|
| Standing | $2.011\times10^{-6}$ | $2.051\times10^{-6}$ | $2.340\times10^{-7}$ |
| Travelling | $2.714\times10^{-6}$ | $2.589\times10^{-6}$ | $1.824\times10^{-7}$ |

Both coarse second-window workflows started from the reviewed 1,024-step
endpoint at $T/128$. Both passed independent review through $T/64$, covering
258 accepted intervals and 3,099 compulsory face samples each. The same
starting checkpoints and exact witness clocks released the 514- and
1,026-interval refinements for both waves. Both 514-interval runs passed
independent review of all 3,099 required samples. The maximum measured
face-exchange reconstruction error was $4.153\times10^{-16}$ and the
maximum relative cell-volume error was $4.463\times10^{-14}$. Both
258-to-514-interval comparisons passed. The largest scaled face-exchange
differences with the clock bound were $1.351\times10^{-6}$ for the standing
wave and $1.794\times10^{-6}$ for the travelling wave, below the registered
$10^{-4}$ limit. The final magnetic-vector L1 difference bounds were
$3.411\times10^{-8}$ and $2.663\times10^{-8}$, respectively. Both
1,026-interval runs passed independent review of the same 3,099 required
face samples. Across both, the maximum face-exchange reconstruction error
was $4.154\times10^{-16}$ and the largest relative volume error was
$5.163\times10^{-14}$. Both 514-to-1,026 comparisons passed. The largest
scaled face-exchange differences with the clock bound were
$1.205\times10^{-6}$ for the standing wave and $1.592\times10^{-6}$ for the
travelling wave. The final magnetic-vector L1 difference bounds were
$3.772\times10^{-8}$ and $2.964\times10^{-8}$, respectively. The comparisons
cover the second window through $T/64$.
[Recovered 1,024-step reviews](../../../tests/reference/m2c_oblique_wave/c02-deforming-first-window-1024-review-20261203/verification.json) ·
[256-to-512-step comparisons](../../../tests/reference/m2c_oblique_wave/c02-deforming-first-window-256-512-20261203/verification.json) ·
[512-to-1,024-step comparisons](../../../tests/reference/m2c_oblique_wave/c02-deforming-first-window-512-1024-20261203/verification.json) ·
[Coarse second-window reviews and refinement releases](../../../tests/reference/m2c_oblique_wave/c02-deforming-second-window-coarse-20261203/verification.json) ·
[Both 514-interval reviews](../../../tests/reference/m2c_oblique_wave/c02-deforming-second-window-514-20261203/verification.json) ·
[Both 1,026-interval reviews](../../../tests/reference/m2c_oblique_wave/c02-deforming-second-window-1026-20261204/verification.json) ·
[Both 514-to-1,026-interval comparisons](../../../tests/reference/m2c_oblique_wave/c02-deforming-second-window-finest-pairs-20261204/verification.json) ·
[Standing 258-to-514-interval comparison](../../../tests/reference/m2c_oblique_wave/c02-deforming-standing-second-window-pair-20261204/verification.json) ·
[Travelling 258-to-514-interval comparison](../../../tests/reference/m2c_oblique_wave/c02-deforming-travelling-second-window-pair-20261204/verification.json)

### Third-window travelling coarse continuation

The 258-interval travelling continuation advanced from $T/64$ to $3T/128$.
Its independent review passed all 3,099 required face samples. The maximum
scaled face-exchange error was $4.15\times10^{-16}$ and the maximum relative
volume error was $4.29\times10^{-14}$. The original review workflow finished
the numerical comparison and wrote the compact records. The workflow then
failed at export because its input manifest omitted the splitting script.
Both outputs were recovered from that same workflow and the compact file
matched the byte count and SHA-256 recorded by the independent reviewer.
The standing continuation passed the same 258-interval and 3,099-sample
review with the corrected exporter. Its maximum scaled face-exchange error
was $4.15\times10^{-16}$. Third-window refinement and full-period
qualification remain open.
[Travelling export recovery](../../../tests/reference/m2c_oblique_wave/c02-deforming-third-window-recovery-20261204/verification.json) ·
[Standing coarse review](../../../tests/reference/m2c_oblique_wave/c02-deforming-standing-third-window-coarse-20261204/verification.json).

The travelling comparison from 258 to 514 intervals passed on Newton.
The reducer joined the independently reviewed traces over 1,596,495
face/time bins and met the registered limits for physical exchange
and endpoint states. The adjacent 514-to-1,026-interval comparison
is a separate gate for the next window.
[Slurm comparison, input identities and exact bounds](../../../tests/reference/m2c_oblique_wave/c02-slurm-travelling-third-8-9-20261204/verification.json)

Both standing comparisons passed on Newton. The 258-to-514 and
514-to-1,026 refinements met the registered physical exchange and
endpoint limits in 1,596,495 and 3,189,555 face/time bins, respectively.
The next deforming window requires the finest travelling comparison as
well.
[Standing refinement reports and input identities](../../../tests/reference/m2c_oblique_wave/c02-slurm-standing-third-20261204/verification.json)

The finest travelling review reached its four-hour limit on Newton. Its
retained gzip prefix contains 941 of the 1,026 interval records. Slurm
cancelled the dependent comparison. A six-interval replay of the original
trace reproduced the snapshot measurements, face areas and physical
ledgers in both layouts. The four workers per snapshot took 65.84 seconds.
Three concurrent snapshots with the validator on the main process took
82.18 seconds. The recovery uses the four-worker layout and stages the
original inputs on node-local scratch. The six-hour review and its
dependent comparison are queued while the Newton compute node is drained.
[Timeout, replay measurements and recovery submissions](../../../tests/reference/m2c_oblique_wave/c02-slurm-travelling-third-fine-walltime-20261204/verification.json)

The independent deforming reviewer can now propose vertices with a dual
halfspace intersection. Exact arithmetic checks every halfspace and the
closed face surface. If certification fails or the optional library is
unavailable, the reviewer walks the exact edges. Two REANA controls
verified matching geometry across a periodic seam and rejection of an
incomplete proposal. In four alternating reviews of the original
jittered $16^3$ deforming interval, every report matched the original
review byte for byte. Median review time fell from 92.51 to 82.90 seconds
in that allocation.
[Paired review timings and exact report identities](../../../tests/reference/m2c_oblique_wave/c02-exact-dual-deforming-reviewer-20261203/verification.json)

The Fourier enclosure can round the Taylor ratio directly. For a centre
$N/D$ and an error radius $e/f$, the lower and upper grid numerators come
from rounding $2^{128}(Nf-De)/(Df)$ down and $2^{128}(Nf+De)/(Df)$ up.
This keeps the same Taylor series, error radius and rounding grid while
avoiding reduction of the large rational intermediate.

Two paired Newton replays of the first accepted interval from standing
window four reduced median independent review time from 44.74 to 28.73
seconds with two workers. All four replays produced byte-identical
reports, including all 1,024 cell Fourier enclosures, both shared-face
area inventories and the conserved-update ledger. The coherent source
bundle passed 46 controls.
[Timings, replay code and exact comparison](../../../tests/reference/m2c_oblique_wave/c02-exact-outward-rounding-20261205/verification.json)


The reviewer also represents each rational vertex $v_i$ by an integer
vector $p_i$ and a positive common denominator $d_i$. A face triangle
contributes the exact signed tetrahedral volume
$\det(p_a,p_b,p_c)/(6d_a d_b d_c)$. Its first moment uses the same
common denominator for the vertex sum. The Taylor accumulator applies
integer shifts for the powers of two. This preserves the signed-face
checks and the original outward Fourier bounds.

The standing replay from job 492 fell from 28.44 to 24.74 seconds
by the median of two trials per arm. The strongest travelling boost
from job 532 took 17.35 and 15.17 seconds in a separate matched pair.
All cell records, face inventories and physical ledgers matched the
archived results across both replays. The 47 controls passed with the
matching support modules, including a signed rational tetrahedron
with independently measured volume, centroid and Fourier bounds.
[Paired replay timings and controls](../../../tests/reference/m2c_oblique_wave/c02-exact-vertex-products-20261205/verification.json)

An $8^3$ review can dispatch all 512 cells in one ordered block. On
Newton, two matched repeats per arm measured standing interval review
medians of 13.05 seconds with the original four-worker dispatch,
12.33 seconds with one block and four workers, and 6.31 seconds with
one block and eight workers. The corresponding strongest-boost
travelling samples took 8.09, 7.58 and 4.19 seconds. Total CPU time
was comparable between the four-worker baseline and the eight-worker
sample. Every replay reproduced the original state, geometry and
conservation records.

For a new Slurm continuation, use a sealed plan with eight review
workers and an allocation of eight CPUs. The checkpoint preparer
accepts the explicit option `--review-workers 8` when its `readers/`
directory also contains the worker pool, checkpoint reader, Slurm
runner and original-image runtime helper. The native executable uses
the thread count in its registered arguments. Historical preflights
checked the original native inputs at four and eight review workers
without evolving the case.
[Worker study, prepared launch checks and source identities](../../../tests/reference/m2c_oblique_wave/c02-checkpoint-review-worker-allocations-20261205/verification.json)

Both regular shear waves completed 103 of the 256 level-eight intervals.
The next interval returned `SingularIntersection`. Two independent
initialization probes used the same executable and the exact positions
at the adjacent knots. The knot 103 probe completed and the knot 104
probe reproduced the singular-intersection error. The original partial
physical traces remain pinned to their workflow receipts.
[Window failures and adjacent-knot probes](../../../tests/reference/m2c_oblique_wave/c02-metric-window-boundary-706bfe455b/verification.json)

For a normalized vertex basis with determinant magnitude at or below
$10^{-10}$, the tangent solver uses the original dyadic bisectors. If
$x=X/\Delta$ solves $d_i\cdot x=|d_i|^2/2$, the derivative satisfies
$\Delta d_i\cdot x'=\Delta d_i'\cdot d_i-d_i'\cdot X$. The solver uses
Cramer's rule with denominator $\Delta^2$ and checks both equations on
every active plane in exact arithmetic before converting the velocity to
binary64. An exactly rank-deficient vertex or inconsistent active plane
still returns an error. Regular rounded bases use the original solve.

The repaired knot 104 used the exact solve on 18 face-vertex occurrences.
The maximum normalized area-rate closure residual was 1.31 × 10⁻¹⁶.
The repaired knot 103 reproduced the earlier native snapshot byte for
byte. The repaired standing and travelling runs each completed all
256 intervals and wrote 257 snapshots. Both native executables returned
zero. These receipts cover the first capped interval. The independent
whole-window checks and finer physical comparisons are separate.
[Exact checks and repaired adjacent-knot outputs](../../../tests/reference/m2c_oblique_wave/c02-exact-tangent-abff929f82/verification.json)

Compare the independently checked level 8/9 and 9/10 wave windows with
`compare_metric_event_windows.py`. The inputs pin both original native
streams and reviews, the shared witness clock and the same executable.
The comparator integrates the coarse two-stage face rate over every finer
time bin. It joins full periodic face keys and includes any face present
in only one branch. It checks signed and absolute-net physical exchanges
with clock bounds, and checks the final cell integrals and field against
the same 1e-4 pair tolerance. GCL differences and area exposure remain
separate measured quantities.

When the native and exact-tag widths coincide, the reducer adds each
directed contribution to both sums. It rounds each face/time contribution
on the original grid and keeps the separate clock terms for rounded widths.
All 38 selected controls passed in individual REANA workflows. The exact
report over 50,328 original standing-wave face/time bins reproduced every
bound. In one allocation, the median reduction time fell from 23.53 to
14.30 seconds. The complete 256-to-512-step standing-wave replay
reproduced the comparison report byte for byte across 1,611,726 face/time
bins.
[Exact controls and matched reduction timing](../../../tests/reference/m2c_oblique_wave/c02-exact-clock-reducer-20261203/verification.json) ·
[Complete replay and original comparison](../../../tests/reference/m2c_oblique_wave/c02-exact-clock-reducer-full-pair-20261203/verification.json)

For a coarse interval of $L$ ticks and a fine bin of $m$ ticks, let
$X/(LD)$ and $Y/(LD)$ be the two interpolated face rates using a common
rate denominator $D$. With the coarse Heun width $h$, the signed exchange
is $hm(X+Y)/(2L^2D)$. A sign crossing gives absolute exchange
$hm(X^2+Y^2)/(2L^2D|X-Y|)$.
The reducer carries the integer ratios through the difference and rounds
once per face and bin on the original directed grid. The native and exact
clock widths and their separate bounds use the same formulas.

On the first 12 fine intervals of the fourth standing window, the
original and updated reductions produced byte-identical reports over
37,224 face/time bins. In two alternating trials per version, median
reduction time fell from 29.25 to 4.94 seconds. All 30 focused controls
passed, including a sign-crossing case with different rounded and exact
clock widths.

Newton job 587 then replayed the full third travelling comparison at
258 and 514 intervals. The 1,596,495-bin report matched the original
byte for byte, including both levels' nonzero clock corrections.
The complete read and reduction took 472 seconds on one allocated CPU.
[Timing, controls and full replay receipts](../../../tests/reference/m2c_oblique_wave/c02-integer-exchange-reducer-20261205/verification.json)

### Replay beside the native C02 trace

The third travelling level-nine run produced 1,399 compressed trace
parts totalling 0.912 GiB. About 1,482 seconds elapsed between its
observed terminal status and collection of the last part, before
uploading the trace for independent review.

The next checkpoint window can run the
[`review_checkpoint_capture.py`](review_checkpoint_capture.py) process
after the native capture in the same REANA workspace. The reader
verifies the captured checkpoint and reviewed parent, reconstructs the
geometry and face exchanges from the original raw trace, and checks its
full digest. It exports the review and the same compact comparison
records used by the existing adjacent-level reducer. The full trace
stays available under the original workflow. Each physical selection
still has its own workflow and each adjacent pair has a separate
reduction. A failed native or independent replay leaves an explicit
failed review and no complete comparison inventory.

For the already completed third standing coarse window, the compact
comparison records occupy 160.3 MB and the compressed native trace
occupies 490.1 MB. The new reader passed its frozen REANA import,
byte-for-byte part reconstruction and changed-parent rejection controls.
The fourth window is gated by both adjacent comparisons on its own
third-window parent. [Replay control receipts](../../../tests/reference/m2c_review_transfer/inline/48c4af8439/verification.json).

Newton job 492 stages the level-eight standing continuation on
`/lnnew26`. It uses the two passing third-window comparisons and their
verified parent. The compute-host loader preflight passed with the
original image libraries. The Slurm worker writes its native trace and
independent replay to node-local scratch, then verifies the copied
artifacts on the shared volume. The job was queued at the recorded
submission check.
[Staged input, preflight and job receipt](../../../tests/reference/m2c_oblique_wave/c02-slurm-standing-window4-lnnew26-20261204/verification.json)

Job 492 completed the fourth standing window at event level eight.
The independent replay covered 258 accepted intervals through `T/32`
and all 3,099 required face samples. The maximum replayed face-exchange
error was $4.15\times10^{-16}$. The 514- and 1,026-interval runs use the
same reviewed third-window checkpoint and original executable.
The adjacent comparisons are scheduled after their respective runs
complete, using the reviewed compact face records.
[Results and Slurm dependencies](../../../tests/reference/m2c_oblique_wave/c02-slurm-standing-window4-lnnew26-20261204/follow-up.json) · [Pair reader](slurm_checkpoint_window_pair.py)

Job 562 queues the fifth standing window at event level eight behind
both fourth-window comparisons, jobs 547 and 548. When both pass, it
checks their exact three reviewed runs and uses the level-ten
checkpoint from job 546. It pins the unchanged native executable,
catalog, clock and resource declaration, and uses the two independently
replayed review modules. A historical preflight recreated the actual
fourth-window case from its approved third-window parent and verified
the loader. The controller also rejected an attempted advance while
either required comparison was unavailable.
[Historical preflight, exact source pins and verified Slurm release](../../../tests/reference/m2c_oblique_wave/c02-slurm-standing-window5-20261205/verification.json)

Standing job 545 passed the independent fourth-window review through
`T/32` with 514 accepted intervals and 3,099 required face samples.
The maximum scaled face-exchange error was $4.15\times10^{-16}$.
The travelling recovery job 490 independently reviewed the original
finest third-window run through `3T/128`. It covered 1,026 accepted
intervals and the same number of required samples, with a maximum
scaled face-exchange error of $4.15\times10^{-16}$. Job 491 passed the
comparison with the 514-interval third-window endpoint. Across 3,189,555
face/time bins, the largest normalized physical exchange difference
including the clock bound was $6.03\times10^{-7}$, with the final state
comparison also passing.

The checkpoint launcher now checks the reducer's exact JSON encoding of
the tolerance, `"1/10000"`. The historical preflight accepted a retained
passing comparison and rejected a different tolerance and a failed
comparison. Job 579 supersedes the unstarted fifth standing controller
562 and retains the prerequisites 547 and 548.

For the fourth travelling window, job 581 requires both passing original
third-window comparisons, a common level-nine trace and the reviewed
level-ten checkpoint. Its three dependent refinements use eight review
workers and the original four-thread native executable. Their adjacent
pair reductions require successful completion of the relevant runs.
The launch preflight recreated the three historical standing cases
and verified their loader. Job 581 completed and prepared all three
travelling refinements from the certified third-window checkpoint.
[Reviewed checkpoints and scheduler receipts](../../../tests/reference/m2c_oblique_wave/c02-slurm-checkpoint-handoffs-20261205/verification.json)

The first fourth-window travelling refinement, job 582, reached
$T/32$ and passed independent review of 258 intervals and 3,099
compulsory face samples. The finest two refinements are required for
the adjacent exchange and endpoint comparisons.
[Original coarse window, checked output inventory and comparison records](../../../tests/reference/m2c_oblique_wave/c02-slurm-travelling-fourth-coarse-20261206/verification.json)

Standing job 547 passed the fourth-window comparison from 258 to 514
intervals. Across 1,594,179 face/time bins, the largest normalized physical
exchange difference including the clock bound was $7.72\times10^{-9}$
against the registered limit of $10^{-4}$. It also passed the final state
comparison. Job 588 uses the verified integer-ratio reducer for the finer
comparison after standing job 546 finishes successfully.

The original fifth standing window waits behind job 589. That gate
uses the same successor ordinal check that rejected the travelling
handoff. Corrected gate 710 requires job 588 to pass and job 589 to fail
before it can prepare any replacement inputs. Jobs 711–713 can use either
compute node after the corrected gate verifies the checkpoint and all
three loaders. Their comparisons, jobs 714 and 715, read the interval
counts from the certified fifth-window schedules. The original jobs and
their dependency receipts are retained.
[Passing lower comparison and verified Slurm release](../../../tests/reference/m2c_oblique_wave/c02-slurm-accelerated-ladders-20261205/verification.json)

On the fifth standing window, jobs 711 and 712 independently passed
257 and 513 intervals through $5T/128$ from job 546's reviewed checkpoint.
Each review covered 3,099 required face samples. Job 714 passed the
endpoint and flux comparison over 1,590,720 face/time bins. The largest
normalized exchange difference including the clock bound was
$6.90\times10^{-9}$ against $10^{-4}$. The comparison with the finest
level remains gated on job 713.
[Original fifth-window results and lower comparison](../../../tests/reference/m2c_oblique_wave/c02-standing-fifth-lower-pair-20261206/verification.json)

Job 713 completed the finest fifth-window refinement with 1,025
intervals and passed its independent review of 3,099 required face
samples. Job 715 passed the 513-to-1,025-interval comparison through
$5T/128$. Across 3,180,588 face/time bins, the largest normalized
exchange difference including the clock bound was
$1.25\times10^{-8}$ against $10^{-4}$.

Gate 887 bound both fifth-window comparisons to the original finest
checkpoint and preflighted all three sixth-window loaders. Jobs 888 and
889 passed their 257- and 513-interval reviews through $6T/128$.
Job 891 passed the lower comparison over 1,590,348 face/time bins.
Its largest normalized exchange difference with the clock bound was
$3.31\times10^{-9}$.
[Fifth-window closure and lower sixth-window comparison](../../../tests/reference/m2c_oblique_wave/c02-standing-fifth-and-sixth-20261206/verification.json)

The finest sixth-window run, job 890, independently passed all 3,099
required face samples in 1,025 intervals. Job 892 passed the adjacent
513-to-1,025-interval comparison over 3,179,760 face/time bins. The
largest normalized exchange difference including the clock bound was
$1.03\times10^{-8}$ against $10^{-4}$. It also passed the final state
comparison. Gate 940 preflighted the three seventh-window refinements
from the certified sixth-window checkpoint.
[Sixth-window closure and seventh-window release](../../../tests/reference/m2c_oblique_wave/c02-standing-sixth-complete-20261206/verification.json)


### Recovery after the Slurm node reboot

The compute node rebooted on December 6. The fourth travelling window
kept its independently reviewed coarse endpoint from job 582. Jobs 612
and 613 restart the other two refinements from the same third-window
checkpoint, with the original case manifests. Jobs 614 and 615 compare
the adjacent refinements after their required native runs succeed.

Job 614 compared the 258-interval and 514-interval fourth travelling
runs. Its endpoint and exchange checks passed. The largest normalized
exchange difference, including the clock bound, was $2.86\times10^{-9}$
across 1,594,179 face/time bins against the $10^{-4}$ limit. The fifth
travelling gate waited for the finest run 613 and its comparison 615.
The finest run passed independent review of 1,026 intervals. Job 615
passed the endpoint comparison and bounded the exchange difference at
$9.16\times10^{-9}$ across 3,184,695 face/time bins.

Job 669 stopped before submitting any fifth-window runs because the
checkpoint check used window four as the successor. Job 703 reproduced
that error with a focused control, passed it with the corrected
window-five request and verified all three loaders against the genuine
checkpoint. It released the three refinements in jobs 704–706 and their
adjacent comparisons in jobs 707 and 708. The coarse run in job 704
reached $5T/128$ and passed independent review of 257 intervals and
3,099 compulsory face samples. Its maximum normalized per-cell gas
error was zero. Job 707 passed the comparison of the 257- and
513-interval refinements. The maximum normalized exchange difference,
including the clock bound, was $2.77\times10^{-9}$ across 1,590,720
face and time bins against the $10^{-4}$ limit. The finest endpoint and
its adjacent comparison are pending.
[Fourth-window comparison, fifth-window preflight and passing lower pair](../../../tests/reference/m2c_oblique_wave/c02-slurm-travelling-fourth-finer-20261206/verification.json).

The two fixed $64^3$ jittered runs resume from accepted steps 589
and 583 in jobs 624 and 626. Each uses its original 256-step segment
limit and a separate continuation check. Job 628 repeats the interrupted
grouped archive review of the same original standing-wave windows.

The six recovered B01 jobs use the same scientific case bytes. Their
standing input plans were rebuilt after removing macOS archive metadata
that had been listed as reader modules. All six staged input checks
passed. Jobs 629 and 630 check the three recovered standing and three
travelling frames, respectively, before releasing the next windows.
The scheduler snapshot records 12 running allocations and six dependent
jobs. The wave and boost gates still require their registered native and
independent review results.
[Restart inputs, checkpoint identities and scheduler receipts](../../../tests/reference/m2c_oblique_wave/c02-slurm-reboot-recovery-20261206/verification.json)

### Constant gauge and harmonic field under rigid boosts

The guide-field contribution to the spatially constant gauge offset
evolves as
$g_{k+1}=g_k+\Delta t_k(u_{\mathrm{ref}}\times B_0)$.
The independent audit takes the header velocity and guide field, then
reproduces each binary64 multiply and add by rounding the exact
rational result. Both Heun samples must contain the same once-advanced
offset. The reader also rechecks the mean field and the timestep
sequence through the complete authenticated trace.

The archived jittered rigid standing wave and its two boosts passed
all 768 stage checks at $8^3$. The maximum difference from the
exact-time constant-gauge expression was $4.87\times10^{-15}$.
The maximum normalized mean drift was $2.32\times10^{-15}$ against
$10^{-9}$. Altering one gauge word or one mean-field word separately
caused the corresponding stage check to fail before the final trace
hash check.
[Three original runs, exact replay and two rejection controls](../../../tests/reference/m2c_oblique_wave/c02-rigid-standing-gauge-audit-20261206/verification.json)

### Sharing geometry across checkpoint reviews

The fourth standing-wave refinements had identical generator and winding
words for all 512 cells at the nine common timestamps sampled. The grouped
reader checks each trace's prescribed motion, then builds a single exact
reference for snapshots with the same original catalog, positions and
periodic winding. Each solution has its own field, gas, oriented-face,
exchange and raw-trace checks.

At common tick 4,096 the cell states differed in both retained solutions.
Both grouped reports matched the separate reports byte for byte. Flipping
a native polygon sign in one solution still failed that solution's
orientation check. Median review time for the two snapshots fell from
10.34 to 5.25 seconds with four workers.
The full replay of the archived 258- and 514-interval standing windows
also completed on Newton. After allocation 599 failed on its node,
job 628 ran the same review inputs on two CPUs. Both per-case
reports, both paired state records and the final comparison matched
their archived identities. The actual elapsed review time was 2 hours
18 minutes.
[Grouped snapshot measurements and travelling gate receipt](../../../tests/reference/m2c_oblique_wave/c02-grouped-checkpoint-review-20261205/verification.json)

### Reusing exact halfspace calculations

The independent Python edge walk calculates each halfspace slack
$h_jd-\boldsymbol n_j\mathbin{\cdot}\boldsymbol u$ once per homogeneous
vertex $(\boldsymbol u,d)$. Each outgoing direction reuses those
integers to select the next exact intersection. The surface certificate
checks each vertex against every halfspace and matches both orientations
of each shared face.

On one Newton core, the matched comparison reduced median time from
66.59 to 63.09 seconds across all 512 cells of the fixed jittered $8^3$
reference. It reduced the median from 31.83 to 30.03 seconds across
264 sampled owners of the original $64^3$ catalog. The exact serialized
cell records matched in both repeats per implementation. Nine geometry
controls passed for each implementation, including a non-simple
vertex, periodic self incidences and an unbounded-cell rejection.
[Timing, exact record hashes and controls](../../../tests/reference/m2c_oblique_wave/c02-exact-reference-edge-reuse-20261206/verification.json)

### Measuring an evolved wave on its final mesh

The full-period comparison reads both endpoint snapshots and every predictor and corrector from the native run. It checks the accepted timesteps, follows each persistent generator through its periodic crossings, and reconstructs the final Voronoi cells from the exported binary64 positions. The original bins still cover the box when the evolved sites leave some bins empty. The farthest corner of each original bin bounds the distance to its assigned evolved site. A common translation keeps this bound tight for rigid motion. The comparison checks cell volumes, centroids, outward polygon vertices and both incidences of each shared face. [Endpoint geometry](jitter_geometry.py) · [Evolution comparison](review_evolution.py)

On the stationary regular catalog, the reader certifies all generator
positions and IDs and constructs the six exact axial faces of each cube.
For lattice displacement $h\boldsymbol m$ and any point in the cube,
the remaining bisectors hold because
$\sum_i |m_i| \leq \sum_i m_i^2$ for integer $m_i$. The same independent
field, volume and oriented-face checks apply. The actual $8^3$ fixed
travelling report matched byte for byte in four paired replays. Median
review time fell from 4.52 to 2.04 seconds. Three additional REANA
controls checked exact face cycles and Fourier enclosures, rejection of
changed sites and the existing rigid endpoint.
[Paired review timings and three exact controls](../../../tests/reference/m2c_oblique_wave/c02-fixed-cartesian-reviewer-20261203/verification.json)

On each reconstructed cell the comparison integrates the oblique Fourier mode and shifts its phase to the recorded physical time. It measures the volume-weighted vector magnetic error relative to the wave amplitude, the centroid vector-potential error, three divergence diagnostics, gas budgets and mean field. For each mesh, motion, wave and timestep cap it fits the magnetic convergence order at 16, 32 and 64 cells per axis and reports its standard error. The registered gates require order at least 1.8 and finest relative error at most 0.02. [C02 specification](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies)

All 11 endpoint-reader controls and six periodic-geometry regression controls passed in separate REANA workflows. Two further workflows replayed published native initial states, one travelling wave on a regular $8^3$ mesh and one standing wave on a jittered $16^3$ mesh. The new reader exactly reproduced the earlier field error, three divergence measurements, gas totals, mean magnetic field and drift, and minimum pressure and density in both cases. These measurements cover the initial time. The full-period convergence gate uses evolved states at $T=1/\sqrt{14}$. [17 control results](../../../tests/reference/m2c_oblique_wave/d3214901fd/endpoint-reader-controls.json) · [Initial-state replays and original measurements](../../../tests/reference/m2c_oblique_wave/d3214901fd/endpoint-reader-initial-replays.json)

For an acquired run, `inputs` contains the original uploaded files and the restored logical catalog files. `outputs` contains the original `inputs.json`, `terminal.json` and `service.json` receipts, the native `result.json` and `stderr.txt`, and `stdout.gz` assembled in original part order. The comparator verifies the uploaded binary and mesh, compressed parts and raw stream before reporting a case. Use four reports from the same solver and timestep-cap family for one ladder.

```sh
PYTHONPATH=scripts python3 -B benchmarks/m2/alfven/review_evolution.py case inputs outputs n16.json --workers 4
PYTHONPATH=scripts python3 -B benchmarks/m2/alfven/review_evolution.py ladder n8.json n16.json n32.json n64.json ladder.json
```

### Joint fluid and mesh boosts

The [B01 specification](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies)
prescribes \(b=(2,-1,.5)\) and \(b=(10,7,-3)\). Start with both regular
\(8^3\) compact waves on the registered fixed and rigid catalogs at cap
\(T/128\). Reuse each catalog unchanged. The command
`m2c-alfven evolve-compact-cell-averages-boost-v1 WAVE CATALOG THREADS CAP_COUNT BOOST`
adds the selected vector to the gas, generator and reference-frame
velocities. Each base and each boost runs through one period in a
separate four-CPU, 16 GiB REANA workflow with a four-hour child limit.
The base and both boosts use the same frozen executable.

At time \(t\) the analytic wave is sampled at \(x-bt\), with
\(p_b=p+Mb\) and \(E_b=E+b\cdot p+M|b|^2/2\). The independent
[pair review](review_boost.py) reconstructs the original meshes and
analytic cell averages, checks both native stage histories, and removes
the boost from the actual lifted position, momentum and energy. It
matches persistent cell IDs at zero and the represented final time.
Relative volume, lifted position and centroid-offset discrepancies must
be at most \(2\times10^{-11}\). The base cell volumes weight component
and vector L1 differences. Use the wave amplitude 0.1 for momentum
density and magnetic field, and their fixed scales \(\sqrt{2E_0}\) and
\(\sqrt{1+0.1^2}\). Normalize mass density by one, pressure by 0.1 and
energy density by the unboosted analytic \(E_0\). Both normalizations must
meet \(10^{-8}\), alongside the existing positivity, GCL, projection,
mean-field and budget checks. The analytic potential uses the base
spatial representative at \(x-bt\); the pair gate measures gas and B.

All twelve regular-mesh runs completed. Eight independent pair reviews
passed, with the largest normalized difference at either endpoint
\(3.43\times10^{-13}\). The qualification covers both registered boosts
of the regular fixed and rigid \(8^3\) compact waves at \(T/128\).
[Native traces, controls and independent pair reviews](../../../tests/reference/m2c_oblique_wave/c02-b01-regular-1ffe723419/verification.json)

The jittered continuation applies the same checks to the original
registered jittered catalogs. Three native and five reader controls
passed, including a selection check that rejects mismatched catalog
bytes. Four compact baselines were released at 8³ and cap $T/128$.
Each baseline's independent review gates its two boosts with the
same compiled executable and catalog.
[Jittered selection and control receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-jitter-3da00d3b1b/verification.json)

The first independently reviewed jittered pair was the fixed standing-wave
baseline and boost $(10,7,-3)$. Its maximum normalized L1 difference
was $3.51\times10^{-13}$ across the registered endpoints. This is one
of the eight required fixed and rigid jittered comparisons.
[First measured jittered pair](../../../tests/reference/m2c_oblique_wave/c02-b01-jitter-first-20261203/verification.json)

The fixed jittered travelling wave with boost $(2,-1,0.5)$ also passed
its independent review. The maximum endpoint normalized L1 difference
was $1.02\times10^{-14}$. Two of the eight fixed and rigid jittered
pairs now have passing reviews.
[Travelling pair and review](../../../tests/reference/m2c_oblique_wave/c02-b01-jitter-travelling-20261203/verification.json)

Both rigid-motion jittered travelling-wave boost pairs passed their
independent comparisons. Their maximum endpoint normalized L1
differences were $8.13\times10^{-15}$ and $2.02\times10^{-13}$ for
the smaller and larger boosts, respectively. This supplies four of
the eight registered jittered comparisons.
[Rigid travelling pairs and reviews](../../../tests/reference/m2c_oblique_wave/c02-b01-jitter-rigid-travelling-20261203/verification.json)

The larger fixed jittered travelling-wave boost $(10,7,-3)$ also
passed. Its maximum normalized L1 difference was
$2.49\times10^{-13}$ across the two endpoints. Five of eight
jittered comparisons have passing independent reviews.
[Larger fixed travelling boost and source receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-jitter-travelling-large-boost-20261203/verification.json)

The smaller fixed jittered standing-wave boost $(2,-1,0.5)$ passed
with maximum normalized L1 difference $1.83\times10^{-14}$. Both
fixed standing comparisons passed. Six of eight jittered
pairs now have passing independent reviews.
[Smaller fixed standing boost and source receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-jitter-standing-small-boost-20261203/verification.json)

The last two jittered pairs used the rigid standing wave. The smaller
and larger boosts passed with maximum normalized endpoint L1 differences
of $1.43\times10^{-14}$ and $2.28\times10^{-13}$. The 16 independently
reviewed fixed and rigid wave pairs now pass on regular and jittered
8³ meshes at $T/128$. Deforming motion and the other B01 cases remain
in the roadmap.
[Rigid standing boosts and complete jittered result inventory](../../../tests/reference/m2c_oblique_wave/c02-b01-jitter-rigid-standing-20261203/verification.json)

### Deforming-wave boost through the first certified window

Use the two previously reviewed $8^3$ regular-shear wave catalogs and
the level-eight certified Heun window with cap $T/128$. For each wave,
run the same metric magnetic reconstruction and executable once in the
original frame and once for each B01 boost. The
`metric-event-boost-checkpoint WAVE CATALOG THREADS CAP_COUNT LEVEL BOOST OUTPUT`
selection adds the boost to the fluid, generator and reference velocities.
Its first-window checkpoint identity binds that boost. Each selection is
a separate four-CPU, 16 GiB REANA workflow with a four-hour child limit.

The independent checkpoint reader reconstructs the wrapped geometry and
the analytic fields in each frame, verifies every mandatory positive face
sample and both physical stage ledgers, and retains the native initial and
final cell rows. Test the actual joint coordinate and conserved-state
transformation at the two shared times, $0$ and $T/128$. Use the same
geometry, $10^{-8}$ normalized L1, $10^{-9}$ mean-field and $10^{-10}$
budget limits as the other B01 cases. Require each trajectory to complete
the window and resolve a face birth. This measures the registered first
topology-changing window. Full-period comparisons and the other B01
fixtures have their own acceptance gates.

All four original boosted executions reached their 512-cell initial
snapshot and stopped before the first physical step with the exact
arithmetic error `dyadic product words`.
[Original native traces and receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-deforming-b87442d608-first-failures/verification.json).

Both original unboosted windows passed independent review. The standing
and travelling runs each completed 256 intervals and all 3,036 compulsory
face samples. The campaign verdict remains open pending a passing boost
comparison. [Complete original campaign evidence](../../../tests/reference/m2c_oblique_wave/c02-b01-deforming-b87442d608/verification.json).

The coefficient-reduction revision removes positive common content from
large exact pseudo-remainders at each elimination. With coefficients
$s_i m_i 2^{e_i}$ and odd $m_i$, the integer content after alignment is
$\gcd(m_i)$ and the common binary scale is $2^{\min_i e_i}$. Both factors
are positive. Dividing by them preserves all signs, zeros and
multiplicities. Each following pseudo-division therefore has the same
remainder sign as before while carrying fewer redundant integer limbs.
The same word limit still applies. Before releasing new boosted
evolutions, run both exact arithmetic controls and reconstruct the clock
with the two actual boosted velocity sets and the original $T/128$ cap.

The rebuilt executable passed the four exact controls. Both boosted
geometry-only replays passed the original word bound. They certified
3,068 and 3,120 face witnesses in 8 and 18 represented clouds. Their
level-eight schedules contain 263 and 265 intervals respectively.
This clock-only verdict releases the rebuilt standing and travelling
windows for their physical boost comparisons. [Exact controls, clock records and receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-primitive-clock-51b3bba74c/verification.json).

The two rebuilt unboosted runs each passed 256 intervals and all 3,036
compulsory face samples. [Rebuilt campaign results](../../../tests/reference/m2c_oblique_wave/c02-b01-deforming-51b3bba74c/verification.json).

All four rebuilt boosted runs constructed the complete geometry clock.
They stopped before the first physical step with
`non-simple moving periodic vertex`. Six short diagnostics reproduced
the error at the first scheduled tick, 4096, and at ticks 4095 and 4097,
for both boosts. At tick 4096, initialization passed on the boosted
coordinates when polygon differentiation used the original shear speeds.
It failed on the unboosted coordinates when differentiation used the
rounded sums of shear and boost. The boost can change the relative
velocity words before the exact tangent test. [Four original rejections
and twelve independent diagnostics](../../../tests/reference/m2c_oblique_wave/c02-b01-first-node-51b3bba74c/verification.json).

The separately named `geometry-split-boost` diagnostic retains the
deformation velocity $\boldsymbol w_i$ and uniform translation
$\boldsymbol b$ separately. It rounds the exact lifted position
$\boldsymbol r_i(0)+t(\boldsymbol w_i+\boldsymbol b)$ once before exact
periodic recentering. The shape derivative uses
$\boldsymbol w_j-\boldsymbol w_i$. Translation then adds
$\boldsymbol b\cdot\boldsymbol n_f$ to face normal speed and
$\boldsymbol b$ to each face and cell centroid velocity. The area
vector, covariance and volume derivatives retain their deformation
values. The rate digest binds the deformation and translation.

The diagnostic takes `WAVE CATALOG THREADS ELAPSED_BITS BOOST` and
exports the actual rounded owner cloud, oriented face rates and
shared-face magnetic curl and geometry derivative. Validate the
rounding and the two boost cases at the original first-node time.

All three split-translation controls passed on REANA. Both 512-cell
diagnostics passed the independent position and winding check at the
original first-node time. They exported 3,107 and 3,115 oriented faces,
with maximum cell volume-rate residual $9.40\times10^{-17}$ and maximum
volume-weighted mean curl derivative $1.10\times10^{-19}$. Both measured
unit total volume. [Two geometry diagnostics and three native controls](../../../tests/reference/m2c_oblique_wave/c02-b01-split-geometry-d699d0c3b3/verification.json)

The `geometry-split-boost-clock WAVE CATALOG THREADS CAP_COUNT BOOST`
diagnostic certifies the relative affine path using the deformation
velocities. Each candidate knot checks both oriented face incidences
on the represented translated cloud. The geometry plan identifies its
translation. A coupled candidate requires the same split path through
positive weighted Heun stages, a matching checkpoint and a fresh B01
comparison against the same physical gates.

Both split clocks reproduced the original 3,036 continuous face witnesses
and root brackets. Each clock certified 256, 512 and 1,024 intervals
with zero fluid steps. The first translated-seam control reached its
fixture image limit. The same geometry code passed after the fixture
used the registered image budget.

The candidate command
`metric-event-split-boost-step WAVE CATALOG THREADS CAP_COUNT LEVEL BOOST`
uses the split path in the first coupled Heun interval. Boost zero
selects the same representation with zero common translation. Each
predictor and corrector builds the physical face velocity from the
separate translation and the deformation rates. The auxiliary
origin and conservative gas evolve in the represented world chart.
Both Riemann stages retain the oriented exchange ledger.

`metric-event-split-boost-checkpoint` adds an output checkpoint to the
same arguments and runs the full selected window.
`metric-event-split-boost-resume` takes the same arguments followed by
the preceding finest checkpoint and output path. Its binary envelope
binds the split translation, and each owner record retains its
deformation velocity. Review the first accepted step, its exact
checkpoint reconstruction and the matched translated clocks before
releasing full pressure, conservation and B01 comparisons.

For the first full window, the checkpoint reader verifies the split
translation, executable hash, wave metadata and stored deformation
velocities. Each saved cloud is reconstructed from the initial positions
and the exact sum of the translation and deformation speeds at the
represented step time. The same geometry, positivity, conservation and
mean-field limits apply to all three frames. The independent boost
comparison uses the two reviewed endpoints through $T/128$.

All six split first steps passed individual geometry, positivity and
conservation reviews. The four frame comparisons passed at the initial
state. At the end of the first Heun step, the worst geometry difference
was $6.67\times10^{-16}$ and the measured mean-field differences were
zero. The maximum state differences ranged from $1.11\times10^{-7}$ to
$2.94\times10^{-7}$, above the $10^{-8}$ limit in every pair. The first
full-window workflows remain held. The full-window reader passed all
four independently executed controls. [Measured steps, boost verdicts
and reader receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-split-first-step-0019ab3b06/verification.json).

Four ledger assemblies from the original traces reproduced the final
frame-dependent gas update to $4.69\times10^{-14}$ per unit cell volume.
The weighted corrector face-rate differences accounted for normalized
momentum L1 differences of $1.11\times10^{-7}$ to $2.94\times10^{-7}$.
The predictor and geometric-conservation contributions stayed below
$2.26\times10^{-15}$. Each pair had 54 or 70 unmatched corrector faces.
Their maximum area was $1.76\times10^{-23}$ and their direct momentum
contribution stayed below $1.25\times10^{-26}$. These measurements
localize the discrepancy to the fluxes on faces shared by both frames.
[Gas flux decomposition and read-only workflow receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-split-flux-9ebf2979ac/verification.json).

`metric-event-split-resolved-face-step` tests whether roundoff-area
faces alter gas reconstruction on their resolved neighbours. The
limiter and pressure stencil use faces with
$A_f>64\epsilon\min(V_i,V_j)^{2/3}$, where $\epsilon$ is binary64
machine epsilon. The other faces use first-order owner-cell gas traces.
Their oriented flux, geometry and magnetic reconstruction still enter
the physical step. Run all six matched first steps and both boosts for
each wave through the same independent review and state limits. A
passing first-step result would release a separate full-window test.

The first build passed formatting and failed strict Clippy because the
restart test module needed the face-reconstruction enum import. The
test import was corrected for a fresh build. [Original build and passing
Python reader receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-resolved-face-build-334949d749/verification.json).

The second build reached the example and exposed an omitted dispatch
arm for the induction-rate label. The resolved-face profile now has
its own diagnostic label. [Second build receipt](../../../tests/reference/m2c_oblique_wave/c02-b01-resolved-face-build-8896d45ef3/verification.json).

The corrected resolved-face build passed all four targeted controls.
All six first steps on the $8^3$ regular deforming mesh passed independent
geometry, positivity and conservation review. All four joint boost
comparisons met the original $10^{-8}$ state limit. At the first accepted
endpoint the largest normalized state difference was
$1.480\times10^{-13}$, the largest geometry difference was
$6.662\times10^{-16}$ and the measured mean-field differences were zero.
[Native results, reader and boost receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-resolved-face-first-step-ed018898f3/verification.json).

The full-window command is `metric-event-split-resolved-face-checkpoint
WAVE CATALOG THREADS CAP LEVEL BOOST OUTPUT`. The registered comparison
starts fresh at level 8 with both wave types and three frames per wave.
The independent reader binds the resolved-face checkpoint's distinct
format word and case digest, and rejects mixed-profile boost pairs.
Full-window numerical acceptance requires all 256 intervals, the
3,036 compulsory face samples and the existing endpoint limits.

The coupled build passed the three exact controls, including first-step
restart and the original Cartesian root. The independent physical reader
passed its import and rejects a trajectory that loses the deformation
velocity in the rounded boost. The first-step and full-window wave
comparisons retain separate physical gates. [Split clocks, restart and
reader receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-split-clock-and-restart-0019ab3b06/verification.json).

#### Continuing the resolved-face comparison

The four independent first-window boost comparisons passed at $8^3$,
with a largest normalized L1 difference of $2.72\times10^{-9}$.
[Registered first-window evidence](../../../tests/reference/m2c_oblique_wave/c02-b01-resolved-face-window-newton-39e1acbc1e/verification.json)

Use the same executable and catalog for every window of each frame.
The resume command takes the reviewed checkpoint from the preceding
level-eight window.

```sh
m2c-alfven metric-event-split-resolved-face-resume \
  travelling catalog.txt 4 128 8 2 parent.bin checkpoint.bin
```

The capture and independent review bind the parent digest, source, wave,
mesh, cap and boost. The reviewer checks that the resumed physical
snapshot matches the previous endpoint exactly. The pair comparison
checks the actual start and end times in both frames and removes the
common boost at those absolute times. The first window retains the
registered 3,036 compulsory face samples and face-birth check. Later
windows verify every witness in their own certified event plan, including
windows with no face birth.

The Newton restart control used a 27-cell deforming product with cap
$T/4096$. Both the base frame and $(10,7,-3)$ completed two consecutive
256-step windows with byte-identical physical handoffs. The second
endpoint's largest normalized L1 difference was $6.55\times10^{-13}$.
The native path rejected a different boost, cap, refinement level or
executable. The updated reader reproduced all four archived first-window
comparisons byte for byte.

The checkpoint pins the executable. The registered continuation under the
new build starts with a fresh first window for each frame. Full-period
B01 acceptance requires the corresponding independently reviewed window
and pair chains.
[Native restarts, capture controls and replay evidence](../../../tests/reference/m2c_oblique_wave/c02-b01-resolved-face-resume-d3a7559/verification.json)

To reduce the full period, prepare a JSON manifest with schema
`m2c-b01-resolved-face-period-input-v1` and a `waves` object containing
`standing` and `travelling`. Each wave contains its windows in order.
Every window lists the three independently reviewed JSON reports in boost
order 0, 1 and 2. Each report entry gives its `path`, byte count
(`bytes`) and `sha256`. Paths can be relative to the manifest.

```sh
PYTHONPATH=scripts python3 -B benchmarks/m2/alfven/review_b01_period.py manifest.json period-review.json
```

The reducer checks each reviewed parent checkpoint, parent report and
resumed physical snapshot before comparing each pair in the common
frame. It requires one source, executable and catalog across the matrix.
Both chains must start at zero and reach the exact represented period
for a passing verdict. An incomplete chain writes a partial report
and exits with status 1.

The Newton regression reproduced the four comparisons from the six
archived first windows at $T/128$. It kept the period verdict incomplete.
The controls also exercised exact terminal coverage, missing windows,
duplicate workflows and altered parent lineage. A passing period
report covers the registered regular deforming wave matrix. The
remaining B01 cases have separate gates.
[Chain controls and original first-window prefix](../../../tests/reference/m2c_oblique_wave/c02-b01-resolved-face-period-reducer-2d73a6d/verification.json)

The same comparison accepts native Slurm identities in the form
`slurm/<job-id>`. Each window must have a distinct allocation identity
throughout the matrix. The Newton controls passed all 16 tests and
reproduced the four archived REANA comparisons.
[B01 Slurm identity and historical replay controls](../../../tests/reference/m2c_oblique_wave/c02-b01-slurm-workflow-identities-20261205/verification.json)

The Newton driver verifies the frozen executable and catalogue, captures
the complete native trajectory and replays the geometry, gas, and
magnetic checks from the published reader. It accepts a sealed checkpoint
and its reviewed parent for continuation. Jobs 527–532 start the six
registered first windows on the restart-capable build, with four CPUs
and 16 GiB per allocation.
[First-window inputs, job receipts and launcher pins](../../../tests/reference/m2c_oblique_wave/c02-b01-slurm-first-windows-20261205/verification.json)

Jobs 543 and 544 each wait for the three independently reviewed frames
of one wave. The continuation controller checks their published
receipts and applies the registered boost limits. A passing window
releases the three next runs from their own sealed checkpoints.
The preflight rejected all six first-window outputs while their
independent reviews were still open.
[Controller source, checked inputs and scheduler dependencies](../../../tests/reference/m2c_oblique_wave/c02-b01-slurm-second-window-20261205/verification.json).

All six first-window reviews passed 256 intervals and 3,036
compulsory face samples per run. Replaying both frame comparisons
for each wave reproduced the original controller results. Through
`T/128`, the largest normalized state difference was
$2.714\times10^{-9}$ against the $10^{-8}$ limit, and the reported
scaled mean-field differences were zero. The controllers released
second-window jobs 550–555 from the six verified checkpoints.
[First-window results and second-window submissions](../../../tests/reference/m2c_oblique_wave/c02-b01-slurm-window1-results-20261205/verification.json)


Slurm controllers 559 and 560 wait on the three second-window cases
for each wave. Each controller checks the sealed reviews and both
boost comparisons before it releases the third window. For that window
only the two independent Fourier review modules change. The preparer
matched six staged checkpoint, case and executable inputs and
rejected a changed original review module.

Both travelling-wave boost comparisons passed the second window
through `T/64`. The largest normalized state difference was
$1.014\times10^{-9}$ against the $10^{-8}$ limit. The second-window
comparison replay reproduced every stored result. Slurm jobs 600–602
bind the three reviewed checkpoints to their own third-window runs,
with controller 603 waiting for those results.
[Second-window comparisons and third-window submissions](../../../tests/reference/m2c_oblique_wave/c02-b01-travelling-second-window-pairs-20261205/verification.json)

A replay of the first accepted interval from the strongest travelling
boost in job 532 produced byte-identical results with both readers.
The replay covered 1,024 cell bounds, the face inventories and one
physical ledger. It took 25.81 seconds with the original reader and
17.16 seconds with the updated reader on the same two cores. This
timing covers one interval. Full-period B01 validation remains open.
[Reader replay, preflights and third-window dependencies](../../../tests/reference/m2c_oblique_wave/c02-b01-slurm-third-window-20261205/verification.json)

Handoffs 565 and 566 wait for the corresponding third-window
controllers. Each reads the three actual third-window allocations
from their sealed submissions. It then queues the fourth-window
controller behind those frames. The fourth-window controller applies
the same two boost limits before releasing any evolution. It uses
the exact vertex products from the independently replayed C02
reader. The handoff preflight checked all six original second-window
allocations and exercised the exact reader substitution.
[Frame checks, reader identities and Slurm handoffs](../../../tests/reference/m2c_oblique_wave/c02-b01-slurm-fourth-window-handoff-20261205/verification.json)

The second standing window's baseline and moderate-boost runs, 550 and
551, each passed independent review over 258 intervals. Their paired
magnetic L1 difference reached $2.1223\times10^{-8}$ relative to the
wave amplitude at $T/64$, exceeding the registered $10^{-8}$ limit.
The paired geometry passed and the scaled mean-field difference was
zero. This is a failed B01 boost comparison.

The rounded restart positions had a relative spread of $2^{-53}$
after subtracting the common translation. The two event plans
contained 3,099 and 3,110 compulsory face samples and first differed
in their accepted tick partitions at interval 130. The magnetic
difference already exceeded the limit at a matched time before that
partition differed. These records bound the onset of the error and
leave the cause of the earlier magnetic growth open.
[Exact failed comparison, clock and state observations](../../../tests/reference/m2c_oblique_wave/c02-b01-standing-window2-moderate-boost-failure-20261205/verification.json)

The original larger boost `(10, 7, -3)` completed independent review
over 261 intervals. Its matching-time magnetic L1 difference reached
$2.18592\times10^{-8}$ against the same $10^{-8}$ limit. The geometry
difference was $2.00\times10^{-15}$ and the measured scaled mean-field
difference was zero. Controller 559 recorded both failed second-window
boost comparisons and ended before releasing the third window.
[Both original second-window boost comparisons](../../../tests/reference/m2c_oblique_wave/c02-b01-original-standing-second-window-pairs-20261205/verification.json)

A read-only replay of both complete native traces located the first
standing-wave boost failure at interval 119, tick 487424. The magnetic
difference there was $1.00154\times10^{-8}$ of the wave amplitude.
Over the matched intervals through that time, independently summing
the signed, GCL-corrected corrector exchanges gave a cumulative
finite-volume target difference of $7.33903\times10^{-11}$. The
corresponding realized field change differed by $1.01168\times10^{-8}$.
The frame difference in the realized change minus the target change was
$1.01484\times10^{-8}$. These norms use the same baseline volumes
and sum the signed vector contributions before evaluating their magnitude.
The spatially centered potential difference grew from
$1.032\times10^{-7}$ to $3.824\times10^{-7}$ of the wave potential
scale. The archived screen solves at interval 119 all took 25 iterations
with relative residuals below $4.27\times10^{-12}$.
[Exact trace identities, measured rates and replay](../../../tests/reference/m2c_oblique_wave/c02-b01-standing-window2-induction-diagnostic-20261205/induction-diagnostic.json)

A fresh stage evaluation reconstructed each saved cell volume and
magnetic field bit for bit at both ends of the window. Selecting the
upwind potential donor by the actual directional fit weight produced
the same frame difference, to the displayed precision, as selecting
it by the centroid contraction. The L1 differences of the realized
rates were $1.537\times10^{-5}$ at the start and
$1.676\times10^{-5}$ at the end, in wave amplitudes per code time.
The physical face flux and cleaning rows within each stage were
identical across the two donor selections. The shared incidences had
no geometric donor sign changes between frames at either saved time.
[Complete rate and donor observations](../../../tests/reference/m2c_oblique_wave/c02-b01-standing-window2-induction-diagnostic-20261205/donor-probe-diagnostic.json)

A second frozen-stage comparison applies the existing resolved-face
criterion to the potential limiter as well as the gas limiter. Every
oriented face still contributes to the transport fit and the flux.
The largest face area found in just one frame was
$1.181\times10^{-20}$. With the same cells and physical fluxes, the
realized rate difference dropped to $3.580\times10^{-8}$ at the
start and $2.775\times10^{-7}$ at the end, reductions of 429 and 60.
Both frozen stages reproduced the original volumes and fields exactly,
and their face exchange and cleaning rows matched between the two
limiter selections. The evolving B01 comparison remains open.
[Potential limiter measurements and source identities](../../../tests/reference/m2c_oblique_wave/c02-b01-standing-window2-induction-diagnostic-20261205/verification.json)

The opt-in `metric-event-split-resolved-limiters-step` selects this
potential limiter for the first physical Heun interval. Its gate uses
the original 512-generator standing wave, cap `T/128`, level 8 and
translations zero, `(2,-1,.5)` and `(10,7,-3)`. The independent
review checks the original clock and face exchanges, positive density
and pressure, the conserved budgets and the original frame and
mean-field limits. The checkpoint round-trip control uses a distinct
format word for this policy. The second-window failure remains part of
the original profile's record.

On Newton, formatting, strict Clippy and the release build passed.
All three split-metric restart controls passed. The login-node native
attempt reached its 100-second limit before the first physical step.
Slurm allocations 570–572 run the three original standing-wave frames.
Allocation 573 compares the independent reports after all three
allocations succeed.
[Build, failed attempt and Slurm release receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-resolved-limiters-first-step-20261205/verification.json)

The corresponding `metric-event-split-resolved-limiters-checkpoint`
and `metric-event-split-resolved-limiters-resume` commands write and
read level-eight windows. Their metadata binds the limiter profile,
wave, catalog, cap and frame to the checkpoint. The two-window
standing comparison uses the same three frames and the original
thresholds from the failed run. It starts fresh and releases the
second window only after all three independently reviewed endpoints
and both boost comparisons pass through `T/128`. The next gate
repeats those checks through `T/64`.

The Newton restart control used 27 generators and 256 intervals in
each of two windows. The second window reproduced all saved cell and
polygon rows at the handoff. The executable refused both a different
limiter profile and a different boost. All 12 reader controls passed.
Slurm controller 578 waits for first-step comparison 573. It verifies
both comparisons before releasing the three first windows and records
the second-window results after their independent reviews.
[Restart controls, staged inputs and scheduler binding](../../../tests/reference/m2c_oblique_wave/c02-b01-resolved-limiters-two-windows-20261205/verification.json)

Allocation 573 passed both first-step frame comparisons with maximum
normalized $L_1$ differences of $4.35\times10^{-15}$ and
$7.62\times10^{-14}$. Both normalized mean differences were zero.
Controller 578 stopped before releasing a window because the saved
JSON boost was a list and the replay returned a tuple. The corrected
controller compares both complete reports in their JSON representation.
It reproduced the original values and passed verification on all three
unchanged window inputs. Slurm accepted recovery controller 604 using
the archived successful comparison after the original allocation aged
out of the job table. Controller 604 completed and released jobs
605–607 from the verified inputs. Controller 608 depends on all three
first-window reviews.
[First-window launch receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-resolved-limiters-first-step-result-20261205/first-window-dispatch.json) · [Original comparison, failed launch and guarded recovery](../../../tests/reference/m2c_oblique_wave/c02-b01-resolved-limiters-first-step-result-20261205/verification.json)

A new B01 controller can request eight independent review workers with
`--review-workers 8`. Its source manifest includes the worker pool, checkpoint
reader, Slurm wrapper and batch launcher. The native run uses four
threads. The archived strongest-boost replay took 8.09 seconds with the
original four-worker dispatch and 4.19 seconds with eight workers and one
ordered block. Both worker counts reproduced the original state and
conservation records, and historical preflights checked all six frame
launches at both worker counts.
[Worker study and exact source receipts](https://github.com/arm2arm/openmhd-rs-/blob/47531444df56dd6782dcbcd56ea1cd78c19d7762/tests/reference/m2c_oblique_wave/c02-checkpoint-review-worker-allocations-20261205/verification.json)

In the strict-residual campaign, independent review took a median 75%
of the measured native-plus-review time in the 12 completed frame
windows. On Newton's second node, job 913 replayed the same six
accepted intervals of the strongest travelling boost at four and
eight workers. Median review time fell from 103.76 to 53.88 seconds
(48.1%). All four replays matched the archived flux ledgers and
produced identical geometry and harmonic records. Use the existing
eight-worker allocation for new B01 reviews when CPU capacity allows.
[Matched review measurements and resource receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-strict-review-scaling-20261206/verification.json)

Job 955 replayed the same six intervals with four physical cores.
Two trials used exact edge enumeration and two used SciPy 1.13.1
intersection proposals followed by exact certification. The certified
path accepted 2,035 of 3,584 cell proposals in each repeat and used
exact edge enumeration for the other 1,549 cells. Six geometry controls
passed, including a forced fallback, and all four trials reproduced
the archived geometry, harmonic and flux results. Median review time
fell from 103.86 to 91.13 seconds (12.25%). The frozen NumPy 1.23.5
manifest uses paths relative to its site directory. The first preparation
stopped at that path check before submission. Job 955 used the preserved
manifest from its original directory.
[Exact replay measurements, package pins and geometry controls](../../../tests/reference/m2c_oblique_wave/c02-b01-certified-dual-replay-20261206/verification.json)

Job 958 reused the previous snapshot's supporting plane identities as
vertex proposals in the same four-core replay. It recomputed every
proposed intersection from the current integer halfspaces and certified
the complete oriented surface. Cells with missing supports or incomplete
surfaces used the exact edge walk. The method certified 2,792 of the 3,072
proposed cells in each repeat and used the edge walk for the other 280.
All four trials matched the archived geometry, harmonics and fluxes.
Median review time fell from 103.30 to 79.09 seconds (23.43%). The first
allocation stopped when the reused sub-ulp control imported SciPy. Its
corrected control calls the exact edge routine, and all seven controls
passed.
[Matched timings, exact controls and prototype source](../../../tests/reference/m2c_oblique_wave/c02-b01-exact-support-continuity-replay-20261206/verification.json)

Job 964 replayed the strongest travelling boost's complete 257-interval
window in 26.15 minutes with eight physical cores. Its full scientific
report matched the original, including every flux ledger, both boost
endpoints and the complete accepted clock. After the first snapshot,
118,477 cells passed with the previous supports and 13,107 used the
exact edge walk. [Full-window provenance and geometry counts](../../../tests/reference/m2c_oblique_wave/c02-b01-exact-support-continuity-replay-20261206/full-window-verification.json)


The resolved-limiters standing wave passed both third-window boost
comparisons through $3T/128$. The largest normalized $L_1$ difference
was $1.15\times10^{-12}$ against $10^{-8}$. Jobs 692–694 continue
the standing wave through window four. Jobs 696–698 start the
travelling wave from the same binary and original catalogue. Each
queued review checks all three original frame jobs and both boost
comparisons before it can release the next window. The common
full-period reducer requires both chains to reach the original end
time under this shared source and executable.
Standing review 695 passed both fourth-window comparisons through
$T/32$. The largest normalized $L_1$ difference was $1.28\times10^{-12}$,
and jobs 720–722 continued the three frames into window five. Review
723 passed both fifth-window comparisons through $5T/128$. The largest
normalized $L_1$ difference was $1.41\times10^{-12}$. Jobs 752–754
advanced the same three frames through window six.
[Fifth-window comparisons and sixth-window release](../../../tests/reference/m2c_oblique_wave/c02-b01-common-standing-window5-20261206/verification.json)

Review 755 passed both sixth-window comparisons through $6T/128$.
The largest normalized $L_1$ difference was $1.44\times10^{-12}$
against $10^{-8}$. Jobs 776–778 extend the same three frame
trajectories into window seven before review 779.
[Sixth-window comparisons and seventh-window release](../../../tests/reference/m2c_oblique_wave/c02-b01-common-standing-window6-20261206/verification.json)

On the original standing executable, review 779 passed through
$7T/128$. Both boost comparisons covered 257 intervals in each
frame, with a maximum normalized $L_1$ difference of
$1.54\times10^{-12}$. Jobs 810–812 continue those three trajectories
through window eight before review 813.

The full-period reducer requires both waves on a common binary.
The three standing runs 815–817 started the original input selections
from time zero on the strict-residual travelling executable.
Review 818 passed through $T/128$ with both boost pairs below
$6.86\times10^{-13}$ in normalized $L_1$ against $10^{-8}$.
The largest true residual across 1,536 Heun stages was
$9.92\times10^{-12}$ against $10^{-11}$. Jobs 838–840 continue
the three frames through the second window.
[Seventh-window results and common-build standing release](../../../tests/reference/m2c_oblique_wave/c02-b01-standing-window7-and-strict-release-20261206/verification.json)
[Common-build standing comparison and second-window release](../../../tests/reference/m2c_oblique_wave/c02-b01-strict-standing-first-window-20261206/verification.json)

The common-build standing jobs 838–840 completed through $T/64$.
Review 841 passed both boost comparisons with a maximum normalized
$L_1$ difference of $9.25\times10^{-13}$. The largest true residual
across the 1,554 Heun stages was $5.38\times10^{-12}$. Jobs 864–866
started the third window from those checkpoints.
[Second common-build standing window](../../../tests/reference/m2c_oblique_wave/c02-b01-strict-standing-second-window-20261206/verification.json)

Three independent gauge audits replayed the accepted timesteps in all
four standing windows. Each of the 12 packed checkpoint offsets matched
its sequential binary64 reconstruction. Across 6,190 stages the largest
normalized magnetic-mean drift was $5.62\times10^{-15}$. The maximum
checkpoint offset difference from the exact integration of the same
time increments was $1.30\times10^{-15}$. The audits used the original
deforming traces, which include face births. The separate S9 campaign
qualifies the nonconstant gauge and auxiliary origin on periodic product
grids. [S9 gauge and origin measurements](../../../docs/galaxy/M2C_NONCONSTANT_GAUGE.md#measured-s9-outcome)

The separate resolved-face travelling comparison passed through
$5T/128$ in job 719. Its largest normalized $L_1$ difference was
$4.24\times10^{-9}$. This result belongs to the original resolved-face
executable.

On the first travelling window, the strongest boost in job 698 reached
the endpoint and sealed its checkpoint. The independent stage review
found one of 512 stages above the required $10^{-11}$ true residual.
The corrector of step 198 reported $1.000001055038233\times10^{-11}$.
The full trace passed the stage geometry, positivity and magnetic mean
checks. Slurm cancelled its dependent comparison 699. For the
resolved-limiters profile the repair restarts conjugate gradients from
the recomputed residual when the recursive stopping check fires above
the required true-residual tolerance. The original failed review remains
in the record. The corrected build passed strict Clippy and all 17
selected Rust tests. Job 736 repeats the original strongest-boost
selection on the repaired executable with the same independent review.
Jobs 737 and 738 run the original zero and moderate boosts with that
executable. Gate 739 binds their independent reviews to job 736 and
requires both boost comparisons to pass before releasing the next
window. Review 739 passed both comparisons through $T/128$. The largest
normalized $L_1$ difference was $6.34\times10^{-13}$ against $10^{-8}$.
Jobs 765–767 continued all three frames through $T/64$. Review 768
passed both second-window comparisons with a maximum normalized $L_1$
difference of $9.43\times10^{-13}$. Jobs 797–799 advanced the same frames
through $3T/128$. On all 1,550 Heun stages the recomputed residual
stayed below $7.39\times10^{-12}$, against the $10^{-11}$ bound.
Review 800 passed both boost comparisons with a maximum normalized
$L_1$ difference of $1.13\times10^{-12}$ against $10^{-8}$.
Jobs 827–829 advanced all three frames through $T/32$. Review 830
passed both boost comparisons with a maximum normalized $L_1$
difference of $1.26\times10^{-12}$. All 1,550 Heun stages met the
$10^{-11}$ true residual bound, with a maximum of
$9.986\times10^{-12}$. Jobs 855–857 started the fifth window from
the verified fourth-window checkpoints.
[Passing strict-residual comparison and second-window release](../../../tests/reference/m2c_oblique_wave/c02-b01-strict-travelling-first-window-20261206/verification.json) ·
[Second-window comparison and third-window release](../../../tests/reference/m2c_oblique_wave/c02-b01-strict-travelling-second-window-20261206/verification.json) ·
[Third-window comparison and fourth-window release](../../../tests/reference/m2c_oblique_wave/c02-b01-strict-travelling-third-window-20261206/verification.json) ·
[Fourth-window comparison and fifth-window release](../../../tests/reference/m2c_oblique_wave/c02-b01-strict-travelling-fourth-window-20261206/verification.json) ·

The same strict build passed standing windows three and four and
travelling windows five and six. Independent jobs 867, 884, 858 and 880
verified both required boosts at each window. Across 6,186 Heun
stages and eight boost comparisons, the largest normalized state
difference was $1.49\times10^{-12}$ against $10^{-8}$.
The next standing and travelling windows start from the three
independently reviewed checkpoints for each wave.
[Four verified windows and next releases](../../../tests/reference/m2c_oblique_wave/c02-b01-strict-continued-windows-20261206/verification.json)

Both boosts also passed on the fifth and sixth strict standing windows.
Jobs 907–909 closed the sixth window at $6T/128$ after 257 accepted
intervals in each frame. Review 910 measured a maximum normalized
$L_1$ difference of $1.44\times10^{-12}$ against $10^{-8}$ and zero
recorded mean-field difference in both comparisons. Jobs 949–951
continue from those three verified checkpoints.
[Standing-window comparisons and seventh-window release](../../../tests/reference/m2c_oblique_wave/c02-b01-strict-standing-windows5-6-20261206/verification.json)

Slurm controller 956 used the three original seventh-window jobs
949–951. The previous controller 952 is held. A rehearsal from the
sixth window reproduced both accepted boost comparisons and verified the
original executable, catalog, checkpoints and reader bytes for every
frame.
[Successful rehearsal, controller source and Slurm receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-standing-review8-handoff-20261206/verification.json)

Both seventh-window standing boost comparisons passed through $7T/128$.
Every frame accepted 257 intervals. Across 1,542 predictor and
corrector stages, the highest true projection residual was
$5.35\times10^{-12}$ against $10^{-11}$. The largest normalized $L_1$
difference was $1.55\times10^{-12}$ against $10^{-8}$. Controller 956
released jobs 992–994 for window eight with four Rust solver threads and
eight independent review workers per frame.
[Standing-window comparison and eighth-window release](../../../tests/reference/m2c_oblique_wave/c02-b01-strict-standing-window7-20261206/verification.json)

The seventh and eighth strict travelling windows passed both boost
comparisons through $8T/128$. Each of the six frame runs accepted
257 intervals. Across 3,084 predictor and corrector stages, the highest
true projection residual was $7.54\times10^{-12}$ against $10^{-11}$.
The largest normalized $L_1$ difference across all four boost
comparisons was $1.65\times10^{-12}$ against $10^{-8}$.
Jobs 959–961 started window nine from the three verified checkpoints.
[Both window comparisons and ninth-window release](../../../tests/reference/m2c_oblique_wave/c02-b01-strict-travelling-windows7-8-20261206/verification.json)

[Earlier third-window outcomes and common-profile launches](../../../tests/reference/m2c_oblique_wave/c02-b01-common-resolved-limiters-20261206/verification.json)

### Certified support reuse in the B01 reviewer

The independent checker proposes current vertices using the previous
snapshot's oriented plane identities. It recomputes every intersection
on the current planes and certifies the resulting closed surface
against all current halfspaces. A failed proposal triggers complete
exact edge enumeration.

On the archived strongest travel boost from window six, eight
physical cores and certified support reuse reproduced the full
scientific report byte for byte. The replay checked all 257 intervals,
258 snapshots and their independent flux ledgers. The integrated
review took 24.37 minutes, compared with 65.45 minutes for the
original retained review.

Eight-snapshot blocks in a separate eight-worker replay (1012) produced
the same scientific bytes on all 257 intervals. Wall time fell from
24.37 to 23.08 minutes, a further 5.3% on this input. The live review
keeps the qualified support-reuse implementation.
[Matched timings and scientific output identity](../../../tests/reference/m2c_oblique_wave/c02-b01-exact-support-continuity-replay-20261206/snapshot-block-timing.json)

Slurm gates 1010 and 1011 admit the next standing and travelling
windows after their original prerequisites pass. The rehearsals
verified the original solver inputs and the exact qualified reader
sources. The next windows use four Rust threads and eight reviewer
workers per frame.
[Full replay, rehearsal and live gate receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-exact-support-continuity-replay-20261206/integrated-window-and-handoffs.json)

### Exact integer accumulation of cell moments

The candidate places each cell's rational vertices on their common
integer grid. With grid denominator $s$, each oriented tetrahedron's
integer determinant has the common volume factor $1/(6s^3)$.
The determinant-weighted vertex sums give the centroid after one final
division. The Fourier enclosure endpoints already share the
$2^{128}$ denominator, so their volume-weighted sums also use integers.

Job 1102 compared both implementations twice in reverse order on the
same four physical cores. The replays covered six intervals, seven
snapshots and 3,584 cell averages from the strongest travelling boost
in window six. The geometry, Fourier enclosures and physical exchange
diagnostics matched exactly. The median review time fell from 79.48 to
55.97 seconds, a 29.6% reduction. Job 1103 reproduced the archived
scientific report byte for byte across all 257 intervals, 258 snapshots
and 132,096 cell averages in 18.07 minutes. All 21 reader controls passed
in job 1119 after restoring the archived geometry fixture module to the
test bundle. The candidate is eligible for a separately pinned reader
handoff.
[Matched timings, exact controls and candidate patch](../../../tests/reference/m2c_oblique_wave/c02-b01-integer-moments-prefix-20261206/verification.json)
[Complete replay and reader controls](../../../tests/reference/m2c_oblique_wave/c02-b01-integer-moments-prefix-20261206/full-qualification.json)

Job 1120 rehearsed the reader change on all six rounded-chart frames
from window ten. The native executable, checkpoints, review parents and
other reader modules matched the released inputs. A modified reader was
rejected before preparation. Job 1121 then rebuilt the complete ten-window
prefix from the original reports and reproduced all 40 passing frame
comparisons.

The first follow-on Slurm controllers, 1122 and 1123, attached the
integer-moment handoff to the current pilot comparisons. The combined
capture and worker handoff below uses that same continuation point.
[Rehearsal, continuation sources and exact scheduler dependencies](../../../tests/reference/m2c_oblique_wave/c02-b01-integer-moment-handoff-20261206/handoff.json)

### Lossless trace packaging

Job 1127 measured packaging of the original 1.44 GB strongest travelling
window-ten trace on one physical core. Each of the six trials reproduced
every raw scientific byte and verified the complete transport-part order.
The original gzip level 9 reproduced the archived compressed bytes.
Median packaging took 184.31 seconds at level 9, 49.36 seconds at level 3
and 38.24 seconds at level 1. Level 1 increased the compressed size from
503.75 MB to 572.22 MB. These timings cover packaging the same completed
native trace.
[Exact trace identity, part verification and timing samples](../../../tests/reference/m2c_oblique_wave/c02-b01-trace-compression-20261206/verification.json)

Job 1145 rehearsed the level-1 writer and the qualified integer-moment
reader together for all six frames. The rehearsal preserved the native
inputs and rejected altered source or proof. The actual capture function
replayed the archived trace and reproduced the level-1 compressed digest
and all 818 parts. The rehearsal ran no new physical evolution.
[Capture rehearsal and source archive](../../../tests/reference/m2c_oblique_wave/c02-b01-trace-compression-20261206/handoff/)

### Review worker count

On the archived strongest travelling boost, job 1138 reproduced all
six intervals and seven snapshots with 8, 12 and 16 review workers.
Median times were 29.51, 24.02 and 22.99 seconds, respectively. Job 1146
replayed the full 257 intervals on 12 physical cores, reproducing the
entire independent report, including 132,096 cell averages, byte for
byte. The full review took 15.34 minutes, compared with 18.07 minutes
in the eight-worker replay.

Job 1147 rehearsed all six frames with the qualified integer-moment
reader and level-1 trace capture. It rejected oversized unqualified
allocations, a 12-worker baseline allocation and a substituted replay
digest. Controllers 1148 and 1149 depend on the original window-twelve
comparisons. The previous downstream followers were held while still
unstarted. The pilot runs window thirteen on its original setup. After
its three reviews and two boost comparisons per wave pass, window
fourteen uses four native Rust threads per case and 12 Python workers for
the strongest boost. The other reviews use eight workers. The period
reducer runs when both wave clocks reach the represented end time.
[Benchmarks, rehearsal and Slurm dependencies](../../../tests/reference/m2c_oblique_wave/c02-b01-fast-review-handoff-20261206/handoff.json)

### Travelling window ten at the negative periodic seam

The large-boost run, job 1045, recorded 213 accepted intervals and
214 complete snapshots. At the next endpoint, $t=0.020520913227894885$,
16 generator coordinates crossed the negative $z$ seam. Their
binary64 lifted positions require more than 53 significant bits
after adding the unit period to obtain the primary coordinate.
The exact recentering guard stopped the run before that stage and
the window produced no checkpoint. Its dependent comparison was
cancelled by Slurm.

The exact-coordinate diagnostic matched all 512 macro anchors to
the parent checkpoint, reconstructed every accepted clock interval
and reproduced the last snapshot's coordinate words. Rounding the
primary coordinate at the recorded winding would preserve the
accepted prefix. Across the already planned knots of this window,
the greatest additional unit-box coordinate error would be
$1015/2^{64}$, below $2^{-54}$. This establishes the literal seam
control for the opt-in `moving-mesh/rounded-unit-periodic-chart` build.
Its translated-cloud path rounds the primary coordinate in the unit
chart and canonicalizes an upper-seam rounding to the lower face and
next winding. The independent checkpoint reader selects those exact
coordinate words with the `periodic_chart: rounded-unit-v1` case
field. The resumed windows retain the original independent physical and
boost comparisons.
[Original failure, coordinate words and exact replay](../../../tests/reference/m2c_oblique_wave/c02-b01-travelling-w10-seam-20261206/verification.json)

### Rounded-chart restart from the nine-window record

The recovered standing comparison, job 1078, passed both frame checks on
the three original outputs after the first comparison stopped on a launcher
argument error. The standing and travelling windows both reached
`0.018791806071967336`.

Newton job 1081 passed formatting, strict Clippy and the release build.
It rebuilt all six reviewed endpoints under the opt-in rounded-chart
executable. The restarts preserved every byte outside the two build
fingerprints and the enclosing checksum. The native reader rejected
substituted checkpoint, source and executable digests and an existing
destination. Job 1082 passed 11 reader controls and checked all six
staged inputs against the original independent reports.

All six window-ten runs independently passed. Both waves reached
$10T/128$, and all four boost comparisons passed. The largest normalized
$L_1$ difference was $1.90\times10^{-12}$ against the $10^{-8}$ limit.
The strongest boosts took about 16 minutes of native evolution each and
nearly 33 minutes of independent review.
Jobs 1089 and 1090 released the three frames per wave for window eleven.
All six independent reviews passed. Both waves reached $11T/128$, and
jobs 1116 and 1112 passed all four boost comparisons before releasing
window twelve. The largest normalized $L_1$ difference was
$1.94\times10^{-12}$ against the $10^{-8}$ limit. The complete
rounded-chart period uses a separate manifest with the original build
through window nine and a single verified transition to the rounded
build.
[Restart, control and Slurm release receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-chart-restart-20261206/verification.json)
[Window-ten results and automatic handoff receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-chart-window10-20261206/window10-and-continuation.json) · [Controller sources](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-chart-window10-20261206/controller-sources.tar.gz)
[Window-eleven results and window-twelve release](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-chart-window11-20261206/window11-and-continuation.json)

Both waves completed window twelve through $12T/128$. The largest
normalized $L_1$ boost difference was $2.03\times10^{-12}$. Both
comparisons passed and released the six window-thirteen runs. The new
controllers attached to the original window-thirteen frames and wait
for their passing comparisons before changing the capture and review.
[Window-twelve reviews and original window-thirteen receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-chart-window12-20261206/window12-and-continuation.json)

Both window-thirteen comparisons passed at $13T/128$. The largest
normalized $L_1$ boost difference was $2.15\times10^{-12}$ against
the $10^{-8}$ limit. The six window-fourteen jobs started from the
verified parent checkpoints and use the qualified integer-moment
reviewer and gzip level 1 capture. The strongest boost in each wave
has 12 review workers and retains four native Rust threads.
[Window-thirteen reviews and window-fourteen release](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-chart-window13-20261206/window13-and-continuation.json)

Both waves also passed window fourteen at $14T/128$ in all three
frames. The largest geometry difference was 1.6e-14 and the largest
normalized $L_1$ difference was 2.21e-12. The qualified integer
moments and gzip level 1 were used in all six runs. The independent
readers used eight cores for the first two frames and twelve for the
strongest boost. All six window-fifteen runs were released from the
verified checkpoints.
[Window fourteen and verified continuation](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-window14-20261206/window14-and-continuation.json)

Both waves passed window fifteen at $15T/128$ in all three frames.
The six independently reviewed runs each covered 257 intervals. The
largest geometry discrepancy was $1.73\times10^{-14}$, and the largest
normalized $L_1$ boost discrepancy was $2.31\times10^{-12}$.
All six window-sixteen runs used the verified native checkpoints.
[Window fifteen and verified continuation](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-window15-20261207/window15-and-continuation.json)

On the original travelling window-fourteen traces, jobs 1255 and 1256
each reproduced eight physical ledgers and checked nine snapshots on
four cores. Snapshot verification took 46.03 of
49.61 seconds for the unboosted frame and
164.84 of 168.22 seconds for the strongest
boost. The eight ledger comparisons took less than three seconds in
each replay.
[Matched review phase measurements](../../../tests/reference/m2c_oblique_wave/c02-b01-window14-review-phase-profile-20261206/verification.json)

Translate the periodic bins by the same common frame shift before
computing the exact covering radius. The translated bins still tile the
box, so every point retains a certified candidate set on the physical
mesh. On the strongest travelling boost, the eight-interval comparison
reduced the largest image-offset count from 2,657 to 125 and the paired
median time from 170.79 to 50.37 seconds. The complete independent replay
on twelve cores reproduced every scientific field of the original report
over 257 intervals and 258 snapshots. Its time fell from 1,610.99 to
878.02 seconds. The published reader uses the verified translated bins.
[Paired and complete review records](../../../tests/reference/m2c_oblique_wave/c02-b01-translated-cover-20261207/verification.json)

The original B01 continuation kept its frozen reader. At window 36
all six archived streams reproduced the scientific reports byte for
byte with the translated reader. The strongest standing and travelling
boosts took 843 and 850 seconds to review. After the paired checks,
`advance_b01_slurm.py --translated-cover-proof` can carry this change
into a new stage. See the [replay, timings and handoff](../../../tests/reference/m2c_oblique_wave/b01-translated-w36-20261214/README.md)
for the complete command and the inherited checks.

### Advective-gauge replay across the restart

Read-only job 1094 replayed the original strongest-boost travelling
window from native job 736. It matched the stored constant-gauge offset
after all 256 accepted intervals. The largest normalized magnetic-mean
drift over 512 Heun stages was $5.43\times10^{-15}$. The observed offset
differed from the exact integration of those time increments by
$3.94\times10^{-17}$.

Jobs 1095–1100 passed the audit for all six frames through window ten.
They checked the original and migrated parent identities, the stored
gauge words and 30,892 Heun stages. The maximum absolute gauge-offset
roundoff was $4.54\times10^{-15}$ and the largest normalized stage
magnetic-mean drift was $6.11\times10^{-15}$.
[First replay and audit release](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-gauge-replay-20261206/verification.json) · [Ten-window results](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-gauge-replay-20261206/ten-window-results.json)

Jobs 1185–1190 extended all six gauge audits through window twelve.
The audits recomputed the first ten windows from the sealed independent
ledgers and replayed the native traces for windows eleven and twelve.
Across the 6,168 new Heun stages, the largest normalized magnetic-mean
drift was $6.20\times10^{-15}$. The largest absolute gauge-offset
roundoff was $6.56\times10^{-15}$, with each checkpoint's gauge words
reproduced exactly. The first attempt compared tuples directly with
archived JSON arrays and rejected the valid prefix. The corrected
audit passed for all six frames and rejected a substituted gauge word
even after the changed report was given a new digest.
[Window-twelve gauge results and both attempts](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-gauge-incremental-w12-20261206/verification.json)

Jobs 1217–1222 reused the six verified twelve-window prefixes and
replayed each original window-thirteen trace. Across 3,084 new Heun
stages, the largest normalized magnetic-mean drift was
$4.58\times10^{-15}$. The largest gauge-offset roundoff was
$8.01\times10^{-15}$, with every saved gauge word reproduced exactly.
[Window-thirteen gauge replays and source receipts](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-gauge-incremental-w13-20261206/verification.json)

The six window-fourteen gauge replays matched the stored binary64
offsets through all 3,084 newly audited Heun stages. The maximum
normalized stage magnetic-mean drift was 5.05e-15, and the largest
absolute gauge offset roundoff was 1e-14.
[Window-fourteen gauge replays](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-gauge-incremental-w14-20261206/verification.json)

All six window-fifteen gauge replays passed from the verified prefixes.
Across the additional 3,084 predictor and corrector stages, the largest
normalized magnetic-mean drift was $5.28\times10^{-15}$. The largest
absolute difference from the rounded-frame gauge offset was
$1.21\times10^{-14}$.
[Window-fifteen gauge replays](../../../tests/reference/m2c_oblique_wave/c02-b01-rounded-gauge-incremental-w15-20261207/verification.json)


### Geometry rebuild for rigid jittered meshes

A uniform periodic translation has constant face area vectors and
covariances, and each polygon centroid moves at the common generator
velocity. The non-product rigid path can build the rounded endpoint
geometry with the same exact clipping, shared-face assembly and
validation used by the full support path. It can omit the separate
inventory of all incident bisectors at every vertex because the
polygon derivatives follow directly from the common velocity.
The cell and face rates still come from the rebuilt metrics and
the usual shared-face swept-volume construction.

The seam-crossing control reproduced the full-support checkpoint bytes
and both physical exchange ledgers. Both jittered rigid travelling
calibrations reproduced every recorded stage word. These are elapsed
times for two accepted steps in separate four-CPU REANA allocations.

| Resolution | Retained supports | Omitted supports | Peak RSS, retained and omitted |
| --- | ---: | ---: | ---: |
| $8^3$ | 5.26 s | 12.60 s | 90,772 and 81,324 KiB |
| $16^3$ | 61.31 s | 102.29 s | 641,340 and 581,804 KiB |

The measured memory fell and the elapsed time rose in both allocations.
The development branch uses the retained-support path for the full
wave campaigns. The evidence includes the corrected four-CPU
polygon-rate regression and the exact implementation tested.
[Timing, source revision and control evidence](../../../tests/reference/m2c_oblique_wave/c02-rigid-geometry-calibration-20261203/verification.json)

At $8^3$ and cap $T/128$, the two complete residual-correction periods on
jittered fixed meshes took 60.9–61.1 seconds. Their rigid counterparts
took 6,657–6,740 seconds in separate four-CPU REANA allocations. Each run
accepted 128 steps, and the recorded stage solve counts spanned 85–88.
These timings motivate profiling the moving geometry over a complete
period. [Fixed-wave traces](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/coarse-n8-fixed-regular-rigid/verification.json) · [Rigid-wave traces](../../../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/n8-jitter-rigid-lower-cap/verification.json)

A paired REANA allocation ran the first four $8^3$ rigid jittered steps twice
at each Rayon team size. Every invocation reproduced the stage words and
checkpoint digest. The table gives medians across the two invocations.

| Rayon threads | Median tessellation time per step | Four-step wall time including startup | Child CPU time |
| ---: | ---: | ---: | ---: |
| 1 | 17.59 s | 90.26 s | 87.98 s |
| 4 | 8.80 s | 45.69 s | 105.45 s |
| 8 | 7.60 s | 40.79 s | 107.31 s |

Eight threads reduced wall time by 10.7% relative to four in that
allocation. The complete timed fixed-mesh replay reproduced every native
scientific output byte in 50.99 seconds, with 42.78 seconds in the Heun
advance across all 128 steps.
[Paired wall times, CPU times and full fixed replay](../../../tests/reference/m2c_oblique_wave/c02-rigid-thread-cost-20261203/verification.json)

The timed rigid $8^3$ travelling wave reproduced all 6,592,543 bytes of its
previously reviewed scientific trace. In this allocation the native run
took 2,766.49 seconds. Tessellation used 98.67% of measured step time.
Its median rose from 2.98 seconds during the first four steps to 26.97
seconds over the full 128-step period. Geometry operators took 25.58
seconds in total and the Heun advance took 10.99 seconds.

An ordered shared-face validation trial reproduced the same early stage
words. Its median four-step wall time rose from 42.19 to 43.99 seconds
in the paired allocation, and the change was reverted. In the first
timing trial on the late geometry, the baseline exceeded the 180-second
child limit before completing four steps.
[Complete rigid timings, paired face trial and deadline receipt](../../../tests/reference/m2c_oblique_wave/c02-rigid-full-period-timing-20261203/verification.json)

Replaying the actual rigid step sizes reproduced the recorded final
generator positions and winding counters exactly. The anchored covering
grid used four bins per axis on 92 of 128 accepted steps because some
finer boxes were empty. A translated partition had an occupied box at
every location on the eight-bin grid throughout the replay. At step 41,
the anchored fine grid occupied 490 of 512 boxes, while shifting the
cover around the first owner occupied all 512. The stored step-41 catalog
gives both cover methods the same rounded geometry.
[Exact occupancy replay and late geometry fixture](../../../tests/reference/m2c_oblique_wave/c02-rigid-bin-occupancy-20261203/verification.json)

The translated cover bounds the radius with an actual site in every
shifted bin. The search uses the original bin addresses and exact distance
criterion. If the shifted cover has an empty bin, construction uses the
coarser cover. Five independent geometry and evolution controls passed.
Starting both executables on the stored step-41 geometry reproduced every
recorded stage value in four accepted steps. In the same four-CPU
allocation, median four-step wall time fell from 269.39 to 57.31 seconds.
Median total tessellation time fell from 208.79 to 42.38 seconds. A
separate full-period replay checks the original wave from its initial state.
[Translated-cover controls and late-geometry comparison](../../../tests/reference/m2c_oblique_wave/c02-shifted-cover-late-replay-20261203/verification.json)

The translated cover reproduced all 6,592,543 bytes of the complete
independently reviewed travelling-wave trace at $8^3$ and cap $T/128$.
Across its 128 accepted steps, tessellation took 549.84 seconds. The
timed baseline used 2,726.59 seconds for tessellation. Total native
times were 588.62 and 2,766.49 seconds in separate four-CPU allocations.
The replicated science and full-period timings support running the
standing wave at both caps and the travelling wave at $T/256$ on the
same optimized executable.
[Complete replay and registered case releases](../../../tests/reference/m2c_oblique_wave/c02-shifted-cover-full-rigid-period-20261203/verification.json)

### Parallel tessellation and reused exact predicates

The indexed builder feeds four owners per Rayon worker to each ordered
assembly batch. The shared-face closure checks run independently by cell
and preserve the incidence sum order. Within a clip, copies of a vertex
with the same defining plane triple reuse its exact halfspace sign. The
clipping order and logical predicate budget are preserved.

Six separate REANA controls covered exact cuts and contacts, threaded
ordering, agreement with all-pairs geometry, periodic crossings,
self-images and the certified uniform-state step. The short rigid-wave
comparison initialized the two builds from the same analytic state on the
stored $8^3$ step-41 geometry. Every recorded stage word matched across
both builds and thread counts. A separate three-step comparison also
matched the saved scientific state and full numerical trace. The two
sealed checkpoint envelopes retained their respective executable and
source fingerprints. Each result below is the median of two three-step
trials in the same eight-CPU allocation.

| Threads | Baseline tessellation | Candidate tessellation | Baseline native run | Candidate native run |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 29.37 s | 22.18 s | 41.79 s | 32.35 s |
| 8 | 22.50 s | 12.66 s | 33.23 s | 19.61 s |

[Matched trials, exact controls and sealed state evidence](../../../tests/reference/m2c_oblique_wave/c02-tessellation-throughput-20261203/verification-late8.json)

On the stored $16^3$ step-128 geometry, the first four-thread pair
reduced tessellation from 237.40 to 162.41 seconds and native time from
354.09 to 255.36 seconds across two steps. The three completed trials
matched every scientific stage word. The eight-thread baseline exceeded
the 360-second child limit and stopped the eight-trial sequence after
the first four attempts. [Completed trials and preserved timeout](../../../tests/reference/m2c_oblique_wave/c02-tessellation-throughput-20261203/verification-late16-parallel-prefix.json)

A follow-up on that geometry compared exact dyadic distances with aligned
limbs and avoided temporary allocations. All eight timed trials finished
with matching scientific stage words. Median tessellation time at four
threads fell from 203.80 to 170.83 seconds. At eight threads it changed
from 114.63 to 116.67 seconds, and median child CPU time fell from 845.87
to 765.01 seconds. The host checker initially compared the full
cross-build checkpoint hashes. A read-only reduction of the original
outputs confirmed identical stage words and stable checkpoint hashes
within each build. [Eight timing trials, exact arithmetic controls and both checker results](../../../tests/reference/m2c_oblique_wave/c02-tessellation-throughput-20261203/verification-late16-aligned.json)

### Tighter certified periodic search

The index proposes a shifted cover by centering the gaps between generator
residues along each axis. It checks every box for occupancy and computes
the cover bound $R^2$ with exact dyadic distances to corners. A candidate
whose squared separation exceeds $4R^2$ cannot support a cell vertex.
The original bin addresses and exact clipping order are preserved.

All eight REANA controls passed, covering exact geometry, a clustered
mesh with empty bins, seam crossings, thread ordering and the uniform
coupled step. The timings compare the previous aligned-dyadic build with
the centered cover. Both binaries initialized on the same recorded
geometry at eight threads. Every stage word matched. The $8^3$ row gives
medians from two three-step trials per build. The $16^3$ row gives one
two-step trial per build.

| Mesh | Previous tessellation | Centered-cover tessellation | Previous native run | Centered-cover native run |
| --- | ---: | ---: | ---: | ---: |
| $8^3$ | 21.05 s | 14.90 s | 31.92 s | 23.67 s |
| $16^3$ | 114.56 s | 60.75 s | 207.49 s | 115.68 s |

In the $16^3$ pair, child CPU time fell from 760.66 to 363.82 seconds.
A separate $8^3$ comparison with the original tessellator reproduced
every saved scientific state byte and the full numerical trace. Each
checkpoint envelope kept its own source and executable fingerprints.
[Matched trials, geometry controls and full-state comparison](../../../tests/reference/m2c_oblique_wave/c02-tessellation-throughput-20261203/verification-shifted-cover.json)

A matched $32^3$ jittered rigid travelling-wave run compared the combined
changes with the original tessellator on eight threads. Tessellation
during the first accepted step fell from 806.25 to 301.48 seconds.
Initialization fell from 575.54 to 324.63 seconds, and total native time
fell from 1,448.00 to 690.06 seconds. Child CPU time fell from 3,152.96
to 2,383.94 seconds. Both trials used the same prepared catalog and their
scientific stage records matched byte for byte.
[Matched first-step timing, input and source identities](../../../tests/reference/m2c_oblique_wave/c02-tessellation-throughput-20261203/verification-initial32.json)

A floating-point distance filter rejected only pairs whose outward-rounded
lower bound exceeded the exact cover limit's upper bound. All ten
controls and the full $8^3$ saved-state comparison passed. At eight
threads the median tessellation time changed from 3.60 to 3.47 seconds
at $8^3$, and from 60.86 to 64.93 seconds at $16^3$. Median child CPU
time changed by about 1% at both sizes. The development branch reverted
the filter after the larger comparison. [Matched filter trials and exact saved-state check](../../../tests/reference/m2c_oblique_wave/c02-tessellation-throughput-20261203/verification-distance-filter.json)

### Direct accumulation of aligned dyadic limbs

Exact sums and differences read limbs from the two input significands
at their aligned positions and accumulate directly in the result. The
REANA controls checked signed integer references, carry and alignment
limits, binary64 rounding, clipped polygons, periodic images and
threaded geometry. All 15 controls passed.

The medians below use eight threads and two trials per build on each
recorded mesh. The baseline uses the tighter periodic cover. Each
pair reproduced the scientific stage records. A separate $8^3$ replay
against the original tessellator reproduced the saved scientific state.

| Mesh | Baseline tessellation | Direct-accumulation tessellation | Baseline native run | Direct-accumulation native run |
| --- | ---: | ---: | ---: | ---: |
| $8^3$ | 10.72 s | 10.12 s | 18.45 s | 17.40 s |
| $16^3$ | 18.77 s | 15.89 s | 34.01 s | 29.51 s |

Median child CPU time on $16^3$ fell from 157.11 to 133.58 seconds.
[Paired trials, arithmetic controls and saved-state evidence](../../../tests/reference/m2c_oblique_wave/c02-tessellation-throughput-20261203/verification-virtual-dyadic.json)

On the same prepared $32^3$ catalog, one paired first-step trial per
build measured 93.44 and 79.96 seconds in tessellation. Total native
time fell from 206.11 to 178.12 seconds, and child CPU time fell from
976.81 to 825.08 seconds. The paired stage records agreed byte for byte.
[Matched $32^3$ arithmetic trial and preparation receipts](../../../tests/reference/m2c_oblique_wave/c02-tessellation-throughput-20261203/verification-virtual-dyadic32.json)

### Reusing exact plane minors

Three intersecting planes define each clipped vertex. The denominator
and three coordinate numerators reuse the six exact two-column minors
from the last two rows. All 16 REANA controls passed, including a direct
comparison of the exact integer words against four separate determinants.

The paired eight-thread runs use the same prepared catalogs and reproduce
the scientific stage records. The $8^3$ and $16^3$ rows give medians of
two trials per build, covering three and two accepted steps respectively.
The $32^3$ row gives one first-step trial per build in a separate
allocation. In the $32^3$ pair, child CPU time fell from 1,967.65 to
1,855.10 seconds. A separate $8^3$ replay also matched the saved
scientific state across four and eight threads.

| Mesh | Baseline tessellation | Tessellation with reuse | Baseline native run | Native run with reuse |
| --- | ---: | ---: | ---: | ---: |
| $8^3$ | 9.08 s | 6.20 s | 15.89 s | 11.55 s |
| $16^3$ | 12.57 s | 11.75 s | 23.47 s | 22.35 s |
| $32^3$ | 191.85 s | 185.11 s | 434.45 s | 400.24 s |

The same optimized executable also ran on the $16^3$ catalog with
one, two, four and eight threads in one allocation. There were two
trials per layout and two accepted steps per trial. Every layout
produced the same scientific stage records and checkpoint digest.
Eight threads gave a $5.38\times$ tessellation speedup and a
$4.62\times$ speedup for the whole native invocation.

| Threads | Median tessellation | Median native run |
| ---: | ---: | ---: |
| 1 | 61.95 s | 102.44 s |
| 2 | 38.84 s | 64.00 s |
| 4 | 20.46 s | 35.79 s |
| 8 | 11.51 s | 22.15 s |

[Exact controls, paired timings, thread scaling and saved-state evidence](../../../tests/reference/m2c_oblique_wave/c02-tessellation-throughput-20261203/verification-shared-plane-minors.json)

### Reusing the intersection on a shared edge

When a plane cuts a polyhedron edge, both adjoining face loops reuse the
exact vertex from the two edge supports and the cutting plane. Each loop
keeps its own additional supports, and each intersection request counts
toward the original predicate limit. All 17 REANA controls passed.

The paired eight-thread trials reproduced the scientific stage records
at all three sizes. A separate $8^3$ replay matched the saved scientific
state. The $16^3$ and $32^3$ comparisons also ran with the executable order
reversed in separate allocations. The cache reduced child CPU time in
all five comparisons, while the smaller wall timings varied.

| Mesh and trial order | Baseline tessellation | Tessellation with reuse | Baseline child CPU | Child CPU with reuse |
| --- | ---: | ---: | ---: | ---: |
| $8^3$, original | 6.21 s | 6.56 s | 44.71 s | 44.06 s |
| $16^3$, original | 15.67 s | 20.00 s | 124.68 s | 123.49 s |
| $16^3$, reversed | 11.66 s | 11.38 s | 124.27 s | 122.06 s |
| $32^3$, original | 62.01 s | 52.09 s | 748.94 s | 712.07 s |
| $32^3$, reversed | 211.92 s | 206.09 s | 1,876.07 s | 1,834.35 s |

Each $8^3$ row covers three accepted steps and each $16^3$ row covers
two. Both give medians of two trials per build. Each $32^3$ row gives
one first-step trial per build. [Both executable orders and exact validation](../../../tests/reference/m2c_oblique_wave/c02-tessellation-throughput-20261203/verification-shared-edge-reuse.json)

### Reusing exact clips in the event clock

The indexed witness query retains the latest left-owner clip within each
immutable rounded cloud. A query copies that clip and its predicate and
vertex budgets, clips the other owner, and checks their complete common
polygon. The cache holds at most 1,024 vertices per cloud. The original
uncached query remains the reference in the owner-face control.

Both builds passed the frozen build checks. Three separate REANA
controls passed for periodic images, left-owner reuse against the
all-pairs reference, and the complete weighted physical witness.

On the regular deforming $8^3$ standing-wave clock at cap $T/128$, all
four measurements emitted the same complete clock and 3,036 face
witnesses. The same worker ran the builds in baseline, candidate,
candidate, baseline order with four threads and 16 GiB. Baseline times
were 165.88 and 201.27 seconds, with a median of 183.57 seconds. The
candidate took 156.08 and 156.04 seconds, with a median of 156.06 seconds.
The measured median speedup was 1.18× on this clock. The initial local
header check rejected the multiline capture because it expected the
first line to contain only its schema word. The corrected checker
verified the original capture with the full header and face count.
[Exact clock, raw timings and build and test receipts](../../../tests/reference/m2c_oblique_wave/c02-owner-clip-reuse-6d6788927f/verification.json).

### Faster certified owner-path planning (8 December 2026)

On the regular deforming $8^3$ lattice, certified owner-path topology
planning took about 91% of a metric-event step. Three exact changes
reduce it without changing any certified result.

1. The enumerated minors are expanded along their last row. The
   lower-order minors of the current leading rows are kept, so each is
   formed once per prefix. With exact normalized coefficients every
   minor is the same polynomial as the direct cofactor expansion, which
   remains the reference.
2. Root isolation divides out the exact start root $s^k$. Sturm chains
   are built for the cofactor only when an interval-Horner enclosure
   does not already exclude every root on $[0,1]$. The cofactor has the
   same distinct roots and multiplicities on $(0,1]$. In the profiled
   step every one of the 2,556,304 isolations had a start root and no
   other root. Building their Sturm chains had taken 135 of the 139
   CPU-seconds spent in isolation.
3. Dyadic significands of up to 16 limbs are stored inline. Addition,
   subtraction and multiplication use plain slice loops.

The same minors, strict signs, roots, bases and witnesses are still
checked, and no gate changes. With the registered B01 $8^3$ catalog,
four threads and cap $T/128$, one metric-event step emitted
byte-identical output. The standing wave dropped from 152.4 to 29.3 s
and the travelling wave from 164.6 to 30.3 s, measured locally. The
complete standing B01 window 1 (one plan, then 256 steps) took 359.3 s
before and 195 s after. Its 2,523,609 output lines agree, apart from
the checkpoint line that binds the executable fingerprint. The steps now
dominate the window, mostly exact halfspace clipping during
re-tessellation. New unit tests compare each path with the previous
implementation.
[Local timings and hashes](../../../tests/reference/m2c_oblique_wave/c02-event-path-speed-20261208/local-8cubed.json)

Newton repeated the comparison with both sources built by the same Linux
toolchain (jobs 1485–1494). The build job also ran `cargo fmt`, clippy
and the 285 moving-mesh release tests. On four cores the resolved-limiter
step took 462.6 s before and 96.1 s after, for both waves. B01 window 1
took 1,170.9 s and 1,169.3 s before and 626.7 s and 626.6 s after. All
four outputs agree line for line apart from the one `EVENT_CHECKPOINT`
line per window. The checkpoint files have the same length and differ in
95 and 96 of 82,500 bytes. The comparison counts these bytes but does
not decode them.
[Newton comparison](../../../tests/reference/m2c_oblique_wave/c02-event-path-speed-20261208/newton-comparison.json)

### Exact hull reuse in re-tessellation (8 December 2026)

After the planning change, the 256 steps took most of a B01 window. About
two thirds of their owner clipping was the exact projected hull, which each
cut runs again on every face of the cell. Three exact changes reduce it.

1. The hull sorts and chains vertex indices, so each vertex moves into the
   result once instead of being cloned into the sorted list and both
   chains. The second projected axis is compared only when the first ties.
   The extreme vertex is found by index before any exact comparison.
2. Within one cell's clipping sequence a vertex's defining plane triple
   fixes its stored homogeneous point. Hull order, equality and orientation
   results are therefore kept by triple, and an unchanged face does not
   recompute them after the next cut. Every query still ticks the
   predicate budget.
3. `validate` keeps the exact plane signs of each distinct final vertex,
   and the supported-face vertex lists reuse them. A homogeneous side value
   is the point's denominator times that of the rational point, so a copy
   whose denominator has the other sign takes the opposite sign.

Tests compare the hull with the previous implementation, cached with
direct clipping sequences, and kept with direct signs. On the $8^3$ B01
catalog with four threads, window 1 took 147.6 s for the standing wave
(195 s with the planning change alone, 359.3 s before it) and 146.8 s for
the travelling wave (193.6 s). Apart from the checkpoint line, both
windows and both single steps are byte-identical to the planning-change
output. A certified binary64 sign filter with exact fallback could remove
most of the remaining exact work. The exact module excludes float
predicates, so that filter waits for an owner decision.
[Local timings and hashes](../../../tests/reference/m2c_oblique_wave/c02-event-path-speed-20261208/local-8cubed-hull.json)

### Parallel shared-face experiment

The indexed tessellator stages matched owner polygons in bounded batches.
Each exact polygon comparison can run on a separate Rayon worker. Face
indices and incidences are published in canonical key order. The
validator resolves errors in the same owner order as the serial path.

All ten independent REANA controls passed, including a test that injects
an earlier polygon mismatch and a later owner error. On the recorded
$8^3$ mesh, median tessellation time was 3.55 seconds before the change
and 3.60 seconds afterward. The scientific stage records and a separate
saved-state comparison with the original build agreed byte for byte.
[Build, exact controls, paired timing and saved-state evidence](../../../tests/reference/m2c_oblique_wave/c02-tessellation-throughput-20261203/verification-parallel-face-pairing-late8.json)

The two-step $16^3$ trials raised median tessellation time from 61.23 to
68.77 seconds and median native time from 116.01 to 131.59 seconds.
Median child CPU time rose from 359.64 to 372.43 seconds. The development
branch reverted this experiment. [Four matched $16^3$ trials](../../../tests/reference/m2c_oblique_wave/c02-tessellation-throughput-20261203/verification-parallel-face-pairing-late16.json)

### Stationary geometry reuse

A fixed-mesh step can retain its validated geometry, polygon rates, curl,
screening map and reconstruction fits. The solver checks zero generator
velocities and bitwise equality of the newly represented endpoints,
including IDs and windings. The geometry epoch then remains stable while
gas, magnetic potential, cleaning and gauge state advance through both
Heun stages. The stationary irregular-wave control compares the checkpoint
bytes and both stages' corrected exchanges against a fresh geometry build
on each step.
