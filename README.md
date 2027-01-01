# OpenMHD-RS

**Vector-potential magnetohydrodynamics on Voronoi meshes, in Rust.**

[Development status](docs/DEVELOPMENT_STATUS.md) · [Architecture](docs/architecture/README.md) · [Roadmap](docs/ROADMAP.md) · [Methods paper](paper/final/main.pdf)

**31 December 2026.** The [MPI cosmology experiment](benchmarks/cosmology/formation-history/magnetic/README.md)
now evolves a magnetic field with moving gas, dark matter, live stellar
sources, winds and one black hole. Short-range particle gravity uses
individual timesteps. The gas and field advance together. This experiment
uses the carried field in `galaxy-sim`. The `mhd-vector-pot` tests below
have separate validation criteria.

**26 December 2026.** All twelve [full-period Alfvén wave families](benchmarks/m2/deforming-ladder/c4/README.md)
meet their registered limits on fixed, rigidly moving and prescribed deforming 3D meshes.
At 64³ the field errors are 0.170–1.958%. The paired divergence checks pass. The older
raw rule fails in eight families. The [method limits](docs/CORE_SOLVER_LIMITS.md#changes-up-to-26-december-2026)
include gauge convergence, stronger collapse and replicated magnetic state.
The galaxy, expanding gas and dust results in this December 26 report used a separate solver without magnetic fields.
The [stellar source experiment](docs/galaxy/COSMIC_STARS.md) adds cooling and star formation to
serial and MPI expanding boxes. [Kinetic feedback](docs/galaxy/KINETIC_WINDS.md)
uses a share of the same supernova budget in isolated galaxies and in that box.
The [500 Myr disc comparison](benchmarks/galaxy/stellar-winds/README.md)
shows the bar and spiral arms in mock Hubble colours and measures gas
moving away from and back toward the disc. See the [synthetic photometry
and transfer checks](benchmarks/galaxy/stellar-winds/README.md#from-stellar-spectra-to-camera-images)
and [25 short expanding-box controls with one black hole](benchmarks/cosmology/k08/README.md).
The [manuscript](paper/final/main.pdf) distinguishes these experiments
from the nonradiative cosmological volumes.

The [M5 scientific release](docs/M5_RELEASE.md) archives the core evidence.
The subsequent [ideal-MHD shearing box](benchmarks/discs/magnetic-shear/README.md)
passes the horizontal boundary tests on regular moving Voronoi lattices in
2.5D and 3D. A magnetic pattern crossing the radial edge has 0.32% error at 64².
The first tests use periodic vertical boundaries. With [self-gravity and cooling](benchmarks/discs/magnetic-disc/README.md)
the linear magnetorotational instability grows at 0.7480 Ω against the
analytic 0.75 Ω at 32 cells per wavelength. The [first completed nonlinear comparison](benchmarks/discs/magnetic-disc/SATURATION.md)
missed both grid limits and both fine-grid energy limits. In a repeat
of the worst case, [correcting the heat sum](benchmarks/discs/magnetic-disc/RECOVERY.md)
reduced the maximum energy residual by a factor of 65. Every cell
was unchanged at both checkpoints. Three changes to the magnetic
update each failed a time-stability check. The periodic reference
keeps the original transport method. **MRI saturation remains open.**

The [stratified magnetic disc](benchmarks/discs/stratified-magnetic/README.md)
has a stellar tide, self-gravity in a vacuum and reflecting vertical-field
walls. All 17 equilibrium, linear MRI and short cooling tests pass.
The [eight additional runs](benchmarks/discs/stratified-magnetic/README.md#three-dimensional-magnetic-refinement)
resolve a discrepancy on the coarse grids. At 96 and 144 planes the
transverse energy agrees within 2.65% for a short disturbance. This
model has no dust or vertical outflow.

The [adiabatic sheet](benchmarks/discs/sheet-instability/RESULTS.md)
passes the linear growth and leading-wave checks. [Explicit transport](benchmarks/discs/sheet-transport/RESULTS.md)
accounts for seam work and heat. The separate nonmagnetic solver passes
[joint gas and dust gravity](benchmarks/discs/joint-gravity/RESULTS.md),
[prescribed vertical support](benchmarks/discs/dust-support/RESULTS.md)
and [two self-gravitating profile checks](benchmarks/discs/joint-vertical/RESULTS.md).
Nonlinear saturation and turbulent settling remain open.

The [roadmap](docs/ROADMAP.md) records 136 of 150 items checked, including
all 92 core and release decisions. The [galaxy formation milestone](https://github.com/arm2arm/openmhd-rs-/milestone/2)
includes a UV reionization history and tabulated gas cooling.
[Matched radiation runs](benchmarks/cosmology/ultraviolet/README.md)
use a public synthetic history. [Tabulated cooling](benchmarks/cosmology/cooling-tables/README.md)
and direct primordial rates are separate options. Physical reionization and
enriched galaxy formation remain open. The [knowledge graph](docs/KNOWLEDGE_GRAPH.md) links the methods
to their citations and records the development history.

## Implementation

An independent implementation of the ideal-MHD method described by
[Springel, Mayer & Pakmor (2026)](https://arxiv.org/abs/2609.35989),
with conservative gas dynamics and a magnetic field reconstructed from a
cell-centred vector potential. The project uses Rust 2024 and `f64`, with
Rayon thread teams and MPI spatial ownership for geometry, 3D field
operators, 2.5D evolution and direct gravity. Both the [synchronized 3D pilot](benchmarks/m4/drift-steps/slurm/README.md)
and [moving cells with individual clocks](benchmarks/m4/moving-bins/RESULTS.md#mpi-and-work)
distribute face solves. The [owner-based moving solver](benchmarks/m4/moving-bins/owners/README.md)
also partitions active work and rollback data. In the 8³ Lloyd shear,
the [first-ring option](benchmarks/m4/moving-bins/owners/scaling/compact/FIRST_RING_KEYS.md) reduced storage for periodic
stencil indices and images by 80.7% on eight ranks. Serial, eight and
96 ranks produced identical checkpoints on the cluster. With
[distributed restart](benchmarks/m3/restart/README.md), 96 ranks
resumed a checkpoint written on eight ranks and finished the same
case in 26.09 s, down from 125.46 s (three-run medians). The [optional geometry step](benchmarks/m3/restart/geometry/README.md)
also splits 512 cell clips and 4,061 face solves among the ranks.
The [shared operator view](benchmarks/m3/operator-faces/README.md)
saves a second copy of the face metrics during motion and reopening.
The [owner limiter](benchmarks/m3/owner-slopes/README.md) cut
quadratic drift fits by 43.9% in the 8³ eight-rank restart.
The [trajectory comparison](benchmarks/m3/trajectory-halo/README.md)
checks local periodic searches through 32³. Each rank still stores
the full accepted mesh.

[Parallel execution](docs/PARALLEL_HPC.md) · [Measured scaling](docs/M3_PARALLEL_RESULTS.md).

<details>
<summary>Earlier MPI experiments with moving cells</summary>

The [optional Lloyd update](benchmarks/m4/moving-bins/owners/scaling/compact/LLOYD_CLOSE.md)
collects final fluxes on one rank. A further [incident polygon option](benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_CLOSE.md)
keeps only the exact polygons touching each rank's cells at a mixed-window
close. [Reconstructing periodic face planes](benchmarks/m4/moving-bins/owners/scaling/compact/PLANE_REPLAY.md) reduced received data
by 6.75% on four ranks. Runtime was similar on one and two nodes.
[Owner storage](benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_PARENT.md) keeps the accepted gas on its closing ranks.
[Owner-local Lloyd reopening](benchmarks/m4/moving-bins/owners/scaling/compact/STENCIL_OPEN.md) reproduced the 4³ and 8³ trajectories
while increasing received bytes. [Reusing projection columns](benchmarks/m4/moving-bins/owners/scaling/compact/COMPACT_COLUMNS.md)
reduced that traffic by 4.72% at 4³ and 12.11% at 8³.
The timing pairs showed no consistent speedup.
[Sending magnetic rates to one writer](benchmarks/m4/moving-bins/owners/scaling/compact/WRITER_RATES.md) reduced total
receives by a further 0.75% at 4³ and 0.74% at 8³. The [owner gas option](benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_GAS_CLOSE.md) reduced temporary gas rows by 4.44% at 8³.
Total receives rose by 0.093%. [Distributing the projection](benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_MATRIX.md) saved 75% of the synchronized coefficient entries on four ranks and 87.5% on eight.
[Evaluating magnetic rows on their owners](benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_FIELD.md) reduced the number of retained field rows by 87.5% on eight ranks.
[Separate magnetic input exchanges](benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_INPUTS.md) cut total received bytes by 0.070% on the 8³ eight-rank test. All ranks still needed every vector potential sample. [The owner curl](benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_CURL.md) reduced stored face moments by 82.4% on this layout and increased received bytes by 3.13%.
[Routing the remaining face covariances](benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_TENSORS.md) at synchronization reduced total received bytes by 1.60% relative to that owner curl run.
[Grouping geometry measurements by MPI rank](benchmarks/m4/moving-bins/owners/scaling/compact/RANK_DRIFT_METRICS.md) saved a further 5.64% over 16 ticks on 8³ with eight ranks. All five comparisons matched serial.
[Storing each cell’s face list on its owner](benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_INCIDENCES.md) cut the allocation for those lists by 87.5% on eight ranks. Received traffic rose by 0.31%.
[Transport adjacency](benchmarks/m4/moving-bins/owners/scaling/compact/TRANSPORT_ADJACENCY.md) reduced the separate operator list allocation by 65.4% after fitting on the same mesh.
[Sparse operator setup](benchmarks/m4/moving-bins/owners/scaling/compact/SPARSE_SETUP.md) reduced allocation for those lists and their checks by 64.2% during fitting. Ordered surface metrics, stencil identities, velocities and synchronized restart still have global dependencies.
[Checking continuous neighbour motion](benchmarks/m4/moving-bins/owners/scaling/compact/KINETIC_SLACK.md) changed from 134.44 to 39.67 s (median proof time on the 8³ Lloyd shear with four ranks and two workers each).

</details>

**Current scientific status.** The periodic fixed/rigid 2.5D reference and
selected 3D geometry, operator and wave tests passed within their registered
scope. The [Drift recovery](tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json)
passed all six previously failed checks in a single 28-case REANA
campaign on regular fixed and rigid-rest grids. This remains an
opt-in method.

[Moving Voronoi mesh and individual timesteps](benchmarks/m4/moving-bins/RESULTS.md)
now work together on smooth periodic 3D paths. The implementation uses
fluid-driven Lloyd corrections, four dyadic time levels, conservative
face exchanges and checkpoint restart with pending flux. Time refinement
of a prescribed moving wave passed. The [wave and shock profiles](docs/images/moving-clocks-profiles.png)
show actual generator trajectories and analytical gas solutions.

[Adaptive splitting and merging](benchmarks/m4/adaptation/RESULTS.md)
now transfer gas and magnetic state on a periodic 3D mesh at common
clock boundaries. In the first split, [ten neighbours supplied one
new cell](docs/images/adaptive-remap-3d.png). A [small 3D gravity
test](benchmarks/m4/adaptation/GRAVITY.md#measurements-at-fixed-scale-factor)
now advances 64 live dark-matter particles with this adaptive gas.
It uses a shared PM clock at fixed scale factor. A [volume-integrated
gas assignment](benchmarks/m4/adaptation/volume/README.md) reduces the
[energy drift on a changing contact](benchmarks/m4/adaptation/volume/CONTACT.md)
but leaves an energy jump when cell edits mix gas. Sustained nonlinear
deformation, local mesh rebuilds and cosmological collapse with
adaptive gas and dark matter are still open.

A [three-level gravity comparison](benchmarks/m4/gravity-clocks/README.md) now kicks each gas
and dark-matter interaction on the faster clock. The moving gas
keeps separate hydro clocks. A 27-cell changing contact and a
64-cell adaptive calculation both reproduced their joint restarts.
In a [follow-up comparison](benchmarks/m4/gravity-clocks/held/README.md), applying the last sampled slow
force between gravity updates reduced the gas momentum difference
from the fine control by a factor of 53 at the finest contact
resolution. Total energy drift persists.

[Development status and implementation order](docs/DEVELOPMENT_STATUS.md) ·
[Current roadmap and case evidence](docs/ROADMAP.md#current-progress-14-december-2026) ·
[Paper-to-code review and next steps](docs/SOLVER_REVIEW.md) ·
[C03 results](benchmarks/m2/c03/RESULTS.md) ·
[REANA recovery experiments](benchmarks/m2/c03/RECOVERY.md). This is an independent solver,
developed without AREPO source.

[Illustrated overview](docs/OVERVIEW.md) · [Results](#results-at-a-glance) · [The formalism](#the-formalism) ·
[Code and execution](#code-and-execution) · [Roadmap](docs/ROADMAP.md) ·
[Development history](HISTORY.md) · [Knowledge graph](docs/KNOWLEDGE_GRAPH.md) ·
[Methods paper and reproducibility checks](docs/paper/README.md)

![Animated cutaway of a three-dimensional Voronoi mesh with prescribed generator motion](docs/images/mesh_motion_3d_preview/moving_mesh_3d.gif)

*A 3D geometry teaser: 27 generators follow prescribed periodic paths, with
one cell highlighted. This independent kinematic illustration has no fluid
or magnetic evolution. [Static figure, renderer and provenance](docs/MESH_MOTION_3D_PREVIEW.md).*

## Results at a glance

**Gas and dark matter in 3D.** The three [early growth tests](benchmarks/cosmology/coupled-box/RESULTS.md#fixed-grid-growth-at-64-cells-per-axis)
with 64³ gas cells and 64³ particles passed on REANA. The gas sites
are fixed in comoving coordinates. Both species share the same steps.
The largest growth error was below 0.039%. All three
[midpoint restarts](benchmarks/cosmology/coupled-box/RESULTS.md#restart-from-a-saved-large-grid)
reproduced the final files byte for byte. [Checkpoint and restart guide](docs/CHECKPOINT_RESTART.md).

[![64³ gas and particle growth against two-fluid theory](docs/images/c2_coupled_20261213/scale64.png)](benchmarks/cosmology/coupled-box/RESULTS.md)

The [8³ sheet](benchmarks/cosmology/coupled-box/RESULTS.md#two-node-first-crossing)
reproduced its first particle crossing across 96 MPI ranks and a
change of layout at restart. [Energy and pressure](benchmarks/cosmology/coupled-box/RESULTS.md#gravitational-work-and-positivity)
remain unresolved in collapse. A separate [plane-symmetric comparison](benchmarks/cosmology/coupled-box/RESULTS.md#gas-reconstruction-on-the-same-layer-force)
found similar gas compression with two reconstructions. Both failed the
16³ heating check. All four [32³ runs](benchmarks/cosmology/coupled-box/RESULTS.md#spatial-comparison-at-fixed-softening)
kept positive pressure and showed central heating. Some cells lost
entropy, and the heat changed substantially with spatial resolution.
Adaptive 3D cosmology is open.

[![Gas compression, entropy and dark matter streams at two resolutions](docs/images/c2_coupled_20261213/spatial.png)](benchmarks/cosmology/coupled-box/RESULTS.md#spatial-comparison-at-fixed-softening)

**Adaptive gas and dark matter.** Starting with 64² moving gas cells
and 64² dark-matter particles, a 50 Mpc/h planar model reached 4,918
gas cells at redshift zero. Gas and dark matter share periodic PM
gravity. The experiment uses one global clock.
[Movie](docs/images/c1_gas_20261212/gas.mp4) ·
[Insertion control](docs/images/c1_gas_20261212/refinement.png) ·
[Method and measurements](benchmarks/cosmology/planar-gas/README.md) ·
[96-core MPI comparisons](benchmarks/cosmology/planar-gas/slurm/README.md).

[![Dark matter and the measured gas Voronoi mesh](docs/images/c1_gas_20261212/evolution.png)](benchmarks/cosmology/planar-gas/README.md)

**Planar gravitational collapse.** The collisionless 64² test follows a
periodic 50 Mpc/h square from redshift 49 to 0. Six REANA runs check
growth, conservation, time integration and resolution.
[Movie](docs/images/c1_planar_20261212/collapse.mp4) ·
[Snapshots and limitations](benchmarks/cosmology/planar/README.md) ·
[64² and 128² comparison](docs/images/c1_planar_20261212/resolution.png).

**Three-dimensional gravity.** On a single 64³ particle snapshot
the mutual octree plus PM field agreed between one and 96 ranks
to 2.18 × 10⁻¹⁶ relative L2. Short mixed-clock integrations used
576 collisionless particles. A [separate nonlinear restart](benchmarks/cosmology/nonlinear-clock/RESULTS.md)
tested individual steps with 64³ particles. Eight PM intervals passed
the trajectory checks with direct pairs and three tree openings.
The matched full-history power, halo and temporal checks remain open.
[Results and limitations](benchmarks/cosmology/treepm/README.md) ·
[Accuracy and timing](docs/images/c1_gas_20261212/gravity.png).

**Moving 3D MHD.** On a smooth periodic deformation, the evolved magnetic helix reached
0.216% relative L1 field error at 32³ cells, down from 7.66% at 8³. The measured spatial
order was 2.57. The panels show the vertical magnetic field on the outer cell layers at
time 1/32. The difference has its own color scale. [Six runs, convergence and raw outputs](docs/galaxy/M2C_SPATIAL_REFINEMENT.md#spatial-convergence).

[![Evolved magnetic helix, analytic cell averages and signed error on a moving 32³ Voronoi mesh](docs/galaxy/results/m2c_spatial/04013e0b2e/field.png)](docs/galaxy/M2C_SPATIAL_REFINEMENT.md#spatial-convergence)

A second 32³ run kept the fluid initially at rest while the mesh deformed. Its magnetic field was 0.522% from the stationary analytic solution and 19.6% from the deliberately shifted reference. [Stationary field and two-field convergence plot](docs/galaxy/M2C_STATIONARY_HELIX.md#measured-laboratory-frame-field).

**November 28, 2026. The MPI and Rayon reference reproduced serial results in 21 problem families.**
One, two and four MPI ranks produced byte-identical scientific output, including shared-face fluxes,
mesh motion and collisionless gravity. Alfvén-wave and gravity runs resumed a two-rank checkpoint
on four ranks and matched their uninterrupted endpoints. All 510 ordinary Rust tests and 9
example tests passed independently on REANA. All ten release-scale moving-mesh tests also passed,
including a 512-cell periodic wrap. [Measured results and scope](docs/M3_PARALLEL_RESULTS.md) ·
[Run a hybrid case](docs/PARALLEL_HPC.md) · [Sparse 3D halo measurements](docs/M3_SPARSE_HALOS.md).

[![Measured mesh and gravity speedups with Rayon and MPI on REANA](docs/images/m3_parallel/scaling.png)](docs/M3_PARALLEL_RESULTS.md)

The 64-cell 3D mesh ran 6.16 times faster with 16 threads. The measured full Rust gravity
evolutions at 256 and 2,048 particles were fastest with one thread. A follow-up reproduced the
solver's scientific output through eight MPI ranks. [Strong and weak scaling data](docs/M3_PARALLEL_RESULTS.md#mpi-weak-scaling) · [Eight-CPU layout comparison](docs/M3_SINGLE_NODE_EXTENSION.md#production-solver).

For a single direct-force evaluation on 2,048 particles, eight threads on one MPI rank took
9.54 ms with OpenMP and 9.90 ms with Rayon, down from about 75 ms with one thread. Both
runtimes produced identical forces. [Gravity comparison and timing plot](docs/M3_SINGLE_NODE_EXTENSION.md#direct-gravity-kernel-with-openmp-and-rayon).

**November 27, 2026. M2b is accepted for static 3D magnetic-field reconstruction.**
The quadratic curl reached 1.76% relative error on the regular 32³ grid and at most 3.81%
on three jittered 32³ grids. All 24 required irregular-mesh divergence sequences
decreased at both refinements under the preregistered revision. The exact-zero
cubic control stayed within its roundoff bound. [M2b decision](tests/reference/m2b_static_operators/acceptance.json) · [Convergence plots and historical O02 result](docs/galaxy/M2B_STATIC_OPERATORS.md).

![Magnetic field recovered on 32,768 jittered 3D Voronoi cells](docs/images/m2b_operators/fourier_field.png)

*Arrows show field directions at 125 sampled cell centroids in one static mesh.
Color gives the measured vertical field component.*

**November 26, 2026. M2a is accepted for the static 3D Voronoi reference.**
The Rust build passed 678 workspace regressions, 252 analytic mesh comparisons
and all eleven independent geometry checks on 252 irregular and difficult
mesh runs. The largest mesh had 512 cells and 4,063 shared faces. All 84
input arrays produced byte-identical meshes at one, two and four declared
threads. The named fixed/rigid 2.5D MHD reference holds its separate M1
acceptance.
[M2a decision](tests/reference/m2a_static_geometry/acceptance.json) ·
[Results and periodic contact analysis](docs/galaxy/M2A_FINALIZATION_STATUS.md).

| Result | Recorded evidence | Scope |
| --- | --- | --- |
| **214 fresh MHD cases, 58 checks passed** | [Accepted M1 packet and final review](tests/reference/m1_final_acceptance/README.md) | Periodic, single-process, fixed or rigidly translated 2.5D meshes |
| **99 boost pairs, 8 spatial ladders** | [Six independent reductions and exact configuration](tests/reference/m1_final_acceptance/acceptance.json) | Registered comparisons; temporal orders remain observations |
| **252 static 3D comparisons passed** | [Seven analytic families on the repaired build, 2,016 gate groups](docs/galaxy/results/m2a_general_20261125/repaired-analytic.json) | Volumes, centroids, faces, normals, moments and closure across scales and transforms |
| **240 geometry reproducibility comparisons** | [231 strict passes and nine exact zero-area contact cases](docs/galaxy/M2A_FINALIZATION_STATUS.md#reproducibility-results) | Reordered inputs, repeated runs, thread settings, translations and periodic crossings |

In 2.5D, fields depend on two spatial coordinates and retain all three vector
components. The accepted configuration is an explicitly named engineering
reference; the historical `paper-global-v2` binary default is unchanged.

### Waves, shocks and vortices

![Alfvén-wave magnetic-field errors decrease with resolution on regular and jittered meshes](docs/images/overview/alfven_ladders.png)

*Eight Alfvén ladders meet the registered order threshold of 1.8. This figure
shows the earlier iterative campaign A, with fitted orders 1.883–1.959.
[Campaign results](tests/reference/m1_iterative_step_campaigns/README.md) ·
[Figure inputs and hashes](docs/images/overview/provenance.json).*

![Brio–Wu density, pressure, velocity and magnetic-field profiles against the Athena++ reference](docs/images/overview/brio_wu.png)

*Brio–Wu shock structure from campaign A compared with the pinned Athena++
reference. The [benchmark packet](docs/M0_BENCHMARK_PACKET.md) records the
reference setup and comparison rules.*

![Orszag–Tang density from OpenMHD-RS beside the archived Athena++ reference](docs/images/overview/orszag_tang.png)

*Orszag–Tang density at time 0.5: campaign A on a 256² Voronoi mesh, beside a
512² Athena++ calculation retained as 64² bin averages. The displayed physics
figures precede the fresh accepted M1 rerun; their original provenance is
preserved. [Fresh output review](docs/M1_FRESH_SCIENTIFIC_OUTPUT_REVIEW.md).*

### A moving mesh in the Orszag–Tang vortex

[![Fixed-count and adaptive Voronoi meshes side by side at time 0.768; click to play](docs/images/orszag_tang_mesh/refinement-preview.jpg)](docs/images/orszag_tang_mesh/refinement-comparison.mp4)

**[Play the comparison movie](docs/images/orszag_tang_mesh/refinement-comparison.mp4).**
Both meshes start with 1,152 cells and follow the same time-resolved OpenMHD-RS
planar MHD flow. The left panel keeps its generators. In the right panel, the
blue circle requests finer cells and the red circle requests coarser cells as they
orbit. Refinement acts on the displayed mesh, with the gas evolved on a fixed grid.
[Methods, data and four snapshot times](docs/galaxy/ORSZAG_TANG_MESH_MOVIE.md) ·
[Springel, Mayer & Pakmor, Figure 23](https://arxiv.org/pdf/2609.35989#page=31).

### The Orszag–Tang vortex in 3D

[![Cyan magnetic field lines thread amber current sheets beside a violet gas density slice at t = 0.833](docs/images/orszag_tang_vortex/Orszag-Tang-poster.jpg)](docs/images/orszag_tang_vortex/Orszag-Tang-4K.mp4?raw=true)

**[Download the 4K movie](docs/images/orszag_tang_vortex/Orszag-Tang-4K.mp4?raw=true)** (MP4, 20 seconds, 49.8 MB) ·
[C03 Drift run receipt](tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json) ·
[Render tools and provenance](scripts/films/orszag_tang_vortex/README.md)

The camera orbits a fixed, periodic 64³ mesh from the C03 Drift run
`bdeda42e1f`. Cyan arrows trace the magnetic field. Amber marks current
sheets where |∇ × B| exceeds 11 in code units. The violet panel shows gas
density at z = 0.5. The 4K resolution (3840 × 2160) describes the display.

The timeline dots mark 13 saved snapshots from t = 0 to 1. Between them,
the renderer linearly interpolates density and all three magnetic field
components, then retraces the field lines and recomputes the current.
Fast changes between snapshots may be lost.

### Actual Rust geometry in 3D

![Three camera views of the actual Rust-exported nonuniform periodic 64-cell Voronoi mesh](docs/images/geometry3_actual_20261123/case0156/mesh3d.png)

*Recorded polygon edges and generators from the Rust `geometry3-case`
executable, rendered from its actual output. These are three static camera
views, retaining periodic owner/image charts.
[More figures and rendering provenance](docs/galaxy/STATIC_GEOMETRY_VISUALIZATION.md) ·
[All 252 analytic comparisons](docs/galaxy/STATIC_GEOMETRY_COMPARISON_RESULTS.md).*

The moving-mesh driver exports the outward polygon loop for each cell at every requested step. A five-generator example shows two cells first touching at a point, then opening a triangular face of area $1/192$. [See the measured face birth and run the example](docs/galaxy/DYNAMIC_TESSELLATION_3D.md#measured-results). A separate 69-generator experiment measures how much face area exists between its birth and disappearance. [Three views of the transient face and the area integral](benchmarks/m2/events/AREA.md#measured-exposure).

### Rotating gas disks in 2D

Five movies follow Voronoi cells through disk rotation, central heating and
outward-propagating ripples, up to 15,000 cells. The ideal gas evolves in a
prescribed radial gravitational field. [Watch the rotating disk movies](docs/galaxy/ROTATING_VORONOI_DISK_MOVIES.md).

### Two gas disks in live dark matter halos

[Watch the isolated encounter](docs/images/isolated_merger_20261213/merger.mp4) ·
[Reproduce the 501 frames](benchmarks/galaxy/isolated-merger/README.md#reproduce-the-movie-from-a-clean-checkout)

Each galaxy has 10,000 isothermal moving Voronoi gas cells in a plane
and 10,000 collisionless halo particles in 3D. This separate experiment
uses two fixed gas substeps per gravity interval. The
[3D moving MHD tests](benchmarks/m4/moving-bins/RESULTS.md) exercise
individual gas timesteps. The isolated control disk contracts strongly,
which limits physical interpretation of the remnant.

### A collisionless galaxy merger in 3D

[![One frame from the collisionless merger showing particle motion, projected density and the 3D Voronoi mesh](docs/images/nbody_merger_100/particles-density-voronoi.png)](docs/images/nbody_merger_100/particles-density-voronoi.mp4)

Two equal-mass galaxies merged under direct N-body gravity. At the final snapshot, the inner 100 particles contained 49 from one progenitor and 51 from the other. A second run with half the timestep reproduced sustained core overlap. [Watch particles, density and Voronoi cells evolve together (MP4)](docs/images/nbody_merger_100/particles-density-voronoi.mp4) · [Explore the 3D trajectory and measurements](docs/galaxy/NBODY_MERGER_100.md).

## The formalism

The continuum starting point is ideal MHD with magnetic permeability
$\mu_0=1$. A fixed periodic mean field is stored separately from the
periodic vector potential:

$$
\mathbf B=\overline{\mathbf B}+\nabla\times\mathbf A,
\qquad
E=\frac{p}{\gamma-1}
  +\frac{\rho\lvert\mathbf v\rvert^2}{2}
  +\frac{\lvert\mathbf B\rvert^2}{2}.
$$

The auxiliary velocity $\mathbf u$ selects the advective gauge, while
$\phi$ supplies gauge cleaning. With zero explicit resistivity, the
Eulerian vector-potential equation is

$$
\partial_t\mathbf A
=\mathbf v\times\mathbf B
-\nabla(\mathbf u\cdot\mathbf A)
+\nabla\phi.
$$

Gas mass, momentum and total energy are cell integrals. Oriented fluxes
through each shared moving face enter its two cells with opposite signs:

$$
\mathbf Q_i=V_i
\bigl(\rho_i,\rho_i\mathbf v_i,E_i\bigr)^{\mathsf T},
\qquad
\frac{d\mathbf Q_i}{dt}
=-\sum_{j\in\mathcal N(i)}a_{ij}\widehat{\mathbf F}_{ij},
\qquad
\widehat{\mathbf F}_{ji}=-\widehat{\mathbf F}_{ij}.
$$

The magnetic potential is evolved as a point value rather than a conserved
cell integral. Its fitted derivatives reconstruct the magnetic field.
The code reports distinct least-squares and face-based divergence diagnostics:
the continuum identity for the divergence of a curl does not make arbitrary
discrete operators vanish to machine precision.

The accepted M1 reference combines a bulk-frame gauge, quadratic fits,
reevaluated Heun stages, an iterative projected-rate solve, the `hlld-pressure`
flux blend and the `smooth-extrema` potential limiter. These engineering
choices and their measured tradeoffs are recorded separately from the paper's
endpoint formulation. See the [equation-to-code map](docs/PAPER_IMPLEMENTATION_SPEC.md),
[discrete reference contract](docs/VECTOR_POTENTIAL_REFERENCE.md) and
[scoped acceptance](tests/reference/m1_final_acceptance/acceptance.json).

## Code and execution

The toolchain is pinned to **Rust 1.101.0**. Start with the
[setup guide](docs/MAC_CODEX_SETUP.md) and [REANA execution guide](docs/REANA.md).
Project validation uses immutable source snapshots, required build/import
preflights and one independent benchmark case per REANA workflow.

The accepted M1 configuration is selected explicitly:

```text
--profile bulk-frame-heun-quadratic-v1
--projection-screening 1
--riemann hlld-pressure
--potential-limiter smooth-extrema
```

It uses the iterative projection, fixed/rigid periodic geometry and the
default trial-step fraction of 1. The cached `--accelerated-projection`
option is a separate choice. [Full configuration and campaign plan](docs/M1_FULL_VALIDATION_PLAN.md#configuration-under-test).

| Component | Code | Guide |
| --- | --- | --- |
| States, EOS and face fluxes | [`mhd-core`](crates/mhd-core) | [Conservative flux validation](docs/CORE_FLUX_VALIDATION.md) |
| Vector potential, 2.5D and coupled 3D evolution | [`mhd-vector-pot`](crates/mhd-vector-pot) | [Method and discrete operators](docs/VECTOR_POTENTIAL_REFERENCE.md) |
| Voronoi geometry and reconstruction | [`moving-mesh`](crates/moving-mesh) | [Static 3D implementation](docs/galaxy/M2A_IMPLEMENTATION.md) · [Predictive Lloyd mesh motion](docs/galaxy/LLOYD_REGULARISATION.md) |
| Persistent entity identity | [`galaxy-types`](crates/galaxy-types) | [Identity implementation](docs/galaxy/IDENTITY_IMPLEMENTATION.md) |
| Direct gravity and collisionless KDK | [`gravity`](crates/gravity) | [Gravity implementation](docs/galaxy/G1_IMPLEMENTATION.md) · [Force–energy gradient results](docs/galaxy/G1_FORCE_GRADIENT.md#measured-reana-results) |
| Periodic particle-mesh gravity and time bins | [`cosmology`](crates/cosmology) | [Cosmology results](docs/C1_PERIODIC_DARK_MATTER.md) · [Fixed magnetized gas](benchmarks/gravity/gas-blob/MAGNETIC.md) |
| MPI ownership and Rayon kernels | [`mhd-parallel`](crates/mhd-parallel), [`openmhd-mpi`](apps/openmhd-mpi) | [Morton and Peano–Hilbert comparison](docs/M3_CURVE_COMPARISON.md) |
| Checkpoints and command-line drivers | [`mhd-io`](crates/mhd-io), [`openmhd`](apps/openmhd) | [Restart contract](docs/CHECKPOINT_RESTART.md) |

## What comes next

Keep the six recovered C03 cases as controls while testing deformation.
[Individual MHD timesteps](benchmarks/m4/drift-steps/README.md#quarter-time-comparison)
now pass two 16³ tests through t = 1/4. The mixed schedule requires
more face solves at comparable accuracy at t = 1/8. Address this
overhead, resolve gas work in the collapse test and move the MPI
solver beyond replicated storage. [Implementation order](docs/DEVELOPMENT_STATUS.md#implementation-order-and-decisions)

### Evidence behind the current scope

The [galaxy-merger plan](docs/GALAXY_MERGER_PLAN.md) separates static geometry,
moving geometry, gravity, gas/MHD, equilibrium components and published
ISM/star-formation/feedback physics into independent validation gates.
M2a closed the static geometry checks, and M2b closed the static spatial operators.
M2c now computes how quickly each cell's volume changes and how its centroid moves.
Both rates showed second-order convergence on a rotating 3D Voronoi face across six axis
permutations. The moving point-curl derivative also converged at second order. The point curl
failed the initial magnetic-mean test on jittered meshes. The experimental shared-face
candidate preserved that mean to 1.77×10⁻¹⁷ and gave orders 2.48–2.50 on six
irregular mesh families. Two regular-grid diagnostics used at most 0.527% of the cubic
roundoff budget in the separately validated revision. A coupled finite-step reference now advances
gas and the magnetic field on prescribed, smoothly deforming periodic meshes.
[3D field-advection experiment](docs/galaxy/M2C_SMOOTH_STEP.md#measured-results).
[Measured fields, divergence and convergence plot](docs/galaxy/M2C_MOVING_CURL_RESULTS.md#cell-average-field-and-divergence).
[Centroid-motion figure and measured rates](docs/galaxy/M2C_CENTROID_RATES.md#measured-reana-results) ·
[M2a geometry results](docs/galaxy/M2A_FINALIZATION_STATUS.md) · [3D motion and validation plan](docs/galaxy/MESH_3D_SPEC.md).

The screened residual correction passed the full-period travelling Alfvén
wave benchmark on a fixed Cartesian mesh. Independent reviews measured
1.658% magnetic error at $64^3$, below the 2% limit, and convergence order
2.44 from $16^3$ through $64^3$. The original compact profile reached
2.254% on the finest grid. [Independent wave reviews and harmonic measurements](benchmarks/m2/alfven/README.md#screened-residual-correction-for-the-compact-wave)

![Measured magnetic error and phase lag for oblique Alfvén waves on fixed 3D meshes](docs/images/m2c_moving/fixed-wave-residual-correction.png)

Both regular rigid Alfvén waves also passed full-period spatial refinement
from $8^3$ through $64^3$. The standing and travelling magnetic errors at
$64^3$ were 0.748% and 1.423%, with fitted orders of 2.738 and 2.613.
[Regular rigid convergence plot](docs/images/m2c_moving/regular-rigid-full-period-ladders.png)

The regular fixed waves passed the same refinement with the same executable,
at 0.169% (standing) and 0.991% (travelling) on $64^3$. On 8 December 2026
the owner closed M2c with a scoped qualification covering these four regular
fixed and rigid families. B01 is scoped to its fixed and rigid wave pairs.
That decision left the jittered and deforming families, the remaining B01 fixtures and the
stage packets open. The [later wave matrix](benchmarks/m2/deforming-ladder/c4/README.md)
addresses the full-period wave errors separately. The subsequent C03 blast and vortex results
are recorded in the [M2 decision](tests/reference/m2_close/not-passed-20261209/m2-close.json). [Gate status and scoped close](docs/galaxy/M2C_GATE_STATUS.md)

Full-period deforming MHD, cross-node scaling, sustained refinement, independent gravity clocks,
general Galilean invariance and the full-duration magnetized merger retain separate
validation gates. M1 acceptance
also retains the measured 3–10% fixed passive-loop error increase and
17–36% rim-undershoot increase of its chosen limiter. Reviews are explicitly
labelled AI reviews; human peer review and author confirmation are not claimed.

## Citation

OpenMHD-RS code is available under the [MIT license](LICENSE).
See [third-party notices](THIRD_PARTY.md) for dependencies and reference data.

To cite the software, use [CITATION.cff](CITATION.cff) or
[the BibTeX entry](CITATION.bib). Include the release tag or full
commit hash and link the benchmark configuration used for your results.

[Dr. Arman Khalatyan](https://www.aip.de/en/members/arman-khalatyan/),
Leibniz Institute for Astrophysics Potsdam (AIP), and the OpenMHD-RS contributors.

[ORCID](https://orcid.org/0000-0002-8913-0690) ·
[Google Scholar](https://scholar.google.com/citations?user=KF1-gjwAAAAJ) ·
[GitHub](https://github.com/arm2arm) ·
[LinkedIn](https://www.linkedin.com/in/arm2arm)

## Project resources

[Roadmap](docs/ROADMAP.md) · [Validation requirements](docs/VALIDATION.md) ·
[Architecture](docs/ARCHITECTURE.md) · [Current handoff](docs/CODEX_HANDOFF.md) ·
[Earlier results and reproduction commands](HISTORY.md) ·
[Contributing and scientific review](CONTRIBUTING.md) ·
[MIT license](LICENSE) · [Third-party notices](THIRD_PARTY.md)
