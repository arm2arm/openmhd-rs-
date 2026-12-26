# Core solver methods and limits

14 December 2026 UTC · [Reviewed Rust tree at e0ffb666](https://github.com/arm2arm/openmhd-rs-/tree/e0ffb66616d5b1a993c7f37ea725235cfcc117a6) · [Roadmap](ROADMAP.md) · [Release issue #16](https://github.com/arm2arm/openmhd-rs-/issues/16)

**Scope of the 14 December review.**
The fixed and rigid-rest vortex calculations pass their registered tests
through t = 1 with individual gas steps. Moving, changing-contact, adaptive
and MPI tests each cover smaller problems. No single result yet combines
those capabilities for magnetized collapse.

**Read this first.** The text below describes the source of 14 December. The section
[Changes up to 26 December](#changes-up-to-26-december-2026) lists what is newer and
replaces the older statements it names.

This register covers the methods used for M0–M5 at the reviewed revision.
The [full-text equation map](PAPER_IMPLEMENTATION_SPEC.md) pins the PDF
of Springel, Mayer & Pakmor (2026), including Appendix A. The
[operator comparison](MHD_METHOD_COMPARISON.md) derives the differences
between the 2011 GLM method, the 2026 vector potential method and the
Rust implementation. Each measurement below retains its own executable,
configuration and acceptance scope. The historical defaults, experimental
profiles and corrected benchmark definitions must be distinguishable when
reading an archive or restarting a calculation.

## How to interpret a result

| Question | Use this evidence | Limit on the conclusion |
| --- | --- | --- |
| Is the serial reference qualified? | [214 M1 cases and 58 checks](../tests/reference/m1_final_acceptance/acceptance.json) | Only the named periodic fixed or rigid 2.5D variant. Keep the historical default and its boost discrepancy separate. |
| Can it capture 3D waves, advection, shocks and the vortex? | [C02 family matrix](galaxy/M2C_GATE_STATUS.md#c02-family-matrix) and [28-case Drift recovery](../tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json) | State the actual wave family, geometry and flux profile. The 9 December failures remain part of the record. |
| Does the magnetic mean survive mesh deformation? | [Gauge replay](../tests/reference/m2c_oblique_wave/b01-gauge-20261214/README.md) | The gauge offset and harmonic mean have separate checks from pointwise field accuracy. A small mean error alone says little about local divergence. |
| Can neighbouring cells change clocks and contacts? | [Moving volumes](../benchmarks/m4/moving-bins/RESULTS.md), [changing contacts](../benchmarks/m4/topology-clocks/RESULTS.md) and [cell edits](../benchmarks/m4/adaptation/RESULTS.md) | A new face between existing owners and a new cell are different events. A cell edit still requires synchronized time. |
| Does it scale to production? | [Rank-owned sweeps](../benchmarks/m4/drift-steps/slurm/README.md) and [curve costs](M3_CURVE_COMPARISON.md) | These test ownership, agreement and work estimates. Replicated memory, global solves and communication still limit throughput. |
| Has self-gravitating collapse passed? | [Gas work and particle forces](../benchmarks/m4/adaptation/volume/work/README.md) and [collapse setup audit](../benchmarks/gravity/evrard-audit/README.md) | No. Energy transfer and the physical setup both need qualification. Exclude the retired cloud demonstration. |

## Departures from the numerical specification

### Reference equations, input data and units

- The [R1–R4 and U1–U8 register](PAPER_IMPLEMENTATION_SPEC.md#discrepancies-and-implementation-decisions)
  distinguishes printed equations, derived corrections and missing implementation
  details. For the circular wave the benchmark potential is chosen to curl to
  the stated transverse field and carries the uniform longitudinal field
  separately. Cleaning uses the primary equations (41)–(42). The reconstruction
  and stage notation repairs and the conflicting shock resolutions remain
  documented interpretations. There is no author confirmation of those repairs.
- [M0 engineering choices](M0_ENGINEERING_DECISIONS.md) specify the reconstruction,
  failure policy, timestep, cleaning and auxiliary-grid parameters used by
  the serial reference. In 2.5D the geometry omits z variation while keeping
  all three field components. The accepted [M1 configuration](M1_FULL_VALIDATION_PLAN.md#configuration-under-test)
  changes frame, limiter, flux and projection. It uses the iterative projection
  with screening 1 and the smooth-extrema limiter. Cached projection and a
  reduced trial-step fraction have separate results.
- The [benchmark packet](M0_BENCHMARK_PACKET.md) defines independent analytic
  and numerical references. C03 uses [frozen inputs and limits](../benchmarks/m2/c03/freeze_v1.json)
  and independent constrained-transport data. The 64³ vortex comparison
  restricts to a common 16³ grid. The reference curves are independent of
  the original authors' code. Report code units, box, time, gauge, pressure
  law, field scale, boundary conditions and frame with every comparison.
  The periodic wave and vortex controls here use binary64, magnetic permeability
  one and ideal gas γ = 5/3. None tests general magnetic boundary conditions.

### Magnetic variables, interpolation and rates

| Operation | Rust choice and consequence | Independent check |
| --- | --- | --- |
| Initial field | Periodic B consists of an imposed harmonic mean plus a discrete curl of centroid A. Projected initialization fits the discrete representation. Its initial residual and the field sampling location enter the error budget. | [C02 analytic fields and initial geometry](../benchmarks/m2/alfven/README.md) |
| Curl and gradients | The paper's local derivative fit and the [point operator](../crates/mhd-vector-pot/src/operators3.rs) have a different stencil from the evolving [shared-face Stokes curl](../crates/mhd-vector-pot/src/operators3/shared_face.rs). The latter uses one face potential for both incidences. Pair cancellation preserves a periodic mean. | [Static decision](../tests/reference/m2b_static_operators/acceptance.json) and [moving-curl failures](galaxy/M2C_SHARED_FACE_VALIDATION.md). Keep the original O02 result and strict three-operator requirement. |
| Advective gauge | [SmoothVelocity3](../crates/mhd-vector-pot/src/auxiliary3.rs) uses volume-weighted spline deposition on a uniform periodic lattice with fallback from four intervals per direction to two or one. The paper describes hierarchical corner data. The persistent auxiliary origin of the serial [v2 profile](VECTOR_POTENTIAL_REFERENCE.md) is a project amendment. | [Origin and nonconstant scalar controls](galaxy/M2C_NONCONSTANT_GAUGE.md) |
| Predictor and scalar | The 3D [stage calculation](../crates/mhd-vector-pot/src/moving3/stage.rs) uses the predicted state, stage-specific centroid velocities and conservative swept volumes. Eq. 89 uses measured centroid displacement. Eq. 90 freezes the first sound speed and divergence of A in the scalar source. The coupled rate reevaluates both. | [Stage difference and isolated control](MHD_METHOD_COMPARISON.md#where-the-discretizations-differ). Constant offsets cannot resolve the difference between the two scalar rates. |
| Induction | The [screened correction](../crates/mhd-vector-pot/src/moving3/projection.rs) fits the mismatch between the conservative induction target and the rate of the moving curl. It adds a global dependency. A small linear residual only certifies the solve. A regular periodic lattice with two cells per axis has no resolved shared-face curl, so a nonzero correction there is [rejected](../benchmarks/m4/adaptation/volume/work/TREEPM_KICKS.md#operator-diagnosis-and-guard). | [Induction comparison](../benchmarks/m2/c03/issue105/README.md) and [moving-curl derivative](galaxy/M2C_MOVING_CURL_RESULTS.md) |

Keep the three divergence diagnostics distinct. The cell least-squares
operator traces a separate fit to cell B. The arithmetic-face operator
sums outward fluxes from the two neighbouring cell values averaged at
each face. The limited-face operator averages limited extrapolations
there. Divide each face sum by cell volume. C03 checks the volume-weighted
RMS of `r div(B) / (|B| + 1e-12 B_scale)` for the last operator with
`r = (3V/(4π))^(1/3)`. Its bound of 0.1 does not replace strict decrease
of all three diagnostics in F01. A curl identity within one polynomial
cannot establish that result.

### Fluxes, motion and local time integration

- The [face solver](../crates/mhd-core/src/lib.rs) uses a common normal B,
  a moving-frame Riemann problem and a chosen completion of the electromotive
  field. HLLD can fall back to HLL. Pressure blending, shock sensing and
  [dual energy](../crates/mhd-vector-pot/src/dual_energy.rs) require their own
  controls. Report any energy injection or entropy repair separately from
  mass and momentum. Positive pressure alone cannot establish conservation.
- [Cartesian Drift](../crates/mhd-vector-pot/src/moving3/cartesian.rs)
  samples a shifted normal speed and corrects fluxes back to the physical
  face with a symmetric conserved trace. It changes the induction and
  electromotive contributions consistently. Its line reconstruction needs
  regular neighbours. The [recovery result](../benchmarks/m2/c03/RECOVERY.md#drift-28-case-review)
  uses projected initial data and this optional profile. No extension of
  that line stencil to general Voronoi connectivity is implied.
- [Predictive Lloyd motion](../crates/mhd-vector-pot/src/moving3/fluid_motion.rs),
  slope control, periodic image selection, support certificates, event
  subdivision and the [swept-volume correction](NUMERICS.md#local-clocks-through-a-change-of-neighbours)
  are engineering decisions. Validate orientation, geometric conservation,
  independent contact exposure, positivity and a single signed physical
  exchange on each face. The [69-cell transient](../benchmarks/m2/events/COUPLED.md)
  leaves larger irregular trajectories and repeated changes open.
- [LocalSteps3](../crates/mhd-vector-pot/src/moving3/local_steps.rs)
  uses dyadic bins, predicts passive states and retains paired deposits.
  The [moving midpoint method](../benchmarks/m4/moving-bins/METHOD.md)
  and [changing-contact method](../benchmarks/m4/topology-clocks/README.md)
  use different quadratures. Common-time magnetic stages still require
  work on inactive cells. The [64³ local vortex](../benchmarks/m4/drift-steps/scale/RESULTS.md)
  supports the stated field accuracy. The [cost comparison](../benchmarks/m4/drift-steps/COST.md)
  requires matched errors before claiming a speed advantage.
- [Cell edits](../crates/mhd-vector-pot/src/moving3/remap.rs) transfer fluid
  integrals by overlap and reconstruct A and φ at displaced centroids.
  The φ transfer is a project prescription. The adaptation tests cover
  synchronized edits, with no pending transfers. They leave distributed
  local remeshing and nonlinear self-gravitating refinement open.

### Parallel execution and gravity

The MPI pilots use [stable IDs and halos](../crates/mhd-parallel/src/halo.rs)
and [weighted partitioning](../crates/mhd-parallel/src/partition.rs).
In the Drift pilot the lower-ID owner computes a face, then all ranks
replay the ordered records and advance the whole state. The
[moving-bin restart comparison](../benchmarks/m4/moving-bins/RESULTS.md#mpi-and-work)
exercises pending transfers across rank layouts. Local state ownership,
asynchronous migration, distributed global operators and strong and weak
scaling remain release requirements. Record actual memory, data volume,
thread affinity and elapsed stage times alongside the workload estimate.

Gravity methods are separate project extensions. The [direct reference](../crates/gravity/src/direct.rs),
[periodic mesh](../crates/cosmology/src/mesh.rs) and [force split](../crates/cosmology/src/split.rs)
use different boundaries and resolution assumptions. Moving gas and
particles currently share a gravity clock in the [changing-contact experiment](../benchmarks/m4/topology-clocks/GRAVITY.md).
The [translating PM mesh](../benchmarks/m4/adaptation/volume/grid/README.md)
addresses boost sensitivity. The [face-work audit](../benchmarks/m4/adaptation/volume/work/README.md)
rejected both trial gas energy corrections on entropy grounds. An isolated
particle force change breaks reciprocal momentum. Independent kicks and
the combined potential and work budget remain open.

The [magnetized collapse specification](MHD_METHOD_COMPARISON.md#a-separate-constraint-on-gravity)
records incompatible printed rotation and softening inputs. Preserve both
values until a physical configuration is registered. MRI and magnetic
collapse require appropriate boundaries and thermodynamics. Appendix A
expansion, galaxy physics and non-ideal disc work remain separate programmes.

<a id="changes-up-to-25-december-2026"></a>

## Changes up to 26 December 2026

Later measurements use the builds named in each report. The timing runs include
the solver changes in #458. The full-period waves use the earlier build at `0d36366c` throughout.

### What the magnetic solver has shown since

| Capability | Result | Limit on the conclusion |
| --- | --- | --- |
| Waves over a full period at 64³ | [All twelve families pass](../benchmarks/m2/deforming-ladder/c4/README.md), errors 0.170–1.958%, orders 2.516–2.934. The older raw divergence rule fails in eight families. | Fixed, rigid or prescribed deformation, with uniform steps through neighbour changes. The test does not certify every contact or gas-driven motion. |
| Independent divergence | The [paired rule](../benchmarks/m2/paired-divergence/README.md) compares each diagnostic with the same diagnostic of the exact field | On localized fields it fails on 16³ to 64³ and passes on 32³ to 128³. Raw divergence need not fall on irregular cells. The original failures stand. |
| Change of gauge | On deforming cells two gauges agree within 0.05% of the wave at 32³ | The [order limit fails](../benchmarks/m2/gauge-moving/README.md): 0.42 to 0.66 where 1.8 is required. Finer grids were not measured. |
| Strong wave on cells that follow the gas | All limits on accuracy, order and budgets pass | [One divergence limit fails](../benchmarks/m2/flow-mesh/README.md): a single cell reaches 1.61 × 10⁻² against 1 × 10⁻². |
| Self-gravity of gas and particles | Growing waves with [splits, merges](../benchmarks/m4/jeans-refinement/README.md) and [individual clocks](../benchmarks/m4/wave-clocks/README.md) stay within 1.51% at 32³ | These are small contrasts. They replace the statement above that independent kicks and the combined budget are open, but only for such waves. |
| Magnetized collapse of a slab | [All limits pass](../benchmarks/m4/magnetic-collapse/README.md) at 32³, up to 3.3 times the mean density | Trials up to 5 times the mean density stopped with a negative pressure or density. Collapse in three dimensions and rotation were not run. |
| Magnetorotational instability | The [linear growth rate](../benchmarks/m4/orbital-wave/README.md) is within 0.1% of theory at 32³ | The wave does not vary along the orbit. There is no shearing box with a magnetic field, and no turbulence was run. |

### Changed methods

- **Steps on deforming meshes.** Waves on irregular and deforming cells can take
  [uniform steps](../benchmarks/m2/deforming-ladder/README.md) through changes of neighbours. The older event clock stays available.
- **Unresolved curl.** The induction correction now also rejects a periodic lattice whose curl cancels to rounding.
- **Processes.** Each process keeps the fits, curl rows and faces near its own cells.
  [Final states agree bit for bit](../benchmarks/m3/node-scaling/README.md) on 1 to 8 nodes. The gas and magnetic state, the positions,
  volumes and centroids of all cells, and the balance of swept volumes are still stored by every process. At 64³ with deforming cells this fixed
  part is about 3 GB per process.
- **Speed.** One [64³ magnetic interval](../benchmarks/m2/shared-solve/README.md#measured-time-for-eight-steps)
  with projection reuse takes 476.1 s on one node and 157.5 s on eight (3.02×).
  This is a single timing per layout. The 64-plane decomposition limits the test to 64 MPI ranks.
  The induction correction is one solve over the whole box, so
  [individual clocks can at best break even](../benchmarks/m4/moving-bins/COST.md) with a magnetic field.
- **Rounding and restarts.** The faster swept-volume solve distributes the rounding remainder
  across the component and preconditions its graph with a Fourier transform. The diagonal
  method remains the fallback. The residual and cell-volume checks still apply. The induction
  solver exploits real Fourier symmetry and combines parallel reductions. Reusing the previous
  projections is optional. The builds and profiles agree in printed diagnostics over the test
  interval but change checkpoint bytes. Keep the executable and profile fixed across restarts.
- **Compiler.** The project moved to Rust 1.101.0 with optimized release builds. A checkpoint of an older executable cannot be continued with a newer one.

### Solvers outside this register

The galaxies, the boxes with cooling and stars, the black holes and the [discs of gas and dust](../benchmarks/discs/gravitoturbulence/README.md)
use a separate gas solver in `crates/galaxy-sim`. **It has no magnetic field.** None of its results supports a claim about the magnetic solver.

## Release decision

This completes the method and limitations register for the source above,
with the changes up to 26 December 2026. Before a tag, compare any later
numerical changes against these entries. The later [two-node performance report](../benchmarks/m4/moving-bins/owners/scaling/README.md)
measured the moving-wave driver at `92d54e5f1a`. Revisit those
measurements when the remaining replicated stages change. Both
[scheduled geometry arrays](M5_GEOMETRY_RELEASE.md) passed all ten
release-scale tests. [M5](ROADMAP.md) still requires a complete repeatable
benchmark archive and a check of the actual distribution and notices. No production release,
paper equivalence or fully coupled adaptive cosmology is claimed.
