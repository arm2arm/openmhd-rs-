# C03 initial conditions for the 3D blast and vortex

**Frozen gate (8 December 2026).** The owner scoped C03 to the scoped C02.
Its limits, scope and costed run plan are frozen before execution in
[FREEZE.md](FREEZE.md). The campaign ran on 8–9 December 2026 and failed
against the frozen limits; see [RESULTS.md](RESULTS.md). Its sphere
field-advection ladder failed in Phase 1; the cause is analysed in
[SPHERE_INVESTIGATION.md](SPHERE_INVESTIGATION.md).

The two named fixtures initialize ideal MHD at time zero on Cartesian
Voronoi cells in the periodic unit cube. They use `gamma = 5/3`, magnetic
units with `mu0 = 1`, and the default shared-face curl for initial field
reconstruction. The initial mesh velocity is zero. Evolving mesh
motion, its physical fluxes and late-time diagnostics require their own
released configuration.

| Fixture | Initial material and field | Target comparison time |
|---|---|---|
| `periodic-blast-v1` | Density one, gas at rest, pressure 100 inside the radius-1/8 sphere centred at (1/2,1/2,1/2) and 1 outside. The harmonic field is `10*(1,0,1)/sqrt(2)` and the zero-mean potential is zero. | 0.02 |
| `periodic-orszag-tang-v1` | Density `gamma^2/(4*pi)`, pressure `gamma/(4*pi)`, the velocity in Eq. 111 with perturbation amplitude 0.2, and the zero-mean field specified below. | 1.0 |

The blast profile comes from [Springel, Mayer & Pakmor §6.7](https://arxiv.org/html/2609.35989v1#S6.SS7)
and [Gardiner & Stone §6.5](https://arxiv.org/pdf/0712.2634#page=30).
This fixture specifies periodic boundaries. It assigns pressure by the
Cartesian cell centre, including the cold value on an exact sphere tie.
The matched Cartesian constrained-transport comparison must record the
same classification and harmonic field.

The vortex uses [Springel, Mayer & Pakmor §6.10 and Eq. 111](https://arxiv.org/html/2609.35989v1#S6.SS10).
Differentiating its centroid seed
`A_z = (2*cos(2*pi*y) + cos(4*pi*x))/(4*pi)^(3/2)` gives
`B = (-sin(2*pi*y), sin(4*pi*x), 0)/sqrt(4*pi)`.
The code integrates the separable velocity and squared speed over each
Cartesian cell. The fifth material integral contains internal energy
plus that integrated kinetic energy. The solver adds
`V * dot(B,B)/2` with its actual reconstructed field once. The pressure
recovered from conservative cell means includes the unresolved kinetic
variance. The analytic magnetic cell averages remain a separate reference.

## Initial state check

`m2c-c03-initial FIXTURE N THREADS` exports the physical material, sampled
potential, stored-cell field and recovered primitives for `N = 8, 16, 32, 64`.
The independent reader verifies every exported owner and Cartesian volume,
checks the material and pressure against analytic box integrals from
endpoint antiderivatives, checks the field orientation and mean, and
reports the magnetic L1 error against analytic cell averages.
Both steps run on REANA.
[Native initializer](../../../crates/mhd-vector-pot/examples/m2c-c03-initial.rs) ·
[Independent reader](review_c03_initial.py)

The first REANA preflight passed formatting and stopped at a cell-ID
import error during Clippy. The repaired example uses the cell-ID
API exposed by the mesh crate.
[Original preflight receipt](../../../tests/reference/m2c_c03_initial/build-d4834487fa-failure.json)

## Independent constrained-transport comparison

The [source pin](athena/source.json) uses the same Athena++ v24.0
revision and BSD-3-Clause license as the M0 reference. The [problem
generator](athena/c03.cpp) initializes the staggered face means by
integrating the analytic field in each transverse direction. It writes
the sum of opposing face fluxes per cell volume as the independent
constrained-transport divergence diagnostic.
[Athena++ source](https://github.com/PrincetonUniversity/athena/tree/209a9258ee158d1965557f1a5c4193101b704dd9)

The [initial run configuration](athena/athinput.initial) exports
conserved fields, recovered pressure, cell-centred magnetic fields
and staggered divergence at cycle zero. The [pair reader](review_athena_initial.py)
reconciles the full cell inventory by its common Cartesian coordinates. It subtracts each code's magnetic energy before comparing
material energy and reports the Voronoi-to-CT magnetic difference
separately. This characterizes the two initial discrete fields before
their evolution.

The CT endpoint driver seals the cycle-zero table, the endpoint table
and the native stopping record using the same pinned binary and input.
The separate `probe` mode allows exactly one cycle at 8³ and records
the actual time reached. The `evolve` mode requires the registered
fixture time and Athena++'s time-limit termination. Each native table
retains its own staggered divergence.
[CT endpoint driver](athena/reference.py)

At 8³ both probes reproduced their archived cycle-zero tables byte for
byte and exported one new endpoint. The vortex passed, with maximum
normalized material drift of $5.52\times10^{-15}$. The blast failed
its energy budget. A separate REANA read of the same captured bytes
measured relative energy growth of $8.16\times10^{-5}$ against the
$10^{-10}$ limit. Its minimum pressure was $3.47\times10^{-18}$, the
default Athena++ pressure floor. The blast reference needs a
configuration that avoids this energy correction before full-time
reference runs. The archive retains both original output-cadence
rejections and the corrected native tables.
[Native tables, budget diagnosis and workflow evidence](../../../tests/reference/m2c_c03_initial/ct-endpoints-b9efaade7d/verification.json)

Reducing the blast CFL number from 0.25 to 0.125 and 0.0625 kept the
first-cycle minimum pressure at 0.297 and 0.651. Both matched the
cycle-zero table exactly and met the budget at one cycle. The two
short reference-only evolutions to $t=0.02$ still gained $3.11\times10^{-4}$
and $2.78\times10^{-4}$ in relative total energy across 21 and 41
cycles, respectively. The energy budget also tests for
corrections accumulated before the endpoint. The vortex reference at $t=1$
passed in 69 cycles with maximum normalized budget drift
$5.02\times10^{-15}$.
[Reduced-CFL and target-time evidence](../../../tests/reference/m2c_c03_initial/ct-reduced-cfl-563833d707/verification.json) ·
[Frozen blast flux and reconstruction cases](athena/blast_flux_calibration.json)

At the same CFL number of 0.0625, the HLLD donor-cell run still
increased total energy by $4.04\times10^{-4}$ by $t=0.02$. Both HLLE
runs reproduced the original initial table and met the unchanged
budget. With donor-cell and linear reconstruction, the maximum
material residuals were $1.32\times10^{-15}$ and $1.55\times10^{-15}$,
respectively. The independent blast refinement uses HLLE with linear
reconstruction and CFL 0.0625.
[Three target-time comparisons and the HLLE build](../../../tests/reference/m2c_c03_initial/ct-blast-flux-34ab65234c/verification.json) ·
[Frozen blast reference levels](athena/blast_refinement.json)

## Measured initial states

The corrected Rust build passed formatting, strict Clippy, release
compilation and test discovery. Six independent initial-state reviews
passed on REANA. The two 8³ Athena++ comparisons passed at cycle zero.
The largest difference in material density, momentum, gas energy or
pressure was $1.67\times10^{-16}$ across both pairs. Every reported CT
divergence was exactly zero.

| Cells per axis | Blast magnetic error | Vortex magnetic error |
|---:|---:|---:|
| 8 | 0 | 24.024% |
| 16 | 0 | 2.396% |
| 32 | 0 | 0.1682% |

These are relative volume-weighted L1 errors against analytic magnetic
cell averages at initialization. The vortex's adjacent refinement
orders were 3.33 and 3.83.
[Measured cases, source hashes and original output archive](../../../tests/reference/m2c_c03_initial/9af0e871b0/verification.json)

## Cartesian refinement measurements

The independent CT initializer supports 8³, 16³ and 32³ cells with the
same pinned binary. For a fine-to-coarse comparison, each group of eight
fine cells contributes its equal-volume average to the enclosing coarse
cell. This preserves the integrated mass, momentum and total energy.
Pressure and cell-centred magnetic field are averaged as separate measured
quantities. The reader reports the native staggered CT divergence and
checks the initial cell data against analytic box integrals.

The magnetic spectrum sums $|\widehat{B}(k)|^2/2$ over shells centred on
integer mode radii. The Fourier coefficients use $1/N^3$ normalization.
The reported real-space magnetic energy checks the spectral sum, including
the uniform field in shell zero. Adjacent-grid differences measure the
cycle-zero discretizations, including the changing cell-centre hot mask
in the blast. The target-time comparisons below measure the corresponding
evolved reference grids.
[Refinement reader](review_athena_refinement.py) ·
[Analytic controls](test_athena_refinement.py)

Both three-resolution CT ladders and the two analytic controls passed
on REANA. Across 74,752 inspected cells, the largest absolute discrepancy
from the analytic initial data was $1.42\times10^{-14}$. Staggered
divergence was exactly zero throughout the initial data. The real-space
and spectral magnetic energies differed by at most $6.94\times10^{-18}$.

The classified hot volume of the blast was 0.015625, 0.0078125 and
0.00854492 at 8³, 16³ and 32³. Its adjacent pressure L1 differences
were 0.77344 and 0.21753. The corresponding vortex differences were
0.002931 and 0.000748. Each pair compares the coarser native pressure
with the restricted finer pressure. Periodic budgets for each future
run need to use that run's own initial integral because the blast mask
changes with resolution.
[Verified ladders, controls and native initial tables](../../../tests/reference/m2c_c03_initial/ct-refinement-c21829424b/verification.json)

Four more independent comparisons paired the 16³ and 32³ CT grids
with the reviewed Rust initial states. The maximum difference in
density, momentum, gas energy or pressure was $2.78\times10^{-16}$.
The blast fields agreed exactly. The vortex's relative magnetic
differences at 16³ and 32³ were 2.396% and 0.1682%, respectively.
[Verified finer CT–Voronoi pairs](../../../tests/reference/m2c_c03_initial/ct-voronoi-finer-fac57e73ba/verification.json)

### Evolved reference grids

The 16³ and 32³ Athena++ blast and vortex runs reached their registered
times and passed independent endpoint budget and pressure checks.
Each case ran two ordered REANA steps, `native` and `review`. The reader
used the original native files in the same workspace and verified the
cycle-zero table against its frozen identity. The host launcher initially
named the cases using only the workflow specification, which was shared
by both resolutions. The missing levels were launched with names keyed
to the complete input plan. The two completed native runs were reused.

| Fixture | Time | Grid | Cycles | Minimum pressure | Maximum normalized budget drift |
| --- | ---: | ---: | ---: | ---: | ---: |
| Blast, HLLE with linear reconstruction | 0.02 | 16³ | 75 | 0.79763 | $4.66\times10^{-15}$ |
| Blast, HLLE with linear reconstruction | 0.02 | 32³ | 173 | 0.74605 | $2.22\times10^{-14}$ |
| Vortex, HLLD with linear reconstruction | 1 | 16³ | 153 | 0.08762 | $1.02\times10^{-13}$ |
| Vortex, HLLD with linear reconstruction | 1 | 32³ | 333 | 0.04944 | $2.13\times10^{-13}$ |

[Native and review steps, output hashes and recovery receipts](../../../tests/reference/m2c_c03_initial/ct-workspace-refinement-20261203/verification.json)

A separate REANA reduction of each 8³–32³ ladder compared the evolved
coarse grid with the volume-averaged finer grid in code units. The
magnetic error integrates the magnitude of the vector difference.
The vortex's magnetic disagreement increased on the second refinement.
These values quantify disagreement within the Athena++ reference
family. The evolved Voronoi cases and their common-grid comparisons
are still pending.

| Fixture | Grid pair | Pressure L1 | Magnetic vector L1 |
| --- | --- | ---: | ---: |
| Blast | 8³ and 16³ | 0.79970 | 0.11177 |
| Blast | 16³ and 32³ | 0.24451 | 0.07555 |
| Vortex | 8³ and 16³ | 0.02993 | 0.08898 |
| Vortex | 16³ and 32³ | 0.02941 | 0.13603 |

[Independent target-time reductions, budgets and source pins](../../../tests/reference/m2c_c03_initial/ct-target-refinement-c88f742e57/verification.json)

### Reference extension to 64³

The two initial-state runs checked all 262,144 cells per fixture against
the analytic Cartesian integrals. Their largest absolute discrepancies
were $1.42\times10^{-14}$ for the blast and $2.22\times10^{-16}$ for the
vortex. Staggered divergence was zero in both initial tables. Each
evolution reproduced its independently reviewed cycle-zero bytes.
[Frozen reference extension](athena/target_refinement_64.json)

The vortex reached $t=1$ in 702 cycles. It passed the pressure checks
and the unchanged $10^{-10}$ budget limit. Across 32³ and 64³, the
pressure and magnetic-vector L1 differences on the 32³ grid were
0.03172 and 0.12387. Restricted again to the common 8³ grid, they were
0.02330 and 0.08547. The magnetic difference decreased from the
previous adjacent-grid value of 0.13603. The pressure difference grew
from 0.02941. These are reference differences in the benchmark's code units.
[Reviewed vortex tables and pair measurements](../../../tests/reference/m2c_c03_initial/ct-refinement64-d8f140088d/vortex/verification.json)

The linear HLLE blast reached $t=0.02$ in 367 cycles with minimum
pressure 0.78461. It failed the energy budget with relative drift
$1.24\times10^{-7}$. A compensated sum of both archived energy tables
confirmed the drift. The same calculation gave identical binary64
mass and energy totals for the vortex. Athena++ can change the
conserved energy when enforcing a pressure floor at a stage, so the blast's
positive endpoint does not rule out an earlier correction. Its 64³
result is excluded from the conservative reference ladder.
[Original nonpassing blast](../../../tests/reference/m2c_c03_initial/ct-refinement64-d8f140088d/blast/verification.json) ·
[Athena++ equation of state at the pinned revision](https://github.com/PrincetonUniversity/athena/blob/209a9258ee158d1965557f1a5c4193101b704dd9/src/eos/adiabatic_mhd.cpp#L58-L76)

### Vortex timestep sensitivity at 64³

A second 64³ vortex used the same reference binary and cycle-zero
table with the CFL number halved from 0.25 to 0.125. It reached
$t=1$ in 1,405 cycles and passed the independent pressure and budget
checks. The minimum pressure was 0.02609 and the maximum normalized
budget drift was $6.91\times10^{-12}$.
[Frozen timestep control](athena/vortex_refinement_64_timestep.json)

On the common 8³ grid, halving CFL changed the pressure and
magnetic-vector L1 values by 0.000273 and 0.000496, respectively.
The matched-time 32³ to 64³ differences on that grid were
0.02330 and 0.08547. The measured spatial difference in the magnetic
field was 172 times the change from halving the timestep.
[Reviewed timestep outputs and read-only comparison](../../../tests/reference/m2c_c03_initial/ct-vortex64-timestep-9043df6998/verification.json)

### Matched blast ladder with half the CFL number

The 64³ blast was repeated with two separate controls. HLLE donor-cell
reconstruction at CFL 0.0625 passed in 323 cycles. The maximum
normalized budget residual was $7.22\times10^{-14}$. Keeping
linear reconstruction and halving the CFL number to 0.03125 also
passed, in 732 cycles. Its maximum residual was
$4.74\times10^{-14}$. Both controls reproduced the original
cycle-zero table byte for byte. The smaller-CFL profile retains the
original reconstruction order.
[Donor-cell control](../../../tests/reference/m2c_c03_initial/ct-blast64-calibration-f46ddabbdf/donor/verification.json) ·
[Linear half-CFL control](../../../tests/reference/m2c_c03_initial/ct-blast64-calibration-f46ddabbdf/linear-half-cfl/verification.json)

All four matched linear HLLE grids reached $t=0.02$ with the
same CFL number of 0.03125. Their minimum endpoint pressures were
0.84623, 0.80586, 0.76137 and 0.78856. The coarser native REANA
runs and their separate workspace reviews retained the original
cycle-zero tables. The finest passing control was reused. A
read-only reduction of the verified outputs measured pressure
and magnetic-vector differences on each pair's coarser grid.

| Grid pair | Pressure L1 | Magnetic vector L1 |
| --- | ---: | ---: |
| 8³ and 16³ | 0.80122 | 0.11124 |
| 16³ and 32³ | 0.24461 | 0.07552 |
| 32³ and 64³ | 0.14912 | 0.03788 |

The 32³ to 64³ differences on the common 8³ grid were 0.10112 in
pressure and 0.01497 in magnetic field. The independent blast
reference ladder passes the budget and pressure checks. These
differences quantify resolution sensitivity for the later moving
Voronoi comparison.
[Matched blast evidence and figure sources](../../../tests/reference/m2c_c03_initial/ct-blast-conservative-db7f8bffba/verification.json)

![Blast pressure and vortex magnetic energy from the 32³ and 64³ Cartesian references, with their differences on the same grid](../../../tests/reference/m2c_c03_initial/ct-blast-conservative-db7f8bffba/reference-midplanes.png)

## Projecting a moving endpoint onto the comparison grid

The remap independently rebuilds each periodic cell from its generator
coordinates. It clips its exact rational polygons against each intersected
Cartesian box in the lifted chart, then folds the box indices into the
unit cube. The source overlap volumes must sum exactly to that source
cell's volume, and each target cell must receive exactly its Cartesian
volume. The rebuilt source volumes are also checked against the native
records. A certified Cartesian product uses the exact midpoint
intervals on each axis. Their tensor-product overlaps give the same
source-to-target volumes as polygon clipping, including across periodic
seams and at nonuniform generator spacings. Other catalogs use the
independent Voronoi polygons.

A source material integral $Q_i$ contributes
$Q_i |V_i\cap G_j|/|V_i|$ to target $G_j$. Pressure, magnetic field and
magnetic energy use the overlap volume to average the original measured
fields separately. This preserves the integrated mass, momentum and
energy while providing explicitly defined Cartesian diagnostic fields.
The native divergence diagnostics remain tied to their own mesh operators.
[Conservative projection](voronoi_cartesian_remap.py) ·
[Exact and measured controls](test_voronoi_cartesian_remap.py)

All four remap controls passed on REANA. The measured control projected
512 cells from the independently reviewed first moving Alfvén step
onto an 8³ Cartesian grid. It verified exact coverage on both meshes.
Mass and total energy matched at the stored precision, and the maximum
normalized momentum residual was $9.44\times10^{-20}$. The other cases
covered an analytic oblique cell, a wrapped grid and rejection of an
inconsistent source volume.
[REANA results and measured remap](../../../tests/reference/m2c_c03_initial/voronoi-remap-f39e85f523/verification.json)

A paired one-core Newton replay checked the six original $8^3$ blast
and vortex endpoints for fixed, rigid and separable motion. Each case
ran two polygon reductions and two product reductions. The projected
binary64 arrays matched each other and the original archived arrays
byte for byte. The conservation and exact coverage reports also matched
between the two reductions. Median remap time fell from 4.07–15.15
seconds to 0.054–0.155 seconds across the six cases, a 73–99× speedup
for this reduction. Three additional controls passed for a nonuniform
wrapped product, a rigid translation and a volume mismatch.
[Matched timings, sources and control outputs](../../../tests/reference/m2c_c03_initial/ct-endpoint-accuracy-controls-20261206/verification.json)

## Measuring common-grid errors

The common-grid reader accepts a covered remap and at least three
consecutive dyadic Cartesian CT levels at the selected time. The
default resolutions are the remap grid size, twice that size and four
times that size. The optional `ct_levels` list supplies a finer sequence
without changing the remap grid. The reader averages each CT mesh onto
that same grid, measures differences between adjacent CT resolutions
and uses the finest restricted reference for the candidate comparison. Preserve the native magnetic energy through the averages
when subtracting it from total energy to recover gas energy. The
spectrum instead measures the resolved magnetic cell means. The reader
records native staggered CT divergence on each original mesh and also
measures central inversion of the blast, with odd momentum and even
magnetic field.
[Common-grid reader](review_c03_fields.py) · [Reader controls](test_c03_fields.py)

The three independent REANA controls passed. They cover unresolved
magnetic energy, swapped endpoint provenance and the central inversion
of the blast. The original symmetry control had nonzero uniform
transverse momentum. Its failure is retained, and the corrected fixture
sets those components to zero before checking the intended symmetry.
[Passing checks and original failed fixture](../../../tests/reference/m2c_c03_initial/common-grid-d9508030f4/verification.json)

The reader checks the compressed table hash before streaming the rows.
On Newton, all four reader controls passed. The retained $128^3$ vortex
endpoint reproduced its native diagnostics and the published $8^3$ and
$16^3$ summaries exactly. The replay took 35 seconds and used 490 MiB
peak resident memory.
[Streaming replay and exact source identities](../../../tests/reference/m2c_c03_initial/ct-streaming-reader-20261205/verification.json)

### Reference uncertainty on a fixed comparison grid

The verified 16³, 32³ and 64³ Athena++ endpoints were all restricted to
the same 16³ Cartesian cells before taking volume-weighted differences.
The values are absolute L1 differences in the benchmark's code units.

| CT levels | Blast pressure | Blast magnetic vector | Vortex pressure | Vortex magnetic vector |
|---|---:|---:|---:|---:|
| 16³ and 32³ | 0.24461 | 0.07552 | 0.02941 | 0.13603 |
| 32³ and 64³ | 0.12978 | 0.02902 | 0.02913 | 0.11133 |

On this grid, halving the CFL number of the 64³ vortex changed pressure
by 0.000455 and the magnetic vector by 0.000858. The vortex pressure
difference between spatial refinements decreased by less than 1%.
A finer CT grid is needed to characterize its resolution sensitivity
before freezing the moving-mesh tolerances.

On Newton, the original CT binaries reproduced both 64³ cycle-zero
tables byte for byte. The independent initialization reader checked all
262,144 cells in each table. Slurm job 556 stages the same 64³ blast at
half the published passing CFL number. Job 557 stages the 128³ vortex
at the same CFL number and reconstruction as the spatial ladder.
Each has its own cycle-zero, evolution and independent endpoint checks.
[Measured differences, original table identities and allocation receipts](../../../tests/reference/m2c_c03_initial/ct-reference-uncertainty-newton-20261205/verification.json) · [Registered reference extension](athena/reference_uncertainty_extension.json)

Reducers 563 and 564 follow the original reference jobs 556 and 557
independently. They bind each endpoint to its original configuration,
cycle-zero table and independent review, then restrict each pair to
the same $8^3$ and $16^3$ comparison cells. They report the absolute
L1 differences and the resolved magnetic spectra. A replay of the
archived 32³ to 64³ blast and half-CFL 64³ vortex pairs reproduced
every published L1 difference on both grids. The preflight also
rejected a changed native case digest.
[Reducer preflights and scheduler receipts](../../../tests/reference/m2c_c03_initial/ct-reference-uncertainty-reducers-20261205/verification.json)

Both original Newton reference jobs stopped before evolution because
NumPy was unavailable on the compute node. A preflight using Newton's
system NumPy also exposed a missing FlexiBLAS library there. Compute-node
preflight 569 passed with the pinned NumPy 1.23.5 wheel and its bundled
OpenBLAS. Jobs 574 and 575 run the original blast and vortex inputs,
with reducers 576 and 577 gated on their corresponding results.
[Original failures, runtime identity and replacement allocations](../../../tests/reference/m2c_c03_initial/ct-numpy-wheel-recovery-newton-20261205/verification.json)

The half-CFL blast reference, job 574, reached `t=0.02` in 1,464
cycles. Its comparison with the 732-cycle reference completed under
job 576. On common `16³` cells, the absolute L1 changes were
`3.90e-5` for density, `8.16e-4` for pressure and `2.75e-4`
for the magnetic vector. The independently recovered maximum
normalized material drift of the half-CFL run was `6.79e-14`.
[Endpoint diagnostics and common-grid comparison](../../../tests/reference/m2c_c03_initial/ct-blast64-half-cfl-wheel-20261205/verification.json)

The $128^3$ vortex reference, job 575, reached `t=1` in 1,467
cycles. Its comparison with the $64^3$ reference at the same CFL
number completed under job 577. The maximum normalized material drift
of the $128^3$ run was $2.32\times10^{-11}$. The absolute L1 changes
on the two common grids were:

| Comparison grid | Density | Pressure | Magnetic vector |
| --- | ---: | ---: | ---: |
| $8^3$ | 0.00890 | 0.01063 | 0.03408 |
| $16^3$ | 0.01192 | 0.01398 | 0.05302 |

[Endpoint diagnostics, spectra and common-grid comparison](../../../tests/reference/m2c_c03_initial/ct-vortex128-spatial-wheel-20261205/verification.json)

### Finer spatial reference for the blast

The registered $128^3$ blast uses the same Athena++ binary, HLLE solver,
linear reconstruction and CFL number of 0.015625 as the reviewed
$64^3$ reference from job 574. The Cartesian driver checks its own
cycle-zero cells and the target-time evolution. Compare both reference
solutions on the same $8^3$ and $16^3$ cells to estimate spatial
uncertainty independently of the measured $64^3$ timestep sensitivity.
[Registered 128³ blast comparison](athena/blast_spatial_refinement_128.json)

The comparison preflight bound the original source, executable, input
deck and $64^3$ reference. Job 700 reached $t=0.02$ in 3,098 cycles.
The cycle-zero and endpoint pressure checks passed. The endpoint energy
increased by $8.03\times10^{-8}$ relative to the initial integral,
above the registered $10^{-10}$ limit. The budget failure prevented
the spatial comparison in job 701.
[Native allocation and comparison preflight](../../../tests/reference/m2c_c03_initial/ct-blast128-spatial-release-20261206/verification.json)

A passive audit counted active-cell changes made by the Athena++
conserved-to-primitive floors. The $16^3$ control reproduced both
native tables and the full time and timestep history byte for byte.
In the $128^3$ diagnostics at CFL 0.015625 and 0.0078125, the first
pressure floors occurred in the corrector at zero-based cycles 62 and
127. The sum of the corrector's cell-energy increases, weighted by
$128^{-3}$, explained the measured prefix energy drift at each CFL
to within $2.2\times10^{-14}$ of the initial energy.
[Audited endpoint, original failure and prefix measurements](../../../tests/reference/m2c_c03_initial/ct-blast128-spatial-release-20261206/floor-attribution.json) · [Pinned Athena++ pressure-floor implementation](https://github.com/PrincetonUniversity/athena/blob/209a9258ee158d1965557f1a5c4193101b704dd9/src/eos/adiabatic_mhd.cpp#L58-L76)

Jobs 786 and 787 test two separate changes at the original CFL and
the same prefix end time. Job 786 keeps linear reconstruction and
uses SSPRK2. Job 787 keeps VL2 and uses donor-cell reconstruction.
The donor-cell control reached the common time in 368 cycles with
zero active-cell floor events and a maximum normalized material
drift of $2.10\times10^{-13}$. This passed both prefix checks.
The original linear prefix recorded 752 corrector corrections. Their
integrated energy differs from the original full run's energy gain
by $1.76\times10^{-13}$ of the initial energy.

Admission job 789 released a separately registered $64^3$ and $128^3$
donor-cell pair on the original Athena++ executable and CFL number.
Jobs 791 and 792 use identical input decks and evolve to $t=0.02$.
Comparison job 793 requires both complete endpoint reviews before
reducing the spatial differences onto common $8^3$ and $16^3$ cells.
[Passing prefix and matched full-reference release](../../../tests/reference/m2c_c03_initial/ct-blast128-spatial-release-20261206/donor-prefix-release.json)

The $64^3$ donor-cell run reached $t=0.02$ in 1,290 cycles and
passed its independent endpoint review. Its maximum normalized material
drift was $6.02\times10^{-14}$. The closed half-CFL linear control
recorded 976 corrector floor events. The linear SSPRK2 control recorded
848 predictor and 748 corrector floor events. Both linear controls
failed the same budget limit at the common prefix end time.
[Complete linear controls and coarse donor endpoint](../../../tests/reference/m2c_c03_initial/ct-blast128-spatial-release-20261206/donor64-and-prefix-controls.json)

Independent job 809 compared the two passing $64^3$ blast endpoints at
the same CFL and with identical cycle-zero tables. The only input-deck
change was the reconstruction order. On the common $16^3$ grid the
volume-averaged absolute differences were 0.01277 in density, 0.32281
in gas pressure and 0.07980 in the magnetic vector norm. The pressure
and field differences were 396 and 290 times their respective values
in the linear timestep comparison. Use the matched donor-cell pair to
measure spatial uncertainty and retain this measurement of
reconstruction sensitivity when setting benchmark tolerances.
[Reconstruction-order comparison and original endpoint identities](../../../tests/reference/m2c_c03_initial/ct-blast128-spatial-release-20261206/reconstruction-sensitivity.json)

The $128^3$ donor run reached $t=0.02$ in 2,744 cycles and passed the
independent endpoint review. Its minimum pressure was 0.8235 and its
maximum normalized material drift was $7.16\times10^{-13}$ against the
$10^{-10}$ limit. Job 793 compared the matched donor endpoints on the
common $16^3$ grid. The volume-averaged absolute differences were
0.00614 in density, 0.14759 in gas pressure and 0.03945 in the magnetic
vector norm.
[Matched donor endpoints and spatial comparison](../../../tests/reference/m2c_c03_initial/ct-blast-donor-spatial-20261206/verification.json)

Job 848 reproduced the comparison statistics and exported the central
slabs. The right column subtracts the $64^3$ result from the $128^3$
result after restriction to the same $16^3$ comparison cells. Job 846
halved the CFL number on the $64^3$ donor case, reproduced the original
cycle-zero table byte for byte and reached $t=0.02$ in 2,579 cycles. Its
maximum normalized material drift was $5.63\times10^{-14}$.
[Slab arrays](../../../tests/reference/m2c_c03_initial/ct-blast-donor-spatial-20261206/slabs.json) ·
[Renderer](../../../tests/reference/m2c_c03_initial/ct-blast-donor-spatial-20261206/render.py)

![Density, gas pressure and total energy in the 64³ and 128³ Athena++ donor-cell blast, with signed common-grid differences](../../../docs/images/c03_ct_donor_spatial_20261206/ct-blast-donor-midplane.png)

Independent comparison 847 measured the half-CFL differences on the
common $16^3$ cells. The volume-averaged absolute differences were
$1.45\times10^{-5}$ in density, 0.001700 in gas pressure and 0.0002694
in the magnetic vector norm. The corresponding spatial differences
were 424, 87 and 146 times as large for these matched donor-cell runs.
[Completed timestep pair and spatial comparison](../../../tests/reference/m2c_c03_initial/ct-blast-donor-timestep-20261206/verification.json)

### Three matched donor-cell blast resolutions

The first $32^3$ run, job 859, wrote its cycle-zero table and stopped
when the independent reader rejected the resolution. That reader
previously accepted only $64^3$ and $128^3$. With the resolution list
extended, job 862 reproduced the original $32^3$ table byte for byte
and reached $t=0.02$ in 597 cycles. Its minimum pressure was 0.7873 and
its maximum normalized material drift was $6.88\times10^{-15}$. Job 863
reduced all three reference endpoints and exactly reproduced the
previous finest-pair statistics.

The absolute L1 changes on the common $16^3$ cells were:

| Reference levels | Density | Gas pressure | Magnetic vector | Total energy density |
| --- | ---: | ---: | ---: | ---: |
| 32³ to 64³ | 0.008265 | 0.19030 | 0.05445 | 0.35027 |
| 64³ to 128³ | 0.006136 | 0.14759 | 0.03945 | 0.34819 |

Pressure and magnetic differences fell by 22% and 28%, respectively.
The change in total energy density fell by only 0.6%. This three-level
ladder provides the matched blast reference inputs for the common-grid
reader. The total-energy difference still requires its own reference
allowance when setting the moving-mesh tolerance.
[Registered reference](../../../tests/reference/m2c_c03_initial/ct-blast-donor-ladder-20261206/registration.json) ·
[Common-grid and symmetry measurements](../../../tests/reference/m2c_c03_initial/ct-blast-donor-ladder-20261206/comparison.json) ·
[Native and reviewer receipts](../../../tests/reference/m2c_c03_initial/ct-blast-donor-ladder-20261206/verification.json)

The independent energy audit reproduced all four native datasets with
$E=p/(\gamma-1)+|\boldsymbol m|^2/(2\rho)+|\boldsymbol B|^2/2$ to within
$1.42\times10^{-14}$ in code units. It restricted the three component
energies separately. Across the two spatial differences on the common
$16^3$ grid, the sum of their L1 differences fell from 0.76958 to
0.58048. The total-energy L1 difference rose from 45.5% to 60.0%
of that sum, showing less cancellation between component changes.
The half-CFL total-energy change was 0.001383 on this grid.
[Energy partition and immutable comparison receipts](../../../tests/reference/m2c_c03_initial/ct-blast-energy-uncertainty-20261206/energy-audit.json)

### Three matched vortex reference resolutions

Job 948 reduced the original $32^3$, $64^3$ and $128^3$ Athena++ vortex
endpoints at $t=1$ onto the same $8^3$ and $16^3$ comparison cells. The
three runs used the same compiled CT reference, HLLD fluxes, linear
reconstruction and CFL number 0.25. The separate $64^3$ timestep control
used CFL 0.125 and reproduced the original cycle-zero table byte for byte.
The new reduction reproduced every previously published $64^3$ to $128^3$
mean absolute difference on both common grids.

On the common $16^3$ grid the absolute $L_1$ differences were:

| Comparison | Density | Gas pressure | Magnetic vector | Total energy density |
| --- | ---: | ---: | ---: | ---: |
| 32³ to 64³ | 0.025509 | 0.029134 | 0.111334 | 0.032646 |
| 64³ to 128³ | 0.011920 | 0.013983 | 0.053016 | 0.017270 |
| 64³, halved CFL | 0.000338 | 0.000455 | 0.000858 | 0.000771 |

The change from halving the timestep was 1.6% to 4.5% of the finest
spatial difference across these four quantities. The figure averages
the two common-grid layers adjacent to $z=1/2$. These measurements
supply the reference uncertainty study for freezing the vortex
tolerances before the moving-mesh campaign.

![Magnetic energy density and consecutive refinement differences for three constrained-transport vortex references on the common 16³ grid](../../../docs/images/c03_ct_vortex_common_grid_20261206/ct-vortex-common-grid.png)

[Common-grid differences, slabs and native source pins](../../../tests/reference/m2c_c03_initial/ct-vortex-common-grid-ladder-20261206/verification.json) · [Measured allocation](../../../tests/reference/m2c_c03_initial/ct-vortex-common-grid-ladder-20261206/receipt.json) · [Renderer](../../../tests/reference/m2c_c03_initial/ct-vortex-common-grid-ladder-20261206/render.py)

### Central slab comparisons

The common-grid reader accepts `--midplanes` to include density, gas
pressure and total energy density for the blast, or magnetic energy
density for the vortex. It averages both layers adjacent to $z=1/2$
after conservative restriction to the comparison cells. For the
$16^3$ grid this gives the slab $7/16\le z\le9/16$. The plotted
magnetic energy is the average of native magnetic energies. Rows
increase along $y$ and columns along $x$.

All five controls passed on Newton. The four original Athena++ tables
reproduced the registered common-grid statistics and field differences
exactly. The blast compares the two $64^3$ time step sizes, and the
vortex compares $64^3$ and $128^3$ at the same CFL. Each row uses a
common field scale for the two runs and a zero-centred scale for the
signed difference.

![Magnetic energy density in the 64³ and 128³ Athena++ vortex and their signed difference](../../../docs/images/c03_ct_midplanes_20261205/ct-vortex-midplane.png)

[Blast density, pressure and energy panels](../../../docs/images/c03_ct_midplanes_20261205/ct-blast-midplane.png) · [Measured arrays, source identities and tests](../../../tests/reference/m2c_c03_initial/ct-midplanes-20261205/verification.json)

C03 physical release follows C02 and B01. It requires a pinned
independent constrained-transport reference with matched initial data,
a refinement uncertainty study and frozen tolerances before the
evolutions. Relevant outputs include the blast's midplane density,
pressure and energy maps and the vortex's midplane magnetic energy,
volume spectra and cleaning diagnostics.
[C03 roadmap gates](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies)

### Registered endpoint accuracy on the common grid

The opt-in `--reference-accuracy` mode selects the named $64^3$
Voronoi endpoint and the original $32^3$, $64^3$ and $128^3$ CT
endpoints at the fixture time. It checks the exact CT cycles and table
digests, the conservative remap and the measured CT refinement
differences. The comparison grid is $16^3$ for both fixtures.
[Reference identities and measured allowances](reference_accuracy_v1.json)

For each field, use the sum of the $64^3$ to $128^3$ spatial difference
and the $64^3$ half-CFL difference on that grid. The Voronoi-to-$128^3$
difference must be at most that allowance. This measures agreement at
the accuracy of the matched CT pair. It is an empirical resolution
comparison. Magnetic spectra use the L1 difference of the energy in
every resolved shell, including the mean mode. The blast inversion
test uses the CT $128^3$ inversion residual plus one field allowance,
with odd momentum and even magnetic field under central inversion.

| Fixture | Density L1 | Pressure L1 | Magnetic vector L1 | Total-energy L1 | Magnetic spectrum L1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Blast | 0.006151 | 0.14929 | 0.03971 | 0.34957 | 0.02469 |
| Vortex | 0.01226 | 0.01444 | 0.05387 | 0.01804 | 0.003334 |

The tabulated values are rounded for display. The reviewer evaluates
the full binary64 limits recorded by the reference measurements.
The original measurement mode is also available for smaller grids
and cycle zero. A threshold failure writes the measured decision
and exits nonzero. Candidate positivity, conservation, divergence,
GCL and boost still require their own physical evidence. C02 and B01
remain the release prerequisites for the long C03 evolutions.
[Accuracy reducer](review_c03_accuracy.py) · [Retained C03 release dependencies](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies)

All nine common-grid controls passed in separate one-CPU Slurm
allocations. They tested the exact registered table bindings, an
inclusive field limit, separate spectrum and inversion checks, and
the opt-in route through the common-grid reader.
[Individual control results and original logs](../../../tests/reference/m2c_c03_initial/ct-endpoint-accuracy-controls-20261206/verification.json)

### Short native evolution controls

The Cartesian driver advances either named fixture on a fixed mesh or a
rigidly translating mesh with generator velocity $(1/2,-1/4,1/8)$.
Both use the same lab-frame initial material state and the solver's
default coupled operators. Each certified Heun step takes the smallest
of the old-stage CFL limit, the remaining interval and the requested
end time divided by the cap count.

The original three-argument invocation writes the initial state. The
`evolve` form writes predictor and corrector diagnostics followed by
the accepted endpoint and both oriented incidences of every shared face.
The endpoint records cell least-squares, arithmetic-mean-face and
limited-face divergence separately.

```sh
cargo build --locked --release -p mhd-vector-pot --example m2c-c03-initial
driver=target/release/examples/m2c-c03-initial
"$driver" periodic-orszag-tang-v1 8 2 > initial.txt
"$driver" evolve periodic-orszag-tang-v1 8 2 rigid 0.001953125 4 > trace.txt
sed -n '/^C03_SNAPSHOT /,$p' trace.txt > endpoint.txt
PYTHONPATH=benchmarks/m2/alfven:scripts python3 benchmarks/m2/c03/voronoi_cartesian_remap.py \
  endpoint.txt initial.txt 8 8 remap
```

On Newton, both fixtures completed four steps in each motion mode at
8³ with two threads. The blast reached $1/8192$ and the vortex reached
$1/512$. All stage densities and pressures stayed positive. The largest
normalized conservation residual was $2.31\times10^{-15}$ and the
observed GCL residual was zero. The initial bytes matched the previous
driver for both fixtures. The independent remap reconstructed all four
endpoints with exact overlap coverage and a maximum normalized
conservation residual of $2.32\times10^{-18}$. Full-duration evolution
and reference-accuracy evaluation remain gated by C02 and B01.
[Commands, data and independent checks](../../../tests/reference/m2c_c03_initial/native-cartesian-pilot-0d7626a/verification.json)

### Checkpointed native evolutions

A segment advances at most the requested number of accepted steps.
The checkpoint binds the fixture, grid resolution, prescribed motion,
final time, timestep cap and audit mode. It stores the accepted step
ordinal and the exact simulation state. A resumed trace continues the
same clock and only the terminal segment writes the endpoint snapshot.

```sh
"$driver" periodic-orszag-tang-v1 8 2 > initial.txt
"$driver" segment periodic-orszag-tang-v1 8 2 separable 0.001953125 4 1 part1.bin \
  > part1.txt 2> part1.log
"$driver" resume periodic-orszag-tang-v1 8 2 separable 0.001953125 4 4 part1.bin final.bin \
  > part2.txt 2> part2.log
PYTHONPATH=benchmarks/m2/alfven:scripts python3 -B benchmarks/m2/c03/stitch_segments.py \
  case.json trace.txt --initial initial.txt \
  part1.txt part1.log part1.bin part2.txt part2.log final.bin > trace-proof.json
```

The case JSON supplies `fixture`, `n`, the initial `threads`, `motion`,
`end`, `cap_count`, `audit` and the executable's `program_sha256`.
Supply each successful segment as its native stdout, stderr and
checkpoint, in order from initialization. The stitcher checks the
checkpoint seals, executable, case, parent digests, Heun clocks and
terminal snapshot inventory. It publishes the original trace bytes
for the endpoint readers and reports the digest of each incoming
trace and the combined output.

Use `audit-segment` and `audit-resume` to retain the per-stage face
audit. Each segment reports its step range, final time, checkpoint
digest and parent digest on stderr. It publishes the sealed checkpoint
after flushing the trace and preserves an existing destination.

The Newton release build with the large-geometry feature passed
formatting and strict Clippy. All 12 short controls reproduced their
uninterrupted traces and terminal checkpoints. They covered both
fixtures, all three prescribed motion modes and both output modes,
starting on two threads and resuming on one. Eight traces also matched
the archived controls. Ten invalid or conflicting requests were
rejected before emitting a trace. The full-duration C03 benchmarks
still depend on C02 and B01.
[Build, checkpoint identities and test results](../../../tests/reference/m2c_c03_initial/segmented-cartesian-restart-20261205/verification.json)

All 12 checked assemblies on Newton matched the uninterrupted traces
byte for byte. Ten rejection controls covered missing and reordered
segments, incorrect parents, damaged checkpoints, a wrong case or
executable, a changed stage clock, an unclosed snapshot and an
existing destination.
[Checked assembly controls](../../../tests/reference/m2c_c03_initial/checked-segment-stitch-20261205/verification.json)

With `--initial`, the stitcher verifies the initial cell integrals against
analytic box averages. It checks every predictor and corrector against the
registered positivity, normalized conservation, mean field, geometric
conservation and projection limits. The terminal checks independently sum
the cell integrals, volumes and magnetic field. The report also tabulates
the volume-weighted RMS of the three named divergence columns from the
native endpoint.

Newton jobs 1091 and 1092 each passed all 12 short blast and vortex
controls, covering 96 Heun stages. The maximum normalized budget error
was $5.28\times10^{-15}$, mean-field error $1.18\times10^{-15}$,
geometric conservation residual $5.33\times10^{-15}$ and projection
residual $8.58\times10^{-12}$. Job 1092 verified the two-thread
rigid vortex with a separately generated one-thread initial export.
Eight deliberately altered traces were rejected before publication.
C02 and B01 remain the prerequisites for full-duration C03 runs.
[Physical trace measurements and rejection receipts](../../../tests/reference/m2c_c03_initial/stage-budget-stitch-20261206/verification.json)

### Face exchange on a deforming product mesh

The `separable` profile freezes each axial generator speed to
$w_k(x_k^0)=a_k(1/4-|x_k^0-1/2|)$, with
$a=(1/4,-3/16,1/8)$ and $x^0$ the initial wrapped position.
The lift $x_k^0+t\,w_k$ preserves the cyclic order of the planes for
the registered fixture durations. Voronoi face positions follow from
the adjacent plane midpoints, so an independent Cartesian product
calculation gives the time-dependent volumes, areas and centroid
offsets.

The `audit` invocation adds eight-channel face exchanges and per-cell
records for both Heun stages. The reviewer applies each exchange with
opposite signs at its two owners. The five material components recover
the predictor and corrector cell integrals. The last three recover the
volume-integrated induction target used by the projection. The evolved
curl field is retained separately and supplies the next step's old
magnetic integral.

```sh
"$driver" audit periodic-orszag-tang-v1 8 2 separable 0.001953125 4 > audit.txt
PYTHONPATH=benchmarks/m2/alfven:scripts python3 benchmarks/m2/c03/review_c03_face_audit.py \
  initial.txt audit.txt audited-endpoint.txt > face-audit-review.json
```

Both Newton controls covered four accepted steps at 8³. The vortex
changed cell volumes by up to 0.110%, and the blast by up to 0.00687%.
Each audit reconstructed 12,288 shared exchanges. The largest normalized
induction-target residual was $2.14\times10^{-35}$ and the largest
geometric conservation residual was $5.33\times10^{-15}$. The gas
integrals matched at stored precision. The remaps closed both meshes'
overlap volumes exactly. The audit and ordinary evolutions produced the
same endpoints, and the one- and two-thread audit bodies matched byte
for byte. The reviewer rejected independently changed mass and induction
exchanges and a duplicated face. Full-duration physical agreement and
topology-changing motion still require their registered evidence.
[Raw traces and independent checks](../../../tests/reference/m2c_c03_initial/native-separable-audit-7555cbd/verification.json)

### State-dependent mesh motion

The opt-in `midpoint-predicted-frozen-path-v1` implementation computes
one private Euler midpoint state with the old generator velocity. It
evaluates the centroid regularization law on the recovered midpoint
primitives, then rebuilds the old physical stage with those frozen
velocities. Each certified physical refinement uses the same affine
path. The caller reviews the physical ledgers before the finest branch
replaces the accepted state.
[Midpoint equations](../../../docs/galaxy/MIDPOINT_FROZEN_MESH_MOTION_SPEC.md#2-private-midpoint-prediction-and-immutable-path) ·
[Independent source review](../../../docs/galaxy/MIDPOINT_FROZEN_MOTION_DESIGN_REVIEW.md)

Formatting, strict Clippy, release build and test discovery passed on
REANA. Three new controls checked the centroid law and its joint boost,
pressure-driven changes in midpoint velocity on the private cloud,
and rollback after observing a physical step. Three further controls
passed for stationary output words, exact restart and the existing
certified event trial. State-dependent convergence, actual topology
coverage and the full physical benchmarks still require their registered evidence.
[Build and six independent REANA controls](../../../tests/reference/m2c_oblique_wave/c02-midpoint-90662cbb37/verification.json)

The acceptance-path control starts 27 periodic generators on a
nonuniform Cartesian product with uniform density, pressure and nonzero
three-component magnetic field. The independent slab reference places
each face halfway between its two generators and evaluates the motion
law from those widths and centroid offsets. Over a macro interval of
`1/256`, require the committed generator positions, cell volumes and
primitive values to agree with the reference within `1e-10` in code
units. The three dyadic branches must cover the whole interval and the
accepted state must reproduce the reviewed finest checkpoint.

The REANA control passed with exact endpoint position and volume words
for this fixture. The largest primitive-state error was
$6.44\times10^{-15}$. The three branches completed 256, 512 and 1,024
physical steps and the reviewed finest checkpoint was committed.

The joint refinement trial can share its immutable geometry, geometric
rates and reconstruction operators where the branches reach the same
exact tick on the same path. Each branch still advances its own fluid
and field state with its own face exchanges. The regression checks
one geometry per endpoint on a nested 256/512/1,024-step plan, then
replays the middle branch independently and compares every face
exchange and checkpoint word. It passed on REANA with 1,024 endpoint
geometries across 1,792 physical steps. The weighted-contact, stationary,
restart and physical-observer rollback controls passed on the same
source.
[Actual slab commit and five geometry-sharing controls](../../../tests/reference/m2c_oblique_wave/c02-midpoint-slab-and-epoch-sharing-20261203/verification.json)

The two matched slab controls took 188.57 and 112.85 native seconds on
REANA, a 40.2% reduction with shared geometry. Both printed identical
endpoint errors and branch counts. This comparison measures the joint
refinement trial on the 27-cell fixture.
[Exact before-and-after timing receipts](../../../tests/reference/m2c_oblique_wave/c02-midpoint-slab-timing-20261203/verification.json)
