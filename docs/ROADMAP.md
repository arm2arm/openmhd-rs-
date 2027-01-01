# OpenMHD-RS implementation roadmap

Time ranges below are historical estimates. Scientific tests determine acceptance.
See the [development status and implementation order](DEVELOPMENT_STATUS.md) and
the [paper-to-code review](SOLVER_REVIEW.md).

## Current progress, 1 January 2027

<a id="current-progress-31-december-2026"></a>

<a id="current-progress-30-december-2026"></a>

<a id="current-progress-27-december-2026"></a>

<a id="current-progress-26-december-2026"></a>

**All 92 M0–M5 items are checked.** The [full-period 3D waves](../benchmarks/m2/deforming-ladder/c4/README.md)
pass under the registered C4 amendment. The result satisfies the last prerequisite
for the scoped M4 instability and collapse tests. Earlier failures and the M3
memory limitation remain on record. The [scientific release](M5_RELEASE.md)
replays offline. This checklist covers engineering decisions.
It does not establish a general solution for magnetized galaxies or discs.

**Across all milestones, 136 of 150 items are checked (90.7%).** The
[25 December graph](https://github.com/arm2arm/openmhd-rs-/blob/cb8a0cadc1d5cf2c44f0b51c21d5b8f0089839a4/docs/ROADMAP.md)
recorded 101. Eight core and release decisions, eighteen disc items,
six dark matter items and three gas items account for
the increase. Adding UV reionization and cooling tables to C3 and listing
the gas and the dust of the stratified disc separately brought the total to 145.
The planned spiral study adds five items. Eight disc items and six cosmology
items remain open.

| Milestone | Checked | Open | Next comparison |
| --- | ---: | ---: | --- |
| M6a · magnetic sheet | 8/10 | 2 | Resolve [six failed mean Q checks](../benchmarks/discs/sheet-turbulence/README.md) with longer histories and finer grids, then compare the magnetised series. |
| M6b · stratified disc | 10/11 | 1 | Resolve the [three failed dust checks](../benchmarks/discs/layer-dust/PROTOCOL.md#result-38-of-41-checks-hold-three-fail). The [turbulent gas](../benchmarks/discs/layer-turbulence/PROTOCOL.md#result-every-limit-holds) keeps every limit. |
| [M6c · disc spirals](#m6c--spirals-in-a-self-gravitating-shearing-sheet) | 0/5 | 5 | Planned. Freeze the comparisons and seek approval for a 512² pilot after estimating costs. |
| C1 · dark matter | 10/10 | 0 | Closed by the owner on 30 December 2026 with one failed halo count on record. |
| C2 · expanding gas and MHD | 16/18 | 2 | Extend the [planar flux check](../benchmarks/cosmology/magnetic-expansion/growth/motion/flux/README.md) to general motion and compare a matched box. |
| [C3 · galaxy formation](https://github.com/arm2arm/openmhd-rs-/milestone/2) | 0/4 | 4 | Validate the UV background and cooling tables, measure [MPI source scaling](galaxy/COSMIC_MPI.md) and test star formation and feedback in resolved haloes across mass resolutions. |

The [30 December comparison of cosmology and magnetic transport](../benchmarks/roadmap-20261230/README.md)
covers the UV clocks, cold carbon, dark identities, failed shock work
and two carried-field MPI controls. The [27 December evidence](../benchmarks/roadmap-20261227/README.md) links three issues to measurements and replay commands.
On 1 January at 05:20 UTC there were sixteen open GitHub issues.
Ten concern [parallel moving MHD and the carried-field drivers](DEVELOPMENT_STATUS.md#where-the-parallel-work-stands).
The remaining six cover
[published MHD benchmarks](https://github.com/arm2arm/openmhd-rs-/issues/9),
[matched dark matter](https://github.com/arm2arm/openmhd-rs-/issues/66),
[magnetic disc initial conditions](https://github.com/arm2arm/openmhd-rs-/issues/486),
[rotating collapse](https://github.com/arm2arm/openmhd-rs-/issues/492),
[UV reionization](https://github.com/arm2arm/openmhd-rs-/issues/546)
and [cooling tables](https://github.com/arm2arm/openmhd-rs-/issues/547).
[Workflow and branch maintenance](https://github.com/arm2arm/openmhd-rs-/issues/488)
closed with [a record of the cleanup](MAINTENANCE_ACTIONS_20261231.md). An issue may span several checks.
The [development overview](DEVELOPMENT_STATUS.md) distinguishes the moving
magnetic solver, the separate gas applications and their remaining validation.
The [30 December comparison](DEVELOPMENT_UPDATE_20261230.md)
locates the divergence errors for three operators in Figure 15 and covers
the [short live shock](../benchmarks/galaxy/stellar-winds/magnetic/shock/subcell/live/clock/timing/motion/feedback/two/README.md)
on three gas samples. That carried-field problem still needs a resolution
study. In a separate [perpendicular magnetic shock](../benchmarks/m2/planar-motion/perpendicular/README.md)
the coupled moving mesh passed both refinements. The fixed mesh failed
on the second. The [Figure 15 trajectories](../benchmarks/m2/inclined-tube/recovery/pressure-interface/README.md)
still reverse the published ordering. The [latest report](SIMULATION_FOLLOWUP_20261230.md)
also covers the expanding magnetic tests and the two halo continuations.
The dated notes that follow describe earlier stages.

<a id="current-progress-13-december-2026"></a>

<a id="current-progress-14-december-2026"></a>

<a id="current-progress-15-december-2026"></a>

<a id="current-progress-16-december-2026"></a>

<a id="current-progress-17-december-2026"></a>

<a id="current-progress-20-december-2026"></a>

## Progress on 20 December 2026

[Current engineering goal](../codex/CURRENT_GOAL.md) · [Weekly scorecard](paper/engineering/README.md)

**Core solver and release first.** Preserve M0 and M1 as regression
references. Finish the moving-wave, field-transport and contact checks
in M2 alongside the local-clock and gravity controls in M4. M3 can
develop distributed state and ownership against these small references.
Require coupled convergence before scaling up. Collect M5 evidence with
each change. Defer new application work in C1–C3 and M6. On 24 December the
owner asked for one exception: cooling, star formation and feedback in single
gas cells now develop in parallel, under [C3](#c3--galaxy-formation-in-large-scale-structure).
The same day the owner extended it to a 3D galaxy merger with star formation and
feedback.

The [development order](DEVELOPMENT_STATUS.md#implementation-order-and-decisions)
and [method limits](CORE_SOLVER_LIMITS.md) describe the remaining work.
The [deforming wave replay](../tests/reference/m2c_oblique_wave/b01-gauge-w104-20261220/README.md)
checked 320,592 stages and 624 checkpoint offsets through window 104
of 128. Both waves passed the constant gauge and mean-field checks
in three frames. The [8³ magnetic errors](../tests/reference/m2c_oblique_wave/b01-errors-w104-20261220/README.md)
at W104 were 68.85% and 68.94% of the perturbation amplitude. Both
rose since W96 while all three divergence estimates fell.
The full-period check and physical convergence remain open.
The [cleaning and position replay](../tests/reference/m2c_oblique_wave/b01-cleaning-w96-20261220/README.md)
now covers W37–96. At W93–96 all 24 position checks rejected both
velocity substitutions. The first-window sensitivity question remains open.
The [compact first-step comparison](../tests/reference/m2c_oblique_wave/compact-split-20261215/README.md)
reduced the magnetic L1 error by at least 81.2% on both waves in all
three frames. All three raw divergence estimators increased at both
endpoints. The original methods and gates are unchanged.

[Validation plots of the 64³ blast and vortex](../benchmarks/m2/c03/RECOVERY.md#rigid-blast-and-vortex-midplanes) · [Measured turnaround and solver performance](C03_PERFORMANCE.md)

**All six C03 recovery checks passed together on REANA.** The
[Drift review](../tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json)
reconciled all 28 cases on one release, including four refinement
ladders and eight boost pairs. The opt-in
`--projected-initial-v1 --cartesian-drift-hlld-v1` method applies to
regular periodic grids with fixed or rigid-rest coordinates. The original
9 December decision and solver defaults stand. Full M2 still requires
irregular and deforming geometry.

[Moving cells with individual MHD steps](../benchmarks/m4/moving-bins/RESULTS.md)
passed all 25 moving-volume checks, including a four-level uniform
stream, automatic CFL selection and time refinement. The independent
irregular mesh passed seven checks on 64 cells through t = 2⁻¹⁸.
Four more gas cases tested a shared gravity clock. Scope is limited to
periodic total-energy evolution between certified changes of topology.

The [gravity and changing-contact comparison](../benchmarks/m4/topology-clocks/GRAVITY.md)
passed all five cases on both Newton and REANA. It advanced 27 moving
gas cells and 64 live particles with two gas bins and synchronized
particle-mesh gravity. Each platform reproduced its second window from
the first checkpoint. **Gravity work remains open.** Gas plus particle
kinetic and PM pair energy drifted by +0.07583% over the two windows.
In the [centroid comparison](../tests/reference/m4_contact_gravity/6f7901a721/force-clock/README.md)
shortening the gravity interval eightfold removed just 0.027% of the
residual at fixed gas schedule. Changing the PM grid gave nonmonotone
results. The [volume assignment](../benchmarks/m4/adaptation/volume/CONTACT.md)
reduced the drift to +0.02581% on the original schedule and diagnostic.
The sign depends on which self terms enter the potential energy.
The [reciprocal force comparison](../benchmarks/m4/adaptation/volume/work/PAIR_RESULTS.md)
reduced the absolute particle work residual on the saved volume path by
29.6% and reversed its sign. Averaging over grid translations reduced
the pair contribution further but changed particle accelerations.
Check periodic force accuracy independently and repeat the clock and
grid comparisons with volume forces before changing the solver.

On a separate [adaptive 64-cell test with 64 live particles](../benchmarks/m4/adaptation/volume/remap/README.md)
both methods passed their short integration and restart checks on both
platforms. Constraining gas mass on the 8³ gravity grid reduced the
maximum potential jump at an edit from 2.75e−5 to 3.15e−14. Keeping
the correction fixed while translating the matter by a grid spacing
changed a force component by 0.0306. Keep the method experimental.

The [moving correction](../benchmarks/m4/adaptation/volume/transport/README.md)
preserved the small edit jump. A whole-spacing shift then changed
accelerations by at most 4.00e−15 in the replay. A smaller fractional
shift during evolution still changed particle acceleration by 9.08e−5.
The uncorrected PM force showed the same effect.

The [translating PM grid](../benchmarks/m4/adaptation/volume/grid/README.md)
passed both prescribed boosts on 4³, 8³ and 16³ gravity grids during
evolution. All six midpoint restarts reproduced their full traces.
**Energy balance remains open.** On the 64-cell adaptive path at rest,
gas work and the gas share of the potential change left −5.79e−8
at 8³. The no-edit path gave −5.91e−8. On the separate changing-contact
volume path the particle contribution dominated. Check the actual gas
mass fluxes and the particle self energy before changing the kicks.

The [local event solver](../benchmarks/m4/topology-clocks/RESULTS.md#combined-result)
passed **24 of 24 cases on both platforms** with the same final code.
It retains pending gas transfers by cell ID through changing contacts.
The periodic metric profile passed the six uniform controls on both
nnewl2 and REANA. Off-grid motion, layer shear and fluid advection
also passed the nonuniform local versus shared and boost comparisons.
The [polygon derivative](../benchmarks/m4/topology-clocks/RESULTS.md#lloyd-motion-from-a-partially-deformed-mesh)
resolved all three initial Lloyd failures on a partially deformed mesh.
On the irregular mesh both comparisons passed, although the finer
refinement pair had the larger gas discrepancy.

The earlier [Drift timesteps](../benchmarks/m4/drift-steps/README.md)
passed the short controls and prescribed two-level refinement.
Both initial fluid-selected schedules failed the no-retry check.
With a one-eighth reserve at bin selection,
[both 16³ repeats](../tests/reference/m4_drift/0de1662a25/cfl.json)
passed without retries over 10 and 11 mixed intervals respectively.
The [longer windows](../benchmarks/m4/drift-steps/README.md#measured-duration-at-fixed-spatial-resolution)
passed at t = 1/16 and 1/8. At 1/8 the fixed and rigid-rest cases had
86 and 88 mixed intervals. The maximum relative field error against
8,192-step references was 0.00831%.
[Twelve equal-step controls](../benchmarks/m4/drift-steps/README.md#measured-cost-at-comparable-accuracy)
showed that the 128-step synchronized solution was more accurate
in all four fields at that time. The mixed schedule needed 35–38%
more face solves. Keep the cost target open.
[Both quarter-time runs](../benchmarks/m4/drift-steps/README.md#quarter-time-comparison)
passed against 16,384 steps with 164 and 165 mixed intervals. The
largest relative error was 0.01381% or less.

The [two-bin stage comparison](../benchmarks/m4/drift-steps/stages/RESULTS.md)
at 16³ passed temporal refinement with orders 2.006–2.022. At t = 1/8
the wider automatic schedule still needed 9.7% and 3.7% more face solves
than synchronized controls that improved all four field errors. The
performance target stays open.

The [64³ local vortex](../benchmarks/m4/drift-steps/scale/README.md)
restarted exactly on both charts with pending flux at event two.
At [t = 1](../benchmarks/m4/drift-steps/scale/RESULTS.md) both charts
passed all 13 local-to-CT128, 13 local-to-synchronized and 13 repeated
synchronized-to-CT128 comparisons. Mixed clocks covered 2,660 of 2,661
fixed intervals and 2,735 of 2,736 rigid-rest intervals. The limits
and earlier failures stand. These regular meshes had fixed neighbours.
The speedup, deformation and independent gravity tests remain open.

[Rank-owned 3D face sweeps](../benchmarks/m4/drift-steps/slurm/README.md)
reproduced four synchronized serial continuations on 96 cores, including
a change of rank layout at restart. [Mixed-clock MPI](../benchmarks/m4/moving-bins/RESULTS.md#mpi-and-work)
also reproduced the serial wave and gas checkpoints, including a
4 → 96 rank restart with pending flux. State distribution remains open.

[Gas and dark matter now evolve together in 3D](../benchmarks/cosmology/coupled-box/RESULTS.md).
After the 17 original controls and three exact 32³ repeats, all three
[fixed 64³ gas plus 64³ particle tests](../benchmarks/cosmology/coupled-box/RESULTS.md#fixed-grid-growth-at-64-cells-per-axis)
passed on a 128³ particle mesh. Maximum absolute linear growth error
was 0.03887%. All three [midpoint restarts](../benchmarks/cosmology/coupled-box/RESULTS.md#restart-from-a-saved-large-grid)
reproduced the final checkpoints byte for byte. The [8³ first crossing](../benchmarks/cosmology/coupled-box/RESULTS.md#two-node-first-crossing)
reproduced the serial result on 96 ranks. The separate
[energy experiment](../benchmarks/cosmology/coupled-box/RESULTS.md#gravitational-work-and-positivity)
lost pressure at 8³ and 16³. A [plane-symmetric gravity experiment](../benchmarks/cosmology/coupled-box/RESULTS.md#gas-reconstruction-on-the-same-layer-force)
reduced the energy error. Both 16³ reconstructions still lost entropy
in the centre. All four [32³ runs](../benchmarks/cosmology/coupled-box/RESULTS.md#spatial-comparison-at-fixed-softening)
passed the central heating test. Local entropy still fell by up to
15%, and the thermal energy changed strongly with spatial sampling.
Adaptive 64³ + 64³ collapse remains open.

The separate [isolated galaxy pair](../benchmarks/galaxy/isolated-merger/README.md#results-from-12-december-2026-utc)
met both core criteria at 7.70 Gyr on 96 cores. The 48-core continuation
followed the pair to 10 Gyr. A long isolated control showed pronounced
gas contraction. This exploratory planar isothermal run leaves the G5
merger and the 64³ gas plus 64³ dark matter cosmological target open.

![C03 progress on each build, completed rigid vortex margins and smaller diagnostics](images/c03_recovery_20261212/progress.png)

| C03 case | Drift release | Evidence |
| --- | --- | --- |
| Sphere, fixed | Pass, order lower bound 2.87590 ≥ 1.8 | [Drift staging](../tests/reference/m2_c03_recovery/bdeda42e1f/diagnostics.json.gz) |
| Sphere, rigid rest | Pass, 2.94321 ≥ 1.8 | [Both ladders](../tests/reference/m2_c03_recovery/bdeda42e1f/diagnostics.json.gz) |
| Blast, fixed | Pass, all 12 fields, inversion, spectrum and divergence | [Endpoint](../tests/reference/m2_c03_recovery/bdeda42e1f/blast-n64-fixed.json.gz) |
| Blast, rigid rest | Pass, all 12 fields, inversion, spectrum and divergence | [Endpoint](../tests/reference/m2_c03_recovery/bdeda42e1f/blast-n64-rigid.json.gz) |
| Vortex, fixed | Pass, 12 fields, spectrum 0.001423 ≤ 0.003334, divergence RMS 0.02568 | [Endpoint](../tests/reference/m2_c03_recovery/bdeda42e1f/vortex-n64-fixed.json.gz) |
| Vortex, rigid rest | Pass, 12 fields, spectrum 0.003059 ≤ 0.003334, divergence RMS 0.02704 | [Endpoint](../tests/reference/m2_c03_recovery/bdeda42e1f/vortex-n64-rigid.json.gz) |

The divergence entries use the limited-face normalized RMS. The
[Drift endpoint review](../benchmarks/m2/c03/RECOVERY.md#drift-28-case-review)
also reports cell least squares and face means. The tightest rigid
vortex comparison, x momentum, passed by 1.91%.

The [Guide review](../tests/reference/m2_c03_recovery/f9395b2ddf/outcome.json)
also passed five cases. Its rigid vortex missed four limits, by 7.43%
in x momentum, 1.47% in total energy, 1.59% in B x and 2.99% in the spectrum.
The [resolved profile](../tests/reference/m2_c03_recovery/ae975aa17c/outcome.json)
completed the matrix with three of six cases recovered. Both the
[slip](../tests/reference/m2_c03_recovery/fbe4515eb7/diagnostics.json.gz)
and [centered](../tests/reference/m2_c03_recovery/cb0f4e90f5/diagnostics.json.gz)
profiles passed the 24 staging cases and both 64³ blasts. The
[Centered rigid vortex](../tests/reference/m2_c03_recovery/cb0f4e90f5/vortex-n64-rigid.json.gz)
passed 11 of 12 fields, the spectrum and the physical checks. Its
x-momentum error exceeded the limit by 3.21%. The
[Slip rigid vortex](../tests/reference/m2_c03_recovery/fbe4515eb7/vortex-n64-rigid.json.gz)
missed x momentum by 5.16% and the magnetic spectrum by 0.50%.
Both profiles reproduced all 13 checkpoints across Newton and REANA.
The [Slip fixed vortex](../tests/reference/m2_c03_recovery/fbe4515eb7/vortex-n64-fixed.json.gz)
also passed. The [full Slip matrix](../tests/reference/m2_c03_recovery/fbe4515eb7/outcome.json)
therefore recovered five of the six cases. [Drift](../benchmarks/m2/c03/RECOVERY.md#drift-selection-on-12-december)
passed its short controls, repeated 32³ comparison and
[all 24 staging cases](../tests/reference/m2_c03_recovery/bdeda42e1f/diagnostics.json.gz).
[All four timing prefixes](../tests/reference/m2_c03_recovery/bdeda42e1f/timing.json)
matched the original probes. The eight-thread REANA rigid vortex
[reproduced every checkpoint](../tests/reference/m2_c03_recovery/bdeda42e1f/thread-parity.json)
of the [32-thread Newton run](../tests/reference/m2_c03_recovery/bdeda42e1f/newton-rigid64.json.gz).
[Newton comparisons](../benchmarks/m2/c03/RECOVERY.md#separating-clock-error-from-face-dissipation)
measure the effect of spatial reconstruction and halving the timestep.
Each profile must independently pass the 28-row matrix, including all
boost pairs, both tube ladders and the stage diagnostics. Never combine
successful cases from different releases to close C03.

### Implementation sequence and outstanding work

| Area | Verified or implemented | Work still needed |
| --- | --- | --- |
| M0, M1, M2a, M2b | Equation map and scoped 2.5D, static geometry and operator qualifications | Preserve their registered assumptions and historical failures |
| M2c and C03 | Regular fixed and rigid wave qualification and all six Drift cases above | Qualify jitter, deformation, topology changes, boost windows and missing stage records |
| Moving Voronoi mesh, #9 | [Independent predictive Lloyd velocities](../benchmarks/m4/moving-bins/METHOD.md), space-time face measures and positive moving-cell tests | Repeated neighbour changes during hydro steps, full periods and local remeshing |
| Individual timesteps, M4 / #14 | [Four levels with conservative exchanges](../benchmarks/m4/moving-bins/RESULTS.md), restart and measured second order on the moving wave. [Drift at 16³](../benchmarks/m4/drift-steps/README.md#quarter-time-comparison) passes through t = 1/4 | Reduce magnetic stage cost and qualify sustained coupled gas and particle clocks |
| MPI + Rayon, M3 / #10 and #12 | [Weighted Peano–Hilbert ownership](M3_CURVE_COMPARISON.md), [moving MHD with owner-local clocks and 4 → 96 restart](../benchmarks/m4/moving-bins/owners/README.md) and [first crossing](../benchmarks/cosmology/coupled-box/RESULTS.md#two-node-first-crossing) | Distribute geometry, synchronized storage, global closures and FFTs. Measure inter-node cost and memory at scale. |
| Gravity, M4 / #15 | Direct pairs, [moving gas with PM gravity](../benchmarks/m4/moving-bins/RESULTS.md#self-gravity), [adaptive gas and particles](../benchmarks/m4/adaptation/GRAVITY.md) and [integrated Voronoi forces](../benchmarks/m4/adaptation/volume/README.md) on a shared gravity clock | Resolve energy changes from remapping and [gas work](../benchmarks/cosmology/coupled-box/RESULTS.md). Test coupled convergence, local gravity clocks and scalable TreePM. |
| C1 and C2, #66 | [64³ nonlinear particle restart](../benchmarks/cosmology/nonlinear-clock/RESULTS.md), [fixed 64³ + 64³ early growth](../benchmarks/cosmology/coupled-box/RESULTS.md#fixed-grid-growth-at-64-cells-per-axis) | Full matched power and halo checks, gas energy through collapse, moving volumes and independent clocks |
| Adaptive 3D cells, M4 / #13 | [Periodic MHD insertion and removal](../benchmarks/m4/adaptation/RESULTS.md) at synchronization, two gas clocks, conservative overlap, potential transfer, smaller density error and exact restart | Long nonlinear trials, gravitational force resolution, distributed local remeshing and cost |
| M5 and applications | [Staged galaxy plan](GALAXY_MERGER_PLAN.md) and selected benchmark evidence | Full validation and scaling, galaxy equilibrium, ISM, star formation and merger. M6 disc and cosmological work have their own gates. |

### What the moving mesh can demonstrate

Cells can concentrate in compressed gas by moving closer together at
fixed cell count. **Regularization** steers generators toward their
cell centres to control cell shape. **Refinement and coarsening** add
and remove generators and require a separate transfer of conserved
quantities and magnetic state.

- [Three-dimensional gas with automatic time bins](images/moving-bins.png).
  The density on the central two planes rose by 12% while their
  volumes fell by 7.61%. An independent 4³ irregular cloud also passed
  [motion, time bin, boost and restart checks](../benchmarks/m4/moving-bins/RESULTS.md#where-the-mesh-moves).
- [Moving gas in a 50 Mpc/h square](../benchmarks/cosmology/planar-gas/README.md).
  The 64² gas plus 64² particle model inserted 822 generators during
  evolution. [A matched control](images/c1_gas_20261212/refinement.png)
  separates insertion from ordinary compression. Coarsening and
  remapping magnetic variables remain open.
- [Rotating disk with radial pulses](images/rotating_voronoi_disk/pulsing-voronoi-disk.mp4).
  Gas evolves across Lloyd-regularized moving Voronoi faces in 2D with
  [prescribed radial gravity](galaxy/ROTATING_VORONOI_DISK_MOVIES.md).
- [Moving wave and shock with individual steps](images/moving-clocks-profiles.png).
  All [24 comparisons](../benchmarks/m4/moving-bins/RESULTS.md#analytical-wave-and-shock)
  passed. The two finest mixed runs each used 512 and 1,024 steps
  per owner and the measured widths in their analytical comparisons.
- [Earlier synchronized sound wave and shock tube](images/planar_motion_20261212/wave-and-shock.mp4).
  All [12 planar comparisons](../benchmarks/m2/planar-motion/README.md#results-with-four-width-support)
  finished on REANA with the four-width cubic reconstruction. At
  64 × 4 × 4 the regularized wave and Sod density errors were 0.010%
  and 2.12%. The moving cells have fixed connectivity and an axial
  guide field. [Centering improved](images/planar_motion_20261212/regularization.png),
  with a slight increase in shock-tube density error versus the
  fluid-following control at 32 and 64. The four narrower-stencil
  shock failures remain in the archive. This is separate from C03.
- [Orszag–Tang refinement movie](galaxy/ORSZAG_TANG_MESH_MOVIE.md).
  The polygons split and merge in a passive replay. The MHD evolution
  stays on the underlying fixed grid.
- [Adaptive 3D MHD slice](images/adaptive-remap-3d.png). The solver
  inserted and retired two real generators while alternating gas clocks.
  [Independent replay](../benchmarks/m4/adaptation/RESULTS.md) checks
  every volume transfer, the conserved state and the mean field.

### Self-gravity and individual timesteps

The older figure below covers two separate experiments. The 3D C03
campaign uses global time without gravity. A subsequent [combined test](../benchmarks/m4/moving-bins/RESULTS.md#self-gravity)
passed seven checks with moving 8³ magnetized gas cells, individual
hydro clocks and synchronized PM gravity. The gas plus particle work
and independent force clocks remain open.

![Moving cloud with gravity on and off, and magnetic error under actual clock halving](images/m4_pilots_20261212/gravity-timesteps.png)

**Self-gravity, #15.** [Closed on 27 December 2026](../benchmarks/gravity/ISSUE_15.md)
on a magnetized slab that collapses to 3.28 times the mean density.
Rotation, outflow and higher contrast moved to [#492](https://github.com/arm2arm/openmhd-rs-/issues/492).
The collisionless direct solver passed
[63 static comparisons in nine small catalogs](galaxy/STATIC_GRAVITY_COMPARISON_RESULTS.md).
The [magnetized fixed periodic gas test](../benchmarks/gravity/gas-blob/MAGNETIC.md)
passed 22 checks and two impulse regressions. On the 8³ gas grid, core
mass rose 6.4% versus the control over 16 synchronized steps. The
energy-minus-work residual reached 6.37e−15. This measures the gravity
source update. With [isolated gravity and periodic gas faces](../benchmarks/gravity/blob-surface/isolated/RESULTS.md)
on fixed grids, using signed mass transfers reduced the largest
gas plus potential energy error from 0.00959 to 5.50 × 10⁻¹² or less.
In both positive-spin magnetic cases the resulting entropy decreased
on all 32 steps. The field reduced the rise in specific angular
momentum by 0.497 percentage points on 8³ and 0.241 on 16³.
Across both fields and spin signs, [redistributing the same face work](../benchmarks/gravity/blob-surface/isolated/entropy/RESULTS.md)
at fixed transfers cannot prevent entropy loss in 220 of 256 steps.
The other 36 admit a different split when considered individually.
Adiabatic collapse and moving-face energy closure remain open.

**Rotating cloud, [#492](../benchmarks/gravity/ISSUE_492.md), 28 December 2026.**
The [measured torque split](../benchmarks/gravity/blob-surface/isolated/torque/RESULTS.md)
attributes most of the field-induced reduction in spin gain to magnetic
tension on the polar faces. At 16³ the guide case still gained 9.491%
in specific spin with kinetic kicks. A separate
[experimental closing kick](../benchmarks/gravity/blob-surface/isolated/projected/RESULTS.md)
constrained the total work to the potential energy released by the mass
flux. The magnetic cloud reached 2.566, 3.310 and 3.591 times the mean
density on 8³, 16³ and 32³ at 64 steps. Entropy increased on all
1,024 accepted steps across the 20 histories. The largest absolute total
energy error was below 5.58 × 10⁻¹². The correction changed the sum of
absolute impulses by 4.65% even at 32³. No outward polar mass was measured.
Keep this rule experimental. The [boundary work deficit](../benchmarks/gravity/blob-surface/isolated/projected/BOUNDARY.md),
force convergence, an independent reference, the paper's input choices
and outflow remain open.

Two unmerged experiments test unmagnetized gas on moving meshes.
The left panel follows the same ten core owners on a 100-cell product
mesh, with 25 snapshots per run. Density increased 24.56% from the
initial value over one initial free-fall time. Both runs together passed
32 checks.

**The recovered 100-cell movie is withdrawn as evidence of collapse.**
The [initial-state audit](../benchmarks/gravity/evrard-audit/README.md)
found only 62.25% of the cloud mass inside the intended radius using
the saved cell averages, and 58.82% using the centroids before gravity
deposition. The periodic gas-only pilot passed 21 early-infall and
geometry checks through time 0.2. It had no centroid regularization
or adaptive refinement. It never reached the reference profile time,
bounce or outgoing shock. The archived bytes remain available for
reproduction. Before replacing the movie, verify the initial mass and
force profiles, then compare the resolved collapse to the matched
[one-dimensional reference required by G-COLLAPSE](galaxy/GRAVITY_PARTICLES_SPEC.md).
The [new static cloud](../benchmarks/gravity/collapse-initial/README.md)
passed all nine griddings and softenings. At 64 cells per radius the
largest cloud acceleration error was 0.1233% and only 5.71 × 10⁻⁶
of the initial cloud mass lay outside R.
All 18 [spherical reference cases](../benchmarks/gravity/collapse-radial/RESULTS.md)
reached t = 1.25. The 256 to 512 profile differences were below
0.693%. At ε = 0.025 the apparent shock moved by one fine face
at t = 0.80, a 1.33% shift against the 0.5% reference budget.
The other softenings failed the core or entropy checks.
At ε = 0.025 the [next doubling](../benchmarks/gravity/collapse-radial/finer/RESULTS.md)
gave identical radii at 0.80, passing the discrete comparison.
The positions differed by one fine face at 0.75 and 0.85. One
fine cell at 0.80 spans 0.67% of the radius, so the accuracy
within that cell is unresolved. At [2,048 cells per radius](../benchmarks/gravity/collapse-radial/resolution/RESULTS.md),
the fine spacing and the shift from 1,024 were below 0.5% at all
three times. The maximum shift was 0.2865% at 0.85. All three
controls agreed with the 2,048 shock positions. This supports a
spherical gas reference at ε = 0.025 only.

**Individual timesteps, #14.** The [integrated solver](../benchmarks/m4/moving-bins/RESULTS.md)
uses power-of-two time bins with deferred conservative updates
for passive neighbours. It covers restart with pending face fluxes
and rollback on a rejected exchange. The right panel uses the
[historical clock-halving runs from #100](../benchmarks/m4/mhd_local_steps/ISSUE_104_NEWTON.md). All eight wave families
passed at time 1/8 with no retries across 32 jobs. The earlier experiment
that changed the timestep ceiling still passes only three of eight
families. The ceiling can change which cells occupy each bin.

The [older 64³ vortex comparison](../benchmarks/m4/mhd_local_steps/SCALE_RESULTS.md)
saw mixed bins in only 18 of 4,634 fixed intervals and 15 of 4,724
rigid-rest intervals. Both versions agreed with each other and missed
the independent CT128 accuracy limits. The prototype evaluated full
stages. The new [16³ cost measurement](../benchmarks/m4/drift-steps/README.md#measured-cost-at-comparable-accuracy)
confirms that these stages cost more solves than a matched global clock.

**Next integration checks.** Keep the equal-clock, mixed-clock, pending
restart and rollback checks on Drift and the moving-volume solver.
Migrate time bins and pending fluxes when local state changes MPI owner. For self-gravity, compare coupled gas and particle
forces against the direct reference, check equal and opposite impulses
and track gas, particle and potential energy together. Vary force
resolution and time independently before a magnetized collapse run.

Sources for the pilot plots in the local Git history

- `cef1e942:benchmarks/gravity/gas-blob-moving-100/evidence/20261211-one-tff/verdict.json` supplies the two core density series and the initial free-fall time.
- `aaf0eafd:benchmarks/m4/mhd_local_steps/evidence/issue-104-newton.json` supplies the magnetic errors at each of the three prescribed widths.
- `b889ecf5:benchmarks/gravity/gas-blob-evrard/SIX_HOUR_RESULT.md` records the separate unstructured pilot and launch decision.

### Earlier decisions

**11 December 2026 review.** Resolve the 3D shock and transport
errors. M1, M2a and M2b have scoped acceptance. On 9 December the owner
closed M2 as executed with six failed physical gates. Keep those decisions
and all thresholds intact. The optional entropy closure restored vortex
positivity while adding energy. The [full HLLD weight control](../benchmarks/m2/c03/HLLD_CONTROL.md)
isolates a leading cause of accuracy loss. Sphere advection needs its own
transport comparison. [M2 close record](../tests/reference/m2_close/not-passed-20261209/m2-close.json) · [C03 results](../benchmarks/m2/c03/RESULTS.md)

**Owner goal, 22 November 2026.** A 3D moving-mesh galaxy merger with collisionless
dark matter and stars, self-gravitating gas and a published multiphase ISM and star
formation model. [The staged goal](GALAXY_MERGER_PLAN.md) adds gravity, ISM and
equilibrium-galaxy checks to the solver milestones.

On 8 December 2026 the owner closed M2c with a scoped qualification. The registered periodic M02 motion prerequisite passed six smooth shear trajectories and all 54 transient-face paths. The opt-in F01 kinematic transport holds its scoped qualification. The named F02 characteristic profile passed all 144 compact-field crossings and 48 refinement comparisons. C01 validates the coupled uniform magnetized state through smooth motion and topology change. [F02 qualification](../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-qualification.json) · [M02 results](../benchmarks/m2/motion/README.md)
C02 holds the scoped qualification `openmhd-c02-regular-fixed-rigid-projected-initial-v1`. All four regular fixed and rigid wave families passed with `compact-cell-averages-projected-initial-v1` on one executable. B01 is scoped to its 16 fixed and rigid wave pairs. The strict C02 gate stays open: the four deforming families have no ladders, and the jittered rigid travelling family was projected above 2% at $64^3$. The jittered C02 families, the deforming B01 windows and other B01 fixtures and the stage packets are carried forward; C03 ran on 8–9 December and failed (see below). No threshold changed. [Gate-by-gate status and stopped chains, 8 December 2026](galaxy/M2C_GATE_STATUS.md) · [Scoped close record](../tests/reference/m2c_oblique_wave/m2c-scoped-close-20261208/scoped-close.json)
The smooth translating and laboratory-stationary helices passed their 8³–32³ spatial ladders. Their finest relative L1 magnetic-field errors were 0.216% and 0.522%, respectively. The nonuniform coupled topology-change checks and the failed C03 gates still need qualification.
Collisionless gravity has its own validation sequence.

**Owner goal, 2026-11-29.** Follow galaxy formation within cosmological large-scale structure (LSS), from high-redshift initial conditions in an expanding universe. Work starts with a periodic dark-matter-only box. [Cosmology milestones](#cosmological-large-scale-structure-and-galaxy-formation)

**Owner goal, 2026-12-10.** Add self-gravitating protoplanetary disc physics as future milestones: magnetised gravitoturbulence in a 2D shearing sheet, then gas and dust discs with vertical structure. Both are unscheduled. [Disc milestones](#m6--self-gravitating-disc-physics-future-unscheduled)

## M0 — Paper-to-code numerical specification (1–2 weeks)

- [x] Read [arXiv:2609.35989v1](https://arxiv.org/abs/2609.35989v1) in full, including appendices and all test setups; [M0 extraction and outstanding review](PAPER_IMPLEMENTATION_SPEC.md).
- [x] Extract published governing equations, gauge, smooth velocity construction, cleaning, mean field, stencils and stage sequence, with explicit unresolved details.
- [x] Record periodic boundary scope, planar/2.5D embedding and deferred nonperiodic operators.
- [x] Document/test planar geometry, signs, reconstruction conditioning and conservative-energy closure as explicit reference choices.
- [x] Finish the general predictor, auxiliary-grid, endpoint reconstruction and cleaning/timestep decisions in the [engineering profile](M0_ENGINEERING_DECISIONS.md).
- [x] Register [reference configurations and gates](M0_BENCHMARK_PACKET.md) for the future general implementation; archive independent Athena shock/vortex data with refinement uncertainty and provenance.
- [x] Complete a separate, explicitly labelled [AI scientific review](M0_AI_REVIEW.md) of the equation/stencil map, units/EOS, initial conditions, engineering choices and source discrepancies.

M0 specification/reference acceptance is complete under the user-selected AI review process (2026-11-04). Human peer review and author confirmation have not occurred. The [isolated operator audit](M0_OPERATOR_CHECKS.md) includes eight Rust source/cleaning tests and the frozen-source gauge-mode finding. The [acceptance record](M0_REVIEW.md) distinguishes these deliverables from M1 implementation and physical validation.

**Gate:** reviewed, version-controlled equation-to-code map with all nontrivial operators traceable to publication equations.

## M1 — Serial numerical reference (3–5 weeks)

**Accepted checkpoint, 2026-11-22:** the [scoped acceptance record](../tests/reference/m1_final_acceptance/acceptance.json)
adopts the named iterative quadratic-Heun/smooth-extrema/hlld-pressure candidate
for periodic fixed/rigid 2.5D only. All 214 fresh cases and 58 registered checks,
the repaired 174-method REANA metadata suite, six actual new reductions, full
collection, packaging and relocated portable execution pass. The separate
[joint output/archive review](M1_FINAL_OUTPUT_ARCHIVE_REVIEW.md) supports this
scope; the actual copied outer consistency command also returned 0. The
[handoff](CODEX_HANDOFF.md) records exact identities and limitations. Historical
failures and binary defaults remain unchanged. M2 and galaxy components are
separately gated and have no physical acceptance yet.

- [x] Issue #3: compilable Rust 2024 workspace, pinned toolchain and build/format/Clippy/numerical-test CI. Separate integrator/parallel/output crates are explicitly [deferred](ARCHITECTURE.md#delivered-bootstrap-and-deferred-crate-boundaries). See the [Mac build instructions](MAC_CODEX_SETUP.md#5-build-and-check-the-serial-workspace).
- [x] EOS, conservative/primitive conversion and rejection of invalid states; no pressure floors or energy resets.
- [x] Serial reference 2D periodic Voronoi geometry, oriented faces, areas, centroids, free-intercept LS stencils and mesh validation (small well populated meshes).
- [x] Issue #5: [checked periodic geometry and shared reconstruction](MESH_VALIDATION.md), analytic nonuniform cells, explicit invalid/ill-conditioned-state rejection, direct limiter tests and archived regular/jittered gradient convergence. Cell insertion/removal and remapping remain deferred; persistent-cell endpoint motion is covered by issue #6.
- [x] Reconstructed finite-volume planar fluid solver with moving-face HLLD and counted HLL fallback; analytic flux fixtures pass. No general positivity guarantee.
- [x] Issue #4: [conservative states and face-flux validation](CORE_FLUX_VALIDATION.md), including independent Athena++ Brio–Wu profile agreement, refinement, periodic budgets and a joint fluid/grid boost. This is a 1D conservative-induction fixture, separate from the general A/gauge integrator.
- [x] Issue #6: globally synchronized paper endpoint stages, geometry rebuilds, old-data primitive predictor and frozen cleaning C1. Deforming uniform-state errors converge at second order in the declared fixture; the longitudinal gauge mode retains documented first-order error.
- [x] Issue #6: [general 2.5D cell-centred A/gauge/cleaning, bicubic auxiliary velocity and raw discrete curl](VECTOR_POTENTIAL_REFERENCE.md), with an explicit moving-origin engineering amendment and bounded operator/coupling checks.
- [x] Registered Alfvén wave, Brio–Wu, magnetic flux loop and 2D Orszag–Tang physical acceptance for the named fixed/rigid 2.5D candidate and exact scope above. Issue #7's earlier [continuation](M1_COMPLETION_RESULTS.md) retains its original N32/64/128/256 wave ladders, N64 temporal comparisons and prescribed-flow loops: only 3/8 wave spatial gates pass for those historical profiles, and that comparator's N256 fixed-grid standing-wave boost fails. The parallel `arm2arm/M0` line (2026-11-05, merged 2026-11-18) adds its own [case set and measurement tools](M1_IMPLEMENTATION.md) and six opt-in `bulk-frame-hll-*` profiles; their irregular wave ladders also fail the order gate.

The [coupled planar reference](COUPLED_2D.md) runs Brio–Wu and early-time Orszag–Tang, with budgets, divergence and a joint rigid-translation boost comparison. It uses method-of-lines Heun rather than the paper's endpoint predictor. The separate general-component implementation adds smooth gauge/cleaning and deforming endpoint geometry. The mean-field first-step discrepancy is isolated, and the named bulk-frame comparators pass their bounded mean-field ladders. Historical profiles retain their failed spatial gates. The accepted candidate does not establish general boost invariance, a positivity theorem or full 3D equivalence. Its twelve temporal comparisons remain observations without a retrospective order gate. Scoped M1 acceptance is recorded above. The earlier continuation retains coupled-loop completion and its separate prescribed-flow evidence.

Historical continuation (2026-11-10): the screened quadratic Heun candidate with
HLLD passed bounded/mean/calibration checks but failed the full N1024 column
shock boost gate. Global HLL removed that failure but failed the N32 regular
vortex normalized-divergence gate. The new explicitly selected `hlld-pressure`
blend passes eight focused shock/vortex cases and four boost pairs, with exact
reproduction of the historical controls. Its
[full REANA acceptance campaign](M1_FULL_VALIDATION_PLAN.md) passes workspace/M0, all five bounded stages and the mean-field ladder
within 24 total cores / 64 GB. A concurrent Cargo build failure interrupts
its first calibration attempt. The corrected binary-reuse campaign passes
all preflight, bounded, mean-field and N128 calibration checks; the full
30-case shock/vortex matrix is now running with 10 workers × 2 threads.
Full physical gates and final review remain required for this choice.
[Current status and provenance](CODEX_HANDOFF.md#active-binary-reuse-campaign-2026-11-10).
Historical default-profile failures remain; this does not yet complete M1.

**Gate:** smooth convergence and measured Galilean invariance; reproducible shock/field reference agreement.

The historical [projected-limiter experiment](M1_PROJECTED_CONTROLS.md) passes both small fixed-cap standing-wave controls and the 48-run boost subset following separate AI review. Its completed finest-three irregular-wave order is **1.641**, below 1.8; that failed control is preserved alongside the separately accepted candidate. [Serial full-state restart](CHECKPOINT_RESTART.md) is implemented independently of these scientific gates; the M3 hybrid driver also supports layout-independent 2.5D and gravity checkpoints.

## M2 — Full 3D moving Voronoi mesh (4–8 weeks)

**Historical decision, 9 December 2026. M2 closed as executed without a pass.**
See [current recovery progress](#current-progress-14-december-2026) above.
C03 failed against its frozen limits in six gates:

- the sphere advection order;
- the blast and fixed-vortex $64^3$ accuracy and spectrum;
- the rigid rest vortex positivity.

That decision preserved the original thresholds and the following results.

- M2a and M2b acceptance;
- the M2c scoped qualifications (F01, F02, C01, C02 and the scoped B01);
- the C03 checks that passed: budgets, GCL, mean field, projection, boosts,
  `tube_z` advection, blast divergence and inversion, and the fixed vortex's
  physical checks.

The December 9 decision carried forward the following work.

- a C03 rerun under a new freeze after a method change;
- sphere field advection with characteristic transport;
- the jittered and deforming C02 families;
- the deforming B01 windows and other B01 fixtures;
- the stage packets.

The owner prioritized pressure robustness in kinetic-dominated cells.
[Dual-energy measurements](../benchmarks/m2/dual_energy/RESULTS.md#accelerated-64³-vortex-results)
now cover both vortex endpoints. The raw budget and CT128 accuracy limits
still fail. Separate the pressure closure, face solver and timestep comparisons.
[Close record](../tests/reference/m2_close/not-passed-20261209/m2-close.json) ·
[C03 results](../benchmarks/m2/c03/RESULTS.md) ·
[Gate status](galaxy/M2C_GATE_STATUS.md#m2-close-owner-decision-9-december-2026)

**November 26, 2026. M2a is accepted for the serial static 3D geometry
reference.** All 678 workspace selections, 252 analytic mesh comparisons
and 252 irregular and difficult mesh comparisons passed. All 84 inputs gave
byte-identical outputs at one, two and four declared threads. Of 240
reproducibility pairs, 231 passed the strict comparison and nine clustered
pairs had independently certified zero-area contacts. M2b covers spatial
operators on these meshes. M2c covers evolving mesh geometry.
[Acceptance decision](../tests/reference/m2a_static_geometry/acceptance.json) ·
[M2a gate results](galaxy/M2A_FINALIZATION_STATUS.md).

**November 27, 2026. M2b is accepted for the static 3D spatial operators, revision 2.**
The 87 polynomial and rank cases, 74 auxiliary controls and 27 revised Fourier
workflows support this decision. At both refinements all 24 required irregular-mesh
divergence sequences decreased. The original O02 criterion failed and is retained
with its results. [Scoped acceptance](../tests/reference/m2b_static_operators/acceptance.json) ·
[Measured convergence](galaxy/M2B_STATIC_OPERATORS.md).

- [x] M2a. Validate the static `HalfSpaceOracle3` reference on bounded and periodic fixtures up to 512 generators.
- [x] Benchmark accelerated geometry backends against the static reference. The single-threaded comparison covered ten fixtures up to 512 generators. Retain the project motion builder because `meshless_voronoi` 0.7.2 exceeded the near-pair polygon and closure tolerances. [Timings, limits and raw results](galaxy/M2_BACKEND_COMPARISON.md).
- [x] M2c S-CENTROID. Implement prescribed face speeds, cell-volume rates and actual centroid velocities. All 50 independent REANA cases passed. [Measured convergence and raw records](galaxy/M2C_CENTROID_RATES.md#measured-reana-results).
- [x] M2c S-CDOT for the periodic point curl. All 10 independent REANA selections passed. The finest derivative error was 1.21e-9. [Measurements and initialization failures](galaxy/M2C_MOVING_CURL_RESULTS.md).
- [x] Measure the shared-face periodic magnetic mean and Fourier cell-average error. All 42 spatial cases passed those two thresholds. The separately registered cubic Fourier rule passed all 18 fresh cases. The original strict-decrease result remains recorded. [Measurements](galaxy/M2C_MOVING_CURL_RESULTS.md#cell-average-field-and-divergence).
- [x] Validate the shared-face curl derivative on the registered smooth 27-cell deformation. Five matched step sizes showed second-order convergence, including transported potential samples. Two larger intervals changed topology. [Moving measurements](galaxy/M2C_MOVING_CURL_RESULTS.md#moving-polygon-and-magnetic-field-derivative).
- [x] Advance the gas and magnetic field through finite timesteps on smooth prescribed periodic 3D meshes. Five regression tests and 24 physical runs passed their finite-step checks. The 27-cell timestep orders were 1.94–2.07. The 64-cell helix still had 65.9% relative field error. [Measurements and plot](galaxy/M2C_SMOOTH_STEP.md#measured-results).
- [x] Measure the coupled translating magnetic helix at 8³, 16³ and 32³ cells with matched half-timestep runs. The measured spatial order was 2.57 and the finest relative L1 field error was 0.216%. [Measurements, figure and scope](galaxy/M2C_SPATIAL_REFINEMENT.md#spatial-convergence).
- [x] Measure the stationary double-harmonic magnetic field on the same deforming meshes. Spatial order was 3.04, and both finest runs distinguished stationary from translated phase. [Figures and original results](galaxy/M2C_STATIONARY_HELIX.md#measured-laboratory-frame-field).
- [x] Measure predictor and final timestep accuracy at fixed 4³ and 6³ resolution on translating and stationary helices. All 24 fitted orders for the field, potential and coupled state exceeded 1.8 against the refined RK4 reference. [Measurements and historical endpoint comparison](galaxy/M2C_TEMPORAL_REFERENCE.md#measured-temporal-convergence).
- [x] Qualify the S9 nonconstant-gauge checks on periodic product grids. Both magnetic refinement ladders passed, and all eight replays reproduced the original solver bytes and independently verified 1,024 auxiliary-origin updates. [Gauge and origin measurements](galaxy/M2C_NONCONSTANT_GAUGE.md#measured-s9-outcome).
- [x] Validate the separately named shared-face cell-average curl for periodic moving MHD. [Candidate and gates](galaxy/M2C_SHARED_FACE_VALIDATION.md). Closed by the owner on 25 December 2026 with the limit below. This is not a pass of the original criteria.
  **Limit at closing.** On the [localized fields](../benchmarks/m2/paired-divergence/README.md) with irregular cells the registered check **fails** on 16³ to 64³: the field order is 1.785 in one of two cases, and the paired divergence orders are 1.62 to 1.78 where 1.8 is required. It passes on 32³ to 128³ with field errors of 0.34% and 0.39% and orders of 2.09 to 2.34. The original rule, that raw divergence falls at every refinement, still fails there for one of six diagnostics.
  **What this limits.** These fields drop to zero within 0.15 of the box. With 5 cells across that shell (32³) the magnetic error is 9–10%, with 10 cells (64³) it is 2.2–2.4%, and with 19 cells (128³) 0.3–0.4%. Smooth waves pass on 16³ to 64³. The wave over a full period with deforming cells is judged separately below.
  Two [closed magnetic flux constructions](../benchmarks/m2/irregular-edge-flux/README.md) recovered the same cubic cell averages on 8³ and 16³ with different face fluxes. The original three raw divergence measurements increased for both localized potentials. The spatial and moving criteria remain open.
  The original eight localized ladders missed the accuracy and divergence checks on independently verified references at $8^3$, $16^3$ and $32^3$. The compact metric support brought both shared-face finest errors below 10% (8.78% and 9.87%). Their measured orders of 1.210 and 1.225 missed the 1.8 limit, and both still failed strict divergence decrease. On the analytic fields themselves, RMS increased on the first refinement for all three divergence operators and both samplings. The compact shared-face stencil reproduced the affine curl in all 73 eligible finest-grid plateau cells. The cubic candidate reduced the two finest shared-face errors to 5.44% and 5.73%, with orders of 1.464 and 1.455. Both still miss the order and divergence gates. On the same grids, all 12 cell-width-scaled divergence residuals relative to the analytic samples decreased on both refinements. [Cubic comparison](galaxy/M2C_SHARED_FACE_VALIDATION.md#cubic-metric-reconstruction-comparison) · [Matched residuals](galaxy/M2C_SHARED_FACE_VALIDATION.md#matched-divergence-residual-on-the-original-grids). [Compact comparison](galaxy/M2C_SHARED_FACE_VALIDATION.md#compact-metric-support-comparison) · [Plateau check](galaxy/M2C_SHARED_FACE_VALIDATION.md#reproduction-on-the-quadratic-plateau) · [Analytic divergence and sensitivity](galaxy/M2C_SHARED_FACE_VALIDATION.md#divergence-response-on-the-analytic-samples) · [Original ladder verdicts](galaxy/M2C_SHARED_FACE_VALIDATION.md#outcome-of-the-eight-paired-ladders).
  On the separately measured $16^3$–$64^3$ ladders, the two shared-face orders reached 2.084 and 2.056 and the finest errors fell to 1.001% and 1.106%. Cell least-squares and arithmetic-face divergence still increased on the first refinement. Differences relative to the analytic-sample diagnostics decreased on both refinements for all twelve matched series. The strict three-operator divergence requirement and the coupled moving qualification remain open. [Finer-grid measurements](galaxy/M2C_SHARED_FACE_VALIDATION.md#finer-grid-diagnostic).
  The cubic face-moment and Stokes derivatives passed the registered smooth 27-cell controls. The finest scaled Stokes errors were $1.64\times10^{-8}$ with fixed samples and $1.22\times10^{-8}$ with transported samples. [Smooth cubic motion measurements](galaxy/M2C_SHARED_FACE_VALIDATION.md#smooth-cubic-face-moments-and-stokes-derivative).
  Both one-sided Cartesian cubic controls matched 27 face births and 81 positive faces in the rebuilt mesh. The largest scaled Stokes-rate error was $2.46\times10^{-8}$ against $10^{-7}$. [One-sided measurements](galaxy/M2C_SHARED_FACE_VALIDATION.md#one-sided-cubic-stokes-derivative-at-a-cartesian-departure).
  The opt-in cubic Heun solver advanced a nonuniform wave through the 27-cell Cartesian split. The test matched the past-side replay, reconstructed the root checkpoint byte for byte and verified the screened solve with independent cubic face actions. [Coupled control results](galaxy/M2C_SHARED_FACE_VALIDATION.md#coupled-cubic-candidate).
  The same candidate crossed the compact fit cutoff on the irregular moving fixture. Both registered boosts and the magnetic-energy partition comparison passed. The endpoint field and potential temporal estimates fell below order 1.8, and the final potential references differed by more than $10^{-10}$. [Irregular comparison and retained original refusal](galaxy/M2C_SHARED_FACE_VALIDATION.md#certified-irregular-time-and-frame-comparison).
  The separately measured directional-upwind variant passed the nine-case irregular time, frame and partition comparison. Endpoint orders were 1.935, 1.925 and 1.940 for the magnetic field, potential and conserved state. The largest reference difference was $1.79\times10^{-11}$. The passive replay found one legacy donor switch within the archived second-half trace. [Measured temporal repair and its scope](galaxy/M2C_SHARED_FACE_VALIDATION.md#directional-least-squares-upwind-candidate).
- [x] Advance prescribed 3D mesh points and rebuild bounded or periodic Voronoi cells with consistently oriented shared faces. Both rigid lattices (64 and 512 cells), both second-order volume-rate ladders, and the analytic face birth and removal passed. [Implementation, figure and 26 REANA results](galaxy/DYNAMIC_TESSELLATION_3D.md#measured-results).
- [x] Preserve a uniform magnetized fluid through smooth prescribed shear. All six indexed 64- and 512-cell trajectories passed an independent replay. The minimum observed order of the Heun sweep correction was 2.9979 and the largest uniform-state error was $4.40\times10^{-14}$. [Mesh motion, finite-volume checks and original measurements](../benchmarks/m2/motion/README.md)
- [x] Implement and condition static 3D least-squares gradients and curl for irregular cells.
- [x] M2b. Qualify the static curl and independent face-divergence measurements under the preregistered revision 2.
- [x] Validate the static 3D auxiliary interpolation, deposition and curl-adjoint controls.
- [x] Recover the static field with zero and nonzero periodic imposed mean.
- [x] Resume smooth periodic 3D MHD from an accepted step. Four fresh-process restarts reproduced every cell and stage byte for byte across one- and two-thread layouts. [Checkpoint format and measurements](galaxy/M2C_SMOOTH_RESTART.md#measured-results).
- [x] Validate the evolving advective gauge and preservation of the mean field on moving cells. Closed by the owner on 25 December 2026 with the limit below. This is not a pass of the order criterion.
  **Limit at closing.** The gauge terms, the auxiliary origin and the mean field pass on every step. The [comparison of two gauges](../benchmarks/m2/gauge-moving/README.md) with equal starting fields **fails** its order limit of 1.8 in all four cases, with 0.42 to 0.66. In the first version of the test one of four cases failed, with 1.62.
  **What this limits.** On irregular deforming cells the magnetic field depends slightly on the gauge. At 32³ this is less than 0.05% of the wave, against a limit of 2%, but it falls more slowly than first order with the cell size. Finer grids than 32³ were not measured. A likely cause is the part of the added potential that the discrete curl does not see. This was not tested separately.
  The constant gauge and harmonic mean passed independent replay on all 768 stages of the jittered rigid standing wave across three frames. Two 27-cell deforming-mesh controls verified the nonconstant cleaning scalar at both Heun stages for the topological and periodic-metric stencils. The deforming standing wave matched all 12 constant-gauge checkpoints across three frames and four windows, with maximum magnetic-mean drift $5.62\times10^{-15}$ over 6,190 stages, and the periodic product-grid S9 checks passed. Full-period gauge validation on irregular deforming waves remains open. [Rigid-wave evidence](../tests/reference/m2c_oblique_wave/c02-rigid-standing-gauge-audit-20261206/verification.json) · [Deforming stage controls](../tests/reference/m2c_oblique_wave/c02-deforming-nonconstant-gauge-20261206/verification.json) · [Deforming replay and provenance](../tests/reference/m2c_oblique_wave/c02-b01-common-resolved-limiters-20261206/verification.json).
  The [full period on irregular deforming cells](../benchmarks/m2/gauge-moving/README.md) at 8³ to 32³ rebuilt the gauge terms and the auxiliary origin of every step at 8³ and 16³, and the mean field stayed within 2.6e−14 up to 32³. Both comparisons of two gauges **failed** their order limit of 1.8: one of four cases with 1.62, and with equal starting fields all four with 0.42 to 0.66. The largest differences in B at 32³ are 0.014% and 0.048% of the wave, far below the limit of 2%.
  The [nonconstant scalar replay](../tests/reference/m2c_oblique_wave/b01-cleaning-w36-20261214/README.md) checked both Heun stages in window 36 on six 8³ trajectories. Of 1,540 intervals, 1,124 changed the set of Voronoi faces. The maximum absolute error was below 4.24e−22. This one-window check detects missing divergence and damping. The 27-cell controls remain necessary for a frozen radius or source.
  The [nonconstant scalar checks in windows 37–40](../tests/reference/m2c_oblique_wave/b01-cleaning-w40-20261215/README.md) followed all six checkpoint chains through 6,166 intervals, including 4,480 with changes in face keys. Two fits each checked 6,313,984 cell-stage values. The maximum absolute error was below 4.633e−22. The remaining windows and advective terms are open.
  The [S9 auxiliary-grid replay](../tests/reference/m2c_oblique_wave/b01-origins-w40-20261215/README.md) matched the wrapped origin and winding words in 24 sealed endpoints across 6,166 intervals, from the end of window 36 through 40. The independent lifted displacement error stayed below 1.058e−15. These checkpoints constrain cumulative motion. Intermediate origins and the full advective potential are still open.
  [Windows 41–44](../tests/reference/m2c_oblique_wave/b01-cleaning-w44-20261215/README.md) extend the scalar replay from W37 to 12,328 intervals. Both fits passed 12,623,872 cell-stage comparisons each. Positive face keys changed in 8,738 intervals. The [auxiliary frame](../tests/reference/m2c_oblique_wave/b01-origins-w44-20261215/README.md) matched 24 more restart positions, bringing the total to 48 over W37–44. The largest new independent displacement error was below 1.188e−15.
  [Windows 45–48](../tests/reference/m2c_oblique_wave/b01-cleaning-w48-20261215/README.md) extend the scalar replay to 18,492 intervals from W37, with 13,056 changes in face sets. Both fits passed 18,935,808 cell-stage comparisons each. The [S9 origin replay](../tests/reference/m2c_oblique_wave/b01-origins-w48-20261215/README.md) matched all 24 new endpoints, including two positive x crossings with changing signed winding. Full-period acceptance remains open.
  [Windows 49–52](../tests/reference/m2c_oblique_wave/b01-cleaning-w52-20261215/README.md) extend the cleaning comparison from W37 to 24,662 intervals. Both fits passed 25,253,888 cell-stage checks each. The [auxiliary frame](../tests/reference/m2c_oblique_wave/b01-origins-w52-20261215/README.md) matched the 24 new sealed positions and windings.
  [Windows 53–56](../tests/reference/m2c_oblique_wave/b01-cleaning-w56-20261215/README.md) extend the scalar replay from W37 to 30,826 intervals and 31,565,824 cell-stage comparisons per fit. All 24 [auxiliary positions and windings](../tests/reference/m2c_oblique_wave/b01-origins-w56-20261215/README.md) matched the original checkpoints. The full period and opening sensitivity remain open.
  [Windows 57–60](../tests/reference/m2c_oblique_wave/b01-gauge-w60-20261215/README.md) added 12,328 stages and 24 checkpoints. All 16 new comparisons between frames passed at both ends. The maximum new mean-field drift was below 3.886e−15.
  [Cleaning through W60](../tests/reference/m2c_oblique_wave/b01-cleaning-w60-20261215/README.md) checked 36,990 intervals starting at W37. Endpoint face sets changed on 25,990 intervals. Both fits passed 37,877,760 cell-stage comparisons each. All 24 [auxiliary frame endpoints](../tests/reference/m2c_oblique_wave/b01-origins-w60-20261215/README.md) for W57–60 matched the sealed states.
  [Windows 61–64](../tests/reference/m2c_oblique_wave/b01-gauge-w64-20261215/README.md) added 12,328 stages and 24 constant-gauge checkpoints. Both waves reached half a period in all three frames. The maximum new mean-field drift was below 3.765e−15 and all 16 comparisons between frames passed at both ends. At that point 64 more windows remained.
  [Windows 65–68](../tests/reference/m2c_oblique_wave/b01-gauge-w68-20261215/README.md) added 12,320 stages and 24 constant-gauge checkpoints. The maximum new mean-field drift was below 3.763e−15. All 16 new comparisons between frames passed at both ends. At that point 60 more windows remained.
  [Windows 69–72](../tests/reference/m2c_oblique_wave/b01-gauge-w72-20261215/README.md) added 12,320 stages and 24 constant-gauge checkpoints. The maximum new mean-field drift was below 3.649e−15. All 16 comparisons between frames passed at both ends. At that point 56 more windows remained.
  [Windows 73–76](../tests/reference/m2c_oblique_wave/b01-gauge-w76-20261215/README.md) added 12,328 stages and 24 constant-gauge checkpoints. The largest new mean-field drift was below 3.573e−15. All 16 frame comparisons passed at both endpoints. At that point 52 more windows remained.
  [Windows 77–80](../tests/reference/m2c_oblique_wave/b01-gauge-w80-20261215/README.md) added 12,324 stages and 24 constant-gauge checkpoints. The largest new mean-field drift was below 3.958e−15. All 16 frame comparisons passed at both endpoints. Each trajectory needs 48 more windows.
  [Windows 81–84](../tests/reference/m2c_oblique_wave/b01-gauge-w84-20261216/README.md) added 12,328 stages and 24 constant-gauge checkpoints. The largest new mean-field drift was below 3.914e−15. All 16 new rest and boost comparisons passed at both ends of each window. At W84 each trajectory needed 44 more windows.
  [Windows 85–88](../tests/reference/m2c_oblique_wave/b01-gauge-w88-20261216/README.md) added 12,312 stages and 24 constant-gauge checkpoints. The largest new mean-field drift was below 4.312e−15. All 16 new rest and boost comparisons passed at both ends of each window. At W88 each trajectory needed 40 more windows.
  [Windows 89–92](../tests/reference/m2c_oblique_wave/b01-gauge-w92-20261216/README.md) added 12,324 stages and 24 constant-gauge checkpoints. The largest new mean-field drift was below 3.666e−15. All 16 new rest and boost comparisons passed at both ends of each window. Each trajectory needs 36 more windows.
  [Cleaning through W64](../tests/reference/m2c_oblique_wave/b01-cleaning-w64-20261215/README.md) checked 43,154 intervals starting at W37. Endpoint face sets changed on 30,250 intervals. Both fits passed 44,189,696 cell-stage comparisons each. All 24 [auxiliary frame endpoints](../tests/reference/m2c_oblique_wave/b01-origins-w64-20261215/README.md) for W61–64 matched the sealed states.
  [Cleaning through W68](../tests/reference/m2c_oblique_wave/b01-cleaning-w68-20261215/README.md) checked 49,314 intervals starting at W37. Endpoint face sets changed on 34,382 intervals. Both fits passed 50,497,536 cell-stage comparisons each. All 24 [auxiliary frame endpoints](../tests/reference/m2c_oblique_wave/b01-origins-w68-20261215/README.md) for W65–68 matched the sealed states.
  [Cleaning through W72](../tests/reference/m2c_oblique_wave/b01-cleaning-w72-20261215/README.md) checked 55,474 intervals starting at W37. Endpoint face sets changed on 38,562 intervals. The ordered and SVD fits each passed 56,805,376 cell-stage checks. All 24 [auxiliary frame endpoints](../tests/reference/m2c_oblique_wave/b01-origins-w72-20261215/README.md) for W69–72 matched the sealed states, including one periodic crossing.
  [Cleaning through W76](../tests/reference/m2c_oblique_wave/b01-cleaning-w76-20261215/README.md) checked 61,638 intervals since W37, including 42,654 with different endpoint face sets. Both fits passed 63,117,312 cell-stage comparisons each. The 24 new [auxiliary endpoints](../tests/reference/m2c_oblique_wave/b01-origins-w76-20261215/README.md) matched the sealed positions and windings. Intermediate topology and full-period accuracy remain open.
  [Cleaning through W80](../tests/reference/m2c_oblique_wave/b01-cleaning-w80-20261216/README.md) checked 67,800 intervals since W37, including 46,162 with different endpoint face sets. Both fits passed 69,427,200 cell-stage comparisons each. All 24 new [auxiliary frame endpoints](../tests/reference/m2c_oblique_wave/b01-origins-w80-20261216/README.md) matched the sealed positions and windings. The full period and intermediate topology still need verification.
  [Cleaning through W88](../tests/reference/m2c_oblique_wave/b01-cleaning-w88-20261216/README.md) covered 80,120 intervals since W37, including 53,528 with different endpoint face sets. Both fits passed 82,042,880 cell-stage comparisons each. All 24 new [auxiliary frame endpoints](../tests/reference/m2c_oblique_wave/b01-origins-w88-20261216/README.md) matched, but only 15 distinguished the initial-velocity substitution. The full period and intermediate topology remain open.
  [Cleaning through W92](../tests/reference/m2c_oblique_wave/b01-cleaning-w92-20261220/README.md) covered 86,282 intervals since W37, including 57,666 with different endpoint face sets. Both fits passed 88,352,768 cell-stage comparisons each. The 24 new [auxiliary endpoints](../tests/reference/m2c_oblique_wave/b01-origins-w92-20261220/README.md) matched their sealed positions and windings. Each distinguished both velocity controls. These endpoint checks do not certify intermediate topology.
  [Cleaning through W96](../tests/reference/m2c_oblique_wave/b01-cleaning-w96-20261220/README.md) covered 92,438 intervals since W37, including the recovery from W94. Both fits passed 94,656,512 cell-stage checks each. All 24 [new endpoints](../tests/reference/m2c_oblique_wave/b01-origins-w96-20261220/README.md) matched their sealed positions and windings. The full period and physical accuracy remain open.
  The [earlier W10–35 review](../tests/reference/m2c_oblique_wave/b01-early-w35-20261215/README.md) matched all six parents of W36. It verified 40,106 intervals, 29,660 changes to endpoint face keys and 156 auxiliary positions. The W1 damping control and full-period requirement remain open.
  The rounded-chart standing and travelling waves now have exact constant-gauge checkpoint reviews through window twelve in all six frames. The last two windows added 6,168 audited Heun stages with normalized magnetic-mean drift at most $6.20\times10^{-15}$. [Incremental gauge audit](../tests/reference/m2c_oblique_wave/c02-b01-rounded-gauge-incremental-w12-20261206/verification.json).
  All six constant-gauge checkpoint chains now pass through window fifteen. The latest 3,084 predictor and corrector stages have normalized magnetic-mean drift at most 5.28e-15. [Gauge replays through window fifteen](../tests/reference/m2c_oblique_wave/c02-b01-rounded-gauge-incremental-w15-20261207/verification.json).
  [The extended check](../tests/reference/m2c_oblique_wave/b01-gauge-20261214/README.md) verified 52,456 more stages on the original 8³ trajectories. All three standing frames and all three travelling frames reach window 32 of 128. The largest new mean drift was below 6.03e-15. The public checker replays every accepted interval from time zero.
  [Windows 33–36](../tests/reference/m2c_oblique_wave/b01-gauge-w36-20261214/README.md) added 12,328 stages and 24 checkpoints. Every constant-gauge word matched. The largest new normalized mean drift was below 5.48e-15. The nonconstant scalar and full-period checks remain open.
  [Windows 37–40](../tests/reference/m2c_oblique_wave/b01-gauge-w40-20261214/README.md) added 12,332 stages. Every checkpoint offset matched from time zero through 31.25% of a period. Both boost pairs passed for each wave and window. The peak normalized mean drift over the new stages was 5.2599e-15.
  [Windows 41–44](../tests/reference/m2c_oblique_wave/b01-gauge-w44-20261215/README.md) added 12,324 stages. Both boost pairs passed in each wave and window. The maximum new normalized magnetic-mean drift was below 4.255e-15.
  [Windows 45–48](../tests/reference/m2c_oblique_wave/b01-gauge-w48-20261215/README.md) added another 12,328 stages and 16 boost comparisons. The new normalized magnetic-mean drift was below 4.378e−15. After this review 80 windows per frame remain.
  [Windows 49–52](../tests/reference/m2c_oblique_wave/b01-gauge-w52-20261215/README.md) added 12,340 stages and 24 checkpoints. All 16 new boost comparisons passed. The largest new normalized mean-field drift was below 3.959e−15. Each trajectory still needs 76 windows for a full period.
  [Windows 53–56](../tests/reference/m2c_oblique_wave/b01-gauge-w56-20261215/README.md) added 12,328 stages and 24 checkpoints. All 16 new comparisons between frames passed at both ends. The maximum new normalized state difference was below 2.852e−12. Each trajectory still needs 72 windows to reach a full period.
  The [W84 extension](../tests/reference/m2c_oblique_wave/b01-errors-w84-20261216/README.md) checks 504 physical reviews, including all 312 prior measurements. The standing error changed by 0.42 percentage points from the initial field. The travelling error rose between half a period and W84.
  The [W88 review](../tests/reference/m2c_oblique_wave/b01-errors-w88-20261216/README.md) preserves all 504 measurements and adds 24 endpoints in three frames. The travelling error rose by another 0.066 percentage points. The standing error changed by less than 0.001 percentage points.
  The [W92 review](../tests/reference/m2c_oblique_wave/b01-errors-w92-20261216/README.md) preserved all 528 previous endpoints. The standing and travelling errors increased by 0.0009 and 0.073 percentage points respectively. All three raw divergence estimators fell for both waves.
  The [W96 review](../tests/reference/m2c_oblique_wave/b01-errors-w96-20261220/README.md) preserved all 552 previous endpoints across the W94 restart. The standing and travelling errors increased by 0.00125 and 0.07673 percentage points, respectively. All three raw divergence estimators fell again.
  The [coarse physical history](../tests/reference/m2c_oblique_wave/b01-errors-w52-20261215/README.md) starts at 69.26% magnetic error relative to the 0.1 wave amplitude. W52 ends at 68.87% for standing and 68.50% for travelling. Separate the initialization error from subsequent transport before extending the spatial ladder.
  The [advective potential replay in window 40](../tests/reference/m2c_oblique_wave/b01-advective-w40-20261215/README.md) checked both stages on all six paths. The independent velocity, Jacobian, guide and distortion terms gave a maximum corrected potential error below 1.735e−18 over 1,576,960 cell-stage evaluations. Every stage detected omission of the scalar gradient, reversal of the distortion sign and transposition of the Jacobian. The review reuses the physical electromotive source, donor and screened correction.
  A [separate W40 transport replay](../tests/reference/m2c_oblique_wave/b01-donor-w40-20261215/README.md) recovered 300 faces from exact bisectors and matched the linear donor at all 3,080 stages to within 7.425e−16. Reversal, omitted limiting and generator motion each failed the comparison at every stage.
  In the same window the [independent screened equation](../tests/reference/m2c_oblique_wave/b01-screen-w40-20261215/README.md) had relative residual below 8.597e−12. A [separate vector calculation](../tests/reference/m2c_oblique_wave/b01-flux-w40-20261215/README.md) checked 9,584,748 moving-face evaluations with maximum absolute electromotive and induction errors below 2.242e−14 and 3.438e−13 respectively. These measurements cover smooth states in one window. The [geometric derivative](../tests/reference/m2c_oblique_wave/b01-moving-w40-20261215/README.md) agreed to within 1.182e−16 across 46,637,896 edge evaluations. Full-period qualification remains open.
  A [direct magnetic reconstruction](../tests/reference/m2c_oblique_wave/b01-direct-w40-20261215/README.md) recovered both stages from the supplied gas and geometry across all 1,540 W40 intervals. The largest field discrepancy was below 2.221e−16. Removing the screened contributions or doubling the second one was detectable in every interval. This checks each interval separately.
  A [coupled replay](../tests/reference/m2c_oblique_wave/b01-gas-w40-20261215/README.md) independently reconstructed the gas predictor as well. Across 1,540 intervals the maximum gas error stayed below 5.56e−15 and the field error below 2.23e−16. The omission of the volume correction was measurable in 512 predictors and no correctors at the registered threshold.
- [x] Qualify prescribed periodic motion (M02). Six smooth shear trajectories and 54 localized transient-face paths passed their geometric and flux comparisons. [Registered scope and workflow evidence](../tests/reference/m2_prescribed_motion/20261129-m02.json)
- [x] Qualify one-box vector-potential transport (F01). Closed by the owner on 23 December 2026: 20 of 24 strict ladders passed. The four families on fixed or rigid Cartesian cells keep their failed verdicts, because two of the divergence estimators vanish there in exact arithmetic and only measure rounding. No limit changed. [Closure](../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/f01-closure.json). On the fixed jittered mesh with seed 2026112701 the magnetic error fell from 0.8051 at 8³ to 0.0400 at 32³. Its dimensional divergence RMS increased on the first refinement. Endpoint replays on the 16³ deforming mesh identify transport of the centroid potential as the largest contribution to the magnetic error. F02 and full coupled crossings depend on F01. [Physical measurements and diagnostic replays](../benchmarks/m2/advection/EVOLUTION.md#why-the-divergence-comparison-fails)
  The compact-slope and quadratic-face variants lowered fixed-mesh field errors at 8³ and 16³. Both variants missed the divergence requirement on this pair. [Compact slope](../benchmarks/m2/advection/COMPACT_DONOR.md#fixed-mesh-comparison) · [Quadratic face](../benchmarks/m2/advection/QUADRATIC_FACE_TRANSPORT.md#measured-fixed-mesh-result)
  The compact upwind point profile reduced the 16³ field error from 0.234 to 0.068. The cell least-squares and limited-face divergence decreased on refinement. Mean-face divergence increased from 1.921 to 2.089. [Fourier audit and physical pilot](../benchmarks/m2/advection/COMPACT_UPWIND_POINT.md#measured-fixed-pair)
  The blended upwind profile passed 53 controls and reduced the 16³ fixed jittered field error to 0.030. The next gate is strict decrease in all three divergence measures across the 8³–16³ pair. [Frozen decay and paired crossing](../benchmarks/m2/advection/BLENDED_UPWIND_POINT.md#first-verified-crossings)
  The full 72-case F01 plan is prepared and independently checked. The staged 8³–16³ deforming pair reached 0.027 field error at 16³ with matching geometry and timestep histories. Mean-face divergence rose by 1.72%, holding the 32³ deforming case. [Staged inputs](../benchmarks/m2/advection/BLENDED_UPWIND_POINT.md#prepared-f01-matrix) · [Deforming results](../benchmarks/m2/advection/BLENDED_UPWIND_POINT.md#first-deforming-comparison)
  The low-dissipation profile passed 57 controls and the full fixed seed-2026112701 zero-background ladder. The 32³ field error was 0.563%, with order 2.64 and decreases in all three divergence measures. The 8³–16³ deforming pair passed its first refinement. All 12 irregular fixed or rigid full ladders passed strict refinement. The four Cartesian fixed or rigid families passed a separately registered roundoff diagnostic. Three full deforming ladders passed strict validation. Their 32³ field errors were 0.286–0.400%, with orders 2.85–2.97. [Strict and roundoff evidence](../benchmarks/m2/advection/LOW_DISSIPATION_POINT.md#measured-first-refinements) · [Cartesian decisions](../benchmarks/m2/advection/CUBIC_DIVERGENCE.md#measured-32-diagnoses)
  Five finest deforming crossings reached the original two-hour limit. Their separately named four-hour continuations used the same scientific inputs, reached time 1 and passed, so all eight deforming ladders passed strict validation. [Continuation receipts](../tests/reference/m2c_one_box_transport/low-dissipation-point-v1/walltime-recovery)
- [x] Record the scoped F01 qualification `openmhd-f01-periodic-kinematic-low-dissipation-v1` (owner decision, 1 December 2026). All 20 strict ladders and the four Cartesian roundoff diagnostics passed. The registered strict F01 gate stays open, and the four Cartesian strict verdicts remain failed. [Scope and evidence](../benchmarks/m2/advection/LOW_DISSIPATION_POINT.md#scoped-f01-qualification)
- [x] Qualify F02 compact-field transport for the named periodic characteristic profile. All 144 case reviews and 48 three-resolution ladders passed. Sphere orders were 3.008–3.183, and all 36 tube families decreased on both refinements. [Qualification](../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-qualification.json) · [Current and original campaigns](../benchmarks/m2/advection/COMPACT_FIELDS.md#scoped-characteristic-qualification)
- [x] Qualify the registered C01 periodic uniform-state suite. Independent reviews passed six smooth trajectories and the 69-cell transient-face trajectory through all 319 intervals. All six oblique face permutations passed. [C01 coupled stage review and measured results](galaxy/M2C_C01_STAGE_REVIEW.md#scoped-c01-qualification)
- [x] Establish the analytic travelling and standing oblique Alfvén wave references for C02. Ten independent controls passed, and both wave exports resolve centroid and cell-average fields at four times. Independent cell geometry and Fourier averages now cover every regular and jittered grid from $8^3$ through $64^3$. The finest jittered reference contains 2,070,686 shared faces. The full-period coupled runs follow F01, F02 and C01. [Reference equations and measured values](../benchmarks/m2/alfven/README.md#measured-analytic-references).
- [x] Pass the full-period C02 wave accuracy gate. On 26 December 2026 the [C4 matrix](../benchmarks/m2/deforming-ladder/c4/README.md) passed for all twelve families. Errors at 64³ are 0.170–1.958% with orders 2.516–2.934. The eight fixed and rigid families also pass C3. C4 decides the four prescribed deforming families under the second amendment. The [paired divergence tests](../benchmarks/m2/deforming-ladder/c4/DIVERGENCE.md) pass. The raw rule fails in eight families. This result leaves the earlier failures and untested motions outside its scope.

  **Earlier profiles.** The screened residual-correction variant passed the regular fixed travelling ladder at cap $T/(16N)$ with order 2.444 and 64³ magnetic error of 1.658% against the 2% limit. The original compact profile reached 2.254% and its verdict remains in the archive. The separately named mesh-scaled residual correction passed the regular fixed standing ladder at the same cap, with order 3.098 and 64³ magnetic error of 0.2318%. [Passing fixed standing ladder](../tests/reference/m2c_oblique_wave/c02-slurm-regular-standing-ladder-20261205/verification.json). The regular and jittered 16³ first intervals and 26 coarse endpoints passed independent physical review. At $32^3$, the regular fixed standing and rigid travelling waves and both jittered fixed waves also passed independent physical review. The jittered fixed standing and travelling endpoints measured 6.16% and 13.96% magnetic error, respectively. The first standing and travelling deforming windows passed the 256-to-512 and 512-to-1,024-step comparisons. Both coarse second-window runs passed their independent reviews through $T/64$. Both 514-interval second-window runs passed independent review. Both 258-to-514-interval comparisons passed. The higher of the two scaled face-exchange differences was $1.794\times10^{-6}$ against $10^{-4}$. Both 1,026-interval runs passed independent review of all 3,099 required face samples. Both 514-to-1,026 comparisons passed, with a largest scaled face-exchange difference of $1.592\times10^{-6}$. [Finest second-window comparisons](../tests/reference/m2c_oblique_wave/c02-deforming-second-window-finest-pairs-20261204/verification.json). [Both 1,026-interval reviews](../tests/reference/m2c_oblique_wave/c02-deforming-second-window-1026-20261204/verification.json). [Standing second-window pair](../tests/reference/m2c_oblique_wave/c02-deforming-standing-second-window-pair-20261204/verification.json) · [Travelling second-window pair](../tests/reference/m2c_oblique_wave/c02-deforming-travelling-second-window-pair-20261204/verification.json). [Both 514-interval reviews](../tests/reference/m2c_oblique_wave/c02-deforming-second-window-514-20261203/verification.json). [Measured waves](../benchmarks/m2/alfven/README.md) · [Passing fixed travelling ladder](../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/regular-fixed-travelling-ladder/verification.json).
  The [six window-36 replays](../tests/reference/m2c_oblique_wave/b01-translated-w36-20261214/README.md) reproduced the independent reports across 1,540 intervals. Moving the search bins with the boost reduced review of the two strongest boosts from about 155 to 14 minutes each. The native integration was unchanged.
  The [switching-clock comparison on moving cells](../benchmarks/m4/moving-bins/owners/scaling/evolved/README.md) passed ten runs through t = 1/512 on 8³–32³. Single rounding of the periodic product-cell volume resolved the 32³ geometric stop. The volume-weighted RMS field error fell from 0.01674 to 0.000178 with refinement. The local limited divergence first increased, while the discrepancy from the same operator applied to exact moving-cell averages fell at each refinement. This covers 0.73% of a period with fixed incidence.
  The separately measured projected half-jump variant passed independent physical reviews after 257 steps at $16^3$. Its full-period magnetic errors fell from 48.48% to 30.08% for the standing wave and from 64.70% to 43.84% for the travelling wave. The finer rigid jittered endpoints remain open. [Full-period measurements](../tests/reference/m2c_oblique_wave/c02-projected-half-jump-full16-20261206/verification.json).
  The $32^3$ half-jump windows passed the bounded physical checks. Total normalized magnetic error fell by 3.12% for standing and 8.54% for travelling, below the 15% threshold for continuation. [Standing result](../tests/reference/m2c_oblique_wave/c02-half-jump-window32-20261206/standing.json) · [Travelling result](../tests/reference/m2c_oblique_wave/c02-half-jump-window32-20261206/travelling.json).
  The rigid rest-frame path reproduced the full $8^3$ standing wave and its checkpoint restart across both Newton nodes. On the common calibrated binary, independent physical reviews passed the $8^3$ and $16^3$ standing and travelling waves. The $16^3$ endpoints had 48.48% and 64.70% relative magnetic L1 error, respectively, after 257 steps. The $32^3$ standing continuation passed the partial bounds through step 34. Job 835 began the $32^3$ travelling continuation after the four- and eight-worker runs produced byte-identical scientific output and step-four checkpoints. The finer full-period endpoints and spatial verdict are pending. [Standing checkpoint and calibration](../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/calibration.json) · [Full $16^3$ travelling period](../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/travelling16-period.json) · [$32^3$ travelling checkpoint and eight-worker admission](../tests/reference/m2c_oblique_wave/c02-rigid-rest-segment-20261206/travelling32-eight-worker-admission.json).
  Both common-executable fixed jittered ladders passed the $8^3$–$64^3$ full-period checks. The measured standing and travelling orders were 2.465 and 2.652, with finest magnetic errors of 1.164% and 1.719%. [Independent fixed jittered ladders](../tests/reference/m2c_oblique_wave/c02-fixed-jitter64-period-recovery-20261206/common-binary-ladders.json).
  Both regular rigid ladders passed the same registered spatial thresholds. The standing and travelling orders were 2.738 and 2.613, with respective $64^3$ magnetic errors of 0.748% and 1.423%. These are full-period results for the projected-initial rest-frame executable. [Regular rigid ladder decisions](../tests/reference/m2c_oblique_wave/c02-regular-rigid-full-period-ladders-20261206/verification.json).
  As of 8 December no named configuration had passed every C02 family. The residual-correction profile failed the regular fixed standing ladder (2.102%, order 1.560). The projected-initial profile passed both regular fixed ladders on 8 December 2026 (64³ errors 0.169% and 0.991%, orders 2.907 and 2.702). It has no recorded failure. [C02 family matrix](galaxy/M2C_GATE_STATUS.md#c02-family-matrix)
  The rigid jittered $64^3$ standing and travelling periods continued from the reviewed two-step calibrations on Newton (segment jobs 1431 and 1428). Calibration projected 146 and 120 hours of native time against the 12-hour planning envelope. The resource declaration was revised before launch. The final time, cap and thresholds are unchanged. [Launch records](../tests/reference/m2c_oblique_wave/c02-rigid-jitter64-averaged-period-20261207/release.json)
  With projected-initial, the jittered fixed periods passed independent physical review at $8^3$–$32^3$. The $32^3$ errors were 1.989% (standing) and 10.32% (travelling). On 8 December 2026 the four jittered $64^3$ chains were stopped at the scoped close, with verified checkpoints at 3.3–7.6% of the period. [Jittered fixed periods](../tests/reference/m2c_oblique_wave/c02-jitter-fixed-projected-20261208/verification.json) · [Stopped chains](../tests/reference/m2c_oblique_wave/m2c-scoped-close-20261208/stopped-chains.json)
- [x] Record the scoped C02 qualification `openmhd-c02-regular-fixed-rigid-projected-initial-v1` (owner decision, 8 December 2026). The regular fixed and rigid standing and travelling ladders passed with `compact-cell-averages-projected-initial-v1` on one executable. Their finest-three orders were 2.61–2.91 and their $64^3$ errors 0.169–1.423%. The strict C02 gate, the jittered and deforming families and B01 beyond the fixed and rigid pairs stay open. [Scope and carried-forward items](galaxy/M2C_GATE_STATUS.md#scoped-close-owner-decision-8-december-2026)
- [x] Validate shared swept volumes against rebuilt cell volumes, including a face birth, and certify the independent 108-case transient-face geometry reference. [Swept-volume measurements and vertex controls](galaxy/M2_BACKEND_COMPARISON.md#geometric-conservation-through-a-flip).
- [x] Enclose the time-integrated area of the transient face on all 108 registered mesh paths. [Clipped face snapshots, area measurements and remaining flux gates](../benchmarks/m2/events/AREA.md#measured-exposure).
- [x] Bound the mass transported through that face on all 54 periodic paths. The widest enclosure was 0.0981% of its lower bound, and 18 paths reversed the signed transport. [Mass measurements and flux directions](../benchmarks/m2/events/MASS.md#measured-mass-transport).
- [x] Locate the birth and death of the specified transient face from five moving generator trajectories. All 216 root brackets on 108 paths matched the independent reference. [Measured contact times](../benchmarks/m2/events/CIRCUITS.md#measured-contact-times).
- [x] Check the complete set of moving image planes for all 69 cells on 108 bounded and periodic paths. The transient-face neighbour survived in both orientations on every path. [3D image map and independent counts](../benchmarks/m2/events/PLANES.md#measured-plane-choices).
- [x] Resolve prescribed mass, momentum, energy and induction flux through the transient face on all 54 registered periodic paths. At all three event widths the measured surface-flux error decreased on both refinements for every shift and axis permutation. The uniform-clock control missed the short contact, and the single-interior-sample control failed the exposure limit. [Shortest events and controls](../benchmarks/m2/events/EXCHANGE.md#measured-response-to-a-missed-or-undersampled-contact) · [Wider events and original measurements](../tests/reference/m2_event_bin_comparison/d55c15ed72/wide-paths/index.json)
- [x] Validate coupled moving-face MHD fluxes and magnetic evolution on [registered 27-cell paths](../benchmarks/m4/topology-clocks/RESULTS.md) and the [69-cell transient](../benchmarks/m2/events/COUPLED.md#complete-nonlinear-trajectory). On the 69-cell nonlinear trajectory, both refinement pairs (319 to 635 and 635 to 1,147 steps) passed for all eight conserved flux channels and the final gas and magnetic states. On the finer pair the largest scaled flux difference was $1.70\times10^{-8}$ against the $10^{-4}$ limit. The finest run bounded the transient face's whole-trajectory integrated-area error by $1.97\times10^{-7}$.
- [x] Establish convergence over repeated nonlinear changes on larger irregular meshes and full-period coupled waves. Include field transport and independently checked contact exposure before broad qualification. Closed by the owner on 24 December 2026 with one failed limit on record: the largest divergence in a single cell, which the exact solution misses too on the same cells. No limit changed. [Closure](../benchmarks/m2/flow-mesh/closure.json).
  The [independent P28 census](../benchmarks/m2/events/COUPLED.md#independent-p28-census-and-exposure) matched 246 face components on the 69-cell guarded trajectory. The transient-face area error bound was below 1.975e−7 on both finer levels. This control contains one short-lived face.
  A separate [128-cell nonlinear trajectory](../benchmarks/m2/events/TWO_CONTACTS.md#measured-convergence-on-this-trajectory) passed all three levels with two independently enclosed transient contacts. Gas and magnetic endpoint differences both decreased. The finer pair had scaled flux differences below 9.041e−9. General state-dependent changes and full-period waves remain open.
  A [strong Alfvén wave](../benchmarks/m2/flow-mesh/README.md) crossed one full period at 8³, 16³ and 32³ on displaced cells that follow the gas. At 32³ the field error is 0.95% with order 2.7, over 220,000 faces appeared, and all limits on accuracy, budgets and contacts passed. The check as a whole failed: one divergence estimator reaches 1.6e-2 in a single cell against 1e-2. The exact solution reaches 1.7e-2 on the same cells.
- [x] Reconstruct the accepted gas update and induction targets from per-face physical fluxes and the geometric conservation correction on two smooth deforming steps. The maximum error across eight components was $1.39\times10^{-17}$. [Measured face exchanges](galaxy/M2C_PHYSICAL_FACE_LEDGER.md#measured-fluxes-on-a-deforming-mesh).
- [x] Implement the opt-in periodic midpoint-frozen motion law and its private trial boundary. A 27-cell moving slab committed the reviewed state and preserved its uniform MHD primitives within $6.44\times10^{-15}$. Sharing endpoint geometry reduced the matched test from 188.57 to 112.85 native seconds. The finer temporal cases reached the event-cloud limit at the second macro step. State-dependent convergence remains open. [Measured midpoint controls](../benchmarks/m2/c03/README.md#state-dependent-mesh-motion) · [Temporal replay](galaxy/MIDPOINT_FROZEN_MESH_MOTION_SPEC.md#6-uniform-slab-temporal-control).
- [x] Pass the uniform midpoint slab temporal order gate for the rounded-endpoint profile. All five independently reviewed refinements passed. The minimum measured lower order was 1.99958 against the registered 1.8 bound, and the finest endpoint error was bounded by $4.33783\times10^{-12}$. [Clock audit and comparator](galaxy/MIDPOINT_FROZEN_MESH_MOTION_SPEC.md#rounded-endpoint-motion-comparator) · [Complete REANA evidence](../tests/reference/m2c_oblique_wave/c02-midpoint-rounded-ladder-20261203/verification.json).

**Gate:** 3D field advection, blast and vortex; quantitative conservation and uniform-boost tests.
On 8 December 2026 the owner scoped C03 to the scoped C02 (regular fixed or rigid meshes, `compact-cell-averages-projected-initial-v1`) and froze its limits and costed run plan. The campaign ran on 8–9 December with no threshold or run changed, and **failed**: the sphere advection order, the blast and vortex $64^3$ accuracy and spectrum, and the rigid rest vortex positivity miss their frozen limits. The fixed $64^3$ vortex reached $t=1$ with every physical check passing. An owner-approved replay traced the vortex failure to numerical internal-energy loss in a kinetic-dominated cell, not a rigid-motion defect. [C03 results](../benchmarks/m2/c03/RESULTS.md) · [Frozen C03 gate](../benchmarks/m2/c03/FREEZE.md)
**Verdict: not passed.** On 9 December 2026 the owner closed M2 without accepting this gate. [Close record](../tests/reference/m2_close/not-passed-20261209/m2-close.json)

The 12 December [Drift recovery](../tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json)
passed the six checks on regular fixed and rigid-rest grids. The original
method retains its failure record. For [#9](https://github.com/arm2arm/openmhd-rs-/issues/9),
the [archived midplanes](../benchmarks/mhd-archive/README.md)
supply blast and vortex measurements. The [inclined tube](../benchmarks/m2/inclined-tube/RESULTS.md)
passed the short transport and joint boost controls at 16 × 16 × 32.
Its discrete initial field has 84.95% of the continuum magnetic energy.
All [three full crossings](../benchmarks/m2/inclined-tube/RESULTS.md#one-full-crossing)
passed their engineering checks. At half a crossing the fixed-grid
energy ratio was 0.9988 against about 0.8518 from
[Figure 15](../benchmarks/m2/inclined-tube/FIGURE15.md).
In the [six-profile comparison](../benchmarks/m2/inclined-tube/faces/RESULTS.md#half-a-box-crossing)
compact reconstruction gave 0.8550 but the axial ratio was 38%
above the printed value. None matched both quantities.
The [first 64 steps of the induction budget](../benchmarks/m2/inclined-tube/faces/induction/RESULTS.md)
reproduce the original six histories byte for byte after removing
the new records. Compact lost 2.64% of its initial magnetic energy,
almost entirely in the face update. Screened lost 2.54%, with 99.42%
of the loss between the target and the recovered curl field.
The [source panels and 495 path vertices](../benchmarks/m2/inclined-tube/figure-15/README.md)
preserve all visible curves. With the [rectangular transform](../benchmarks/m2/inclined-tube/rectangular/RESULTS.md)
all 27 snapshots matched the iterative solver at N = 16.
The N = 32 seed retained 93.59% of the continuum energy.
At t = 1/16 the fixed-grid translation error fell by 20.76%, but
the measured energy and axial ratios were 0.999860 and 0.000518
against 0.983916 and 0.001117 in Figure 15. All three raw RMS
divergences increased. The [full N = 32 crossing](../benchmarks/m2/inclined-tube/rectangular/full/PROTOCOL.md)
passed 23 preliminary checks. The [fixed-grid run](../benchmarks/m2/inclined-tube/rectangular/full/FIXED.md)
retained 99.89% of its initial magnetic energy at t = 1 against
92.08% in the printed curve. All ten measurements fell outside
the stroke intervals. The [three N = 32 runs](../benchmarks/m2/inclined-tube/rectangular/full/README.md)
passed their engineering checks. The rigid comoving grid retained
99.99991% of its initial magnetic energy. The joint boost changed the scaled
magnetic field by 3.19 × 10⁻¹⁴ in mean vector norm.
The [direct transport control](../benchmarks/m2/inclined-tube/transport/README.md)
prescribed the gas velocity and retained 81.98% at N = 32 after one
crossing, with zero measured axial field. In the short N = 16, 32, 64
series the mean magnetic translation error fell on both clocks, while
its relative RMS rose and then fell. A [paired replay](../benchmarks/m2/inclined-tube/frozen/README.md)
kept the same gas trajectory and face fluxes. At N = 16 after one
crossing the corrected field retained 99.80% of its starting energy,
versus 52.36% without the induction correction. Removing the correction
moved both measures farther from the visible fixed-grid curves at the
common short time at N = 16 and 32. The [two-pass weight sweep](../benchmarks/m2/inclined-tube/weights/README.md)
found no weight that improved both quantities on either short grid.
At N = 32 and t = 1/16, λ = 8 retained 98.370% inside the printed
stroke, while its axial ratio fell 87% below the printed estimate.
The [increment comparison](../benchmarks/m2/inclined-tube/weights/passes/README.md)
also found a strong dependence of the second increment's effect on
the weight. A [paired face comparison](../benchmarks/m2/inclined-tube/face-replay/README.md)
at N = 16 retained 97.645% after one crossing when Compact sampled
Drift's magnetic field, and 76.497% when it sampled its own curl on
the same gas history. Evolving the gas with Compact changed that
fraction by less than 9 × 10⁻⁸. At N = 32 and t = 1/16 Compact's
energy entered the printed stroke while its axial ratio was 78%
high. The [face selection test](../benchmarks/m2/inclined-tube/recovery/face-zones/README.md)
found opposite contributions from the rim and exterior during
projection. With Local [only on the rim](../benchmarks/m2/inclined-tube/recovery/rim-history/README.md),
the N = 32 axial ratio stayed above the N = 16 ratio at 12/1024
and 13/1024 of a crossing. Energy and translation errors fell
relative to Local, but all three divergence estimates grew on
both grids. These replays used the same Drift gas history.
With [gas feedback](../benchmarks/m2/inclined-tube/recovery/rim-coupled/README.md)
the final fine-minus-coarse axial difference was +23.443 millionths
for the rim rule and −5.064 millionths for Local on every face.
The three divergence penalties persisted. The two intervals used
the known radius and a common initial gas history.
The [regional measurements](../benchmarks/m2/inclined-tube/recovery/rim-divergence/README.md)
locate 79–83% of the limited-face increase at the rim on the
fine grid. The other two operators have smaller errors at the rim
and larger errors elsewhere.
Agreement with Figure 15 remains open.

The [gas-driven blast](../benchmarks/m2/c03/live-blast/RESULTS.md)
passed all six runs through t = 0.02, including boosts and exact
midpoint restarts. On 8³ and 16³ the moving planes changed cell
volumes by up to 8.34% and 10.92%. Relative to fixed sites, the
magnetic-vector L₁ difference from the matched CT solution fell
by 4.13% and 3.69%. All three raw RMS divergences rose at 8³.
At 16³ only the limited-face measure rose, by 8.19%. Connectivity
stayed fixed. The hot fraction halved from 1/64 to 1/128, so these
two grids do not establish a convergence order.
The [second CT clock](../benchmarks/m2/c03/live-blast/clocks/RESULTS.md)
gave a 3.6900% reduction at 16³, compared with 3.6922% on the
original clock. The 8³ donor-cell control gave a 2.50% reduction.
With [512 synchronized steps](../benchmarks/m2/c03/live-blast/clocks/RESULTS.md#halving-the-openmhd-rs-step)
at 16³ the two reductions were 3.7413% and 3.7390%. All three
midpoint restarts matched exactly. Raw limited-face RMS divergence
was still 8.16% higher with moving planes.

## M3 — Hybrid MPI + Rayon (3–6 weeks)

**November 28, 2026. The global-timestep MPI + Rayon reference passed its one-node layout comparisons.**
Scientific files matched the serial reference byte for byte in 21 families at one, two and four MPI ranks.
The regression builds also passed 510 ordinary Rust tests, 9 scientific-example tests and ten release-scale mesh motion tests.
[Strong and weak scaling](M3_PARALLEL_RESULTS.md) · [Execution and Slurm commands](PARALLEL_HPC.md).

The follow-up compared 21 families through eight MPI ranks and 16 Rayon threads on one REANA node. All 126 fixed-input comparisons and three larger serial/parallel pairs reproduced their scientific outputs. A separate 48-case comparison measured the same direct-gravity force kernel with MPI/OpenMP and MPI/Rayon. [Measurements and replay](M3_SINGLE_NODE_EXTENSION.md).

- [x] Partition persistent cell IDs in weighted Morton order and rebalance 3D geometry using clipping work from the preceding epoch.
- [x] Add opt-in weighted Peano–Hilbert rank ownership for the supported mesh, field, planar and gravity kernels. [Comparison](M3_CURVE_COMPARISON.md)
- [x] Exchange full geometry and state halos at global stages, including vector potential, cleaning scalar and mesh velocity.
- [x] Compute each shared-face flux on one owner and apply equal-and-opposite updates in a stable order.
- [x] Run face, cell and pair kernels with one Rayon team per rank and MPI calls on the initializing thread.
- [x] Write rank-level work and exchange records, and restart the 2.5D MHD and gravity states on a different rank layout.
- [x] Compare one-, two- and four-rank scientific output and measure preliminary strong and weak scaling on REANA.
- [x] Exchange 3D shared-face magnetic, ALE and swept-mesh rows with subscribing ranks and verify the single-node full/sparse comparisons. [Sparse halo measurements](M3_SPARSE_HALOS.md).
- [x] Run indexed periodic clipping with MPI rank ownership. Nine one-node layout comparisons matched their serial files byte for byte, including periodic wrapping and empty ranks. [Indexed geometry and timings](PARALLEL_HPC.md#indexed-periodic-tessellation).
- [x] Distribute the geometry catalogue and the remaining globally gathered stages, and measure inter-node performance on Slurm. Closed by the owner on 25 December 2026 with the limit below.
  **Limit at closing.** The work on cells, fits, curl, face fluxes and the projection solve is divided, and inter-node performance is measured on up to 8 nodes. Three things are not distributed. Every process stores the gas and magnetic state, and position, volume and centroid of all cells. Every process also balances the swept volumes over the edges of the whole mesh. Near faces apply to the methods of the wave ladder; other methods keep all faces. Full distribution is [listed as later work](#later-work-on-distribution).
  [Scaling over 1–8 nodes](../benchmarks/m3/node-scaling/README.md) measures the inter-node part. The final states match bit for bit on every node count. Rank-owned TreePM is 5.4 times faster on 8 nodes than on one at 256³, and 1.67 times faster on 8 than on 4 at 512³. The moving 64³ MHD wave gains 2.1–2.4 times on 8 nodes and little beyond 4, because every rank still stores the whole mesh. The distributed geometry catalogue remains open.
  [Faces of own cells](../benchmarks/m3/own-faces/README.md) and [even shares of the fits](../benchmarks/m3/even-fits/README.md) continue this for the 64³ wave with deforming cells. Processes keep the polygons of their own faces only, so the largest process on 8 nodes needs a third less memory. One interval now takes 287 s on 8 nodes and 569 s on 2. The states match bit for bit. Every process still stores the state, all cells, and the area, normal, centroid and covariance of all faces.
  A group of steps with deforming cells [no longer keeps its starting state](../benchmarks/m3/light-start/README.md). The largest process needs 12.7 instead of 16.4 GB on 8 nodes and 20.2 instead of 27.4 GB on 2, with the same bits.
  Processes now [keep only the faces near their own cells](../benchmarks/m3/near-faces/README.md). The same case takes 235 instead of 285 s on 8 nodes, and the largest process needs 5.9 instead of 12.7 GB. States, errors and divergences are the same. Every process still stores the state, and position, volume and centroid of all cells.
  **What this limits.** The part of the memory that does not shrink with more processes is about 3 GB per process at 64³ with deforming cells, from the runs on 2 and 8 nodes. Scaled with the number of cells, 128³ needs about 50 GB per process on 8 nodes with two processes each. 256³ needs about 440 GB on 12 nodes with one process each, or 560 GB on 8 nodes. That exceeds nodes with 360 GB but fits larger ones. These are estimates, not measurements.
  The [shared wave solve](../benchmarks/m2/shared-solve/README.md) measures one 64³ wave interval on two Slurm nodes. Ranks divide the linear solve, the Voronoi cells, their faces and the curl operators. An interval on irregular deforming cells fell from 2,770 s with the registered solver on 24 cores to 798 s on 92, and on fixed cells from 1,955 to 349 s. States were byte-identical on one to eight ranks at 16³. Each rank still stores the complete state and geometry, so memory does not shrink with more nodes.
  [MPI restart](../benchmarks/m3/restart/README.md) distributes replay of pending ticks and compares all native bytes on one reader. In the 8³ Lloyd shear, the median time to resume and finish on 96 ranks fell from 125.46 to 26.09 s. Both 8 → 96 and 96 → 8 ranks matched serial across 14 updates. The synchronized state remains replicated.
  [Restart geometry](../benchmarks/m3/restart/geometry/README.md) assigns each irregular clip and face solve to one rank. On 96 ranks each rank clipped five or six of 512 cells and solved 42 or 43 of 4,061 faces. The serial comparison passed on both MPI builds. Polygon metrics, the geometry catalogue and static stencil fits remain replicated.
  The [operator measurements](../benchmarks/m3/operator-faces/README.md) show that sharing the accepted face data removes 4,061 extra metric slots per rank during drifts and reopenings on the 8³ case. After validation, ranks read a median of 90.4% of the faces on eight ranks and 38.6% on 96. This overlap limits the benefit of storing only the metrics used locally.
  [Owner-limited magnetic slopes](../benchmarks/m3/owner-slopes/README.md) reduced drift fits by 43.9% on eight ranks and reused 5,979 static fits during three 8³ reopenings. The six MPICH continuations matched serial. Across four REANA pairs per layout, median advance time fell 25.0% on eight ranks and rose 3.4% on four ranks with two workers each. The order dependence prevents a general speedup claim. Distributed geometry, the full static parent, common clocks and multi-node qualification remain open.
  [Moving support checks](../benchmarks/m3/swept-cover/README.md) keep every possible contact with exact periodic distances. Across three 8³ reopenings the tighter search reduced candidate visits from 158,382 to 52,860. Median proof time fell 52.9% at four ranks and 44.2% at eight ranks on REANA. The full site and velocity lists remain replicated.
  [Trajectory halos](../benchmarks/m3/trajectory-halo/README.md) matched the full search for every owner on five layouts, including two empty ranks. At 32³ on eight ranks the largest search index held 10,400 of 32,768 trajectories (31.74%). Six coupled continuations reproduced the serial tick histories and checkpoints. The accepted catalogue and velocity map are still replicated, and two-node scaling remains open.
  [Six rounds per layout](paper/AI_NATIVE_METHODS_DRAFT.md#53-separating-magnetic-reconstruction-from-the-neighbour-search) balanced execution order in two later experiments. The median paired time change from owner slopes alone was −1.9% at 4 × 2 and +2.1% at 8 × 1. The tighter search shortened all twelve comparisons with owner slopes. One allocation per study and layout limits the timing conclusions.
  [Owner clock and face assignments](../benchmarks/m3/clock-caps/README.md) preserved all twelve per-tick histories and final checkpoints. With eight ranks at 8³, three reopenings avoided 104,832 bytes of CFL packets and 14 drifts reused 56,854 face assignments. A single owner veto restored the original limit exchange on two and four ranks. The full graph, accepted geometry and parts of synchronized stepping still require global data.
  [Motion indices](../benchmarks/m3/motion-indices/README.md) store only the local or imported row positions, using whichever of a sorted list and a ranked bitmap has the smaller payload. Peak index storage fell from 18,292 to 1,272 bytes on eight ranks at 8³. All six continuations preserved the checkpoints. The geometry and velocity catalogues remain global.
  [Moving Voronoi owner clipping](../benchmarks/m4/moving-bins/owners/geometry/README.md) reproduced all 16 serial ticks on a 64-cell irregular Lloyd mesh, including a 2 → 4 rank restart. Four ranks cut wall time from 124.28 to 99.60 s in one trial and increased advance payload from 5.32 to 9.92 MiB. A separate 576-cell indexed mesh matched serial on both tiles.
  [Moving face routes](../benchmarks/m3/peer-faces/README.md) kept one producer per face. At 8³ and eight ranks, the maximum local list capacity was 19,488 bytes compared with a previous minimum of 129,952. Grouped magnetic requests reproduced the same restart histories and checkpoint bytes. Ranks still scan the global endpoints and retain the accepted geometry and gas receiver graph.
  The [8³ mixed-clock comparison](../benchmarks/m3/incident-clocks/README.md) reduced each of the two posting passes on eight ranks from 4,061 to at most 1,042 visits per rank and tick. The magnetic delivery lists peaked at 14,208 bytes per rank against a previous minimum of 16,384. The accepted geometry catalogue, gas requests and a fresh inter-node scaling measurement remain open.
  [Distributed window opening](../benchmarks/m4/moving-bins/owners/geometry/opening/README.md) shared the predictive Lloyd tessellations and continuous trajectory checks. In a separate four-rank comparison, wall time fell from 98.85 to 41.12 s and advance payload grew from 9.92 to 12.25 MiB. All 16 ticks and the final native checkpoint matched serial on four and eight ranks and after a 2 → 4 rank restart. This baseline replicates the geometry, static fits and rollback state.
  [Compact prediction on two nodes](../benchmarks/m4/moving-bins/owners/scaling/compact/README.md) reduced Lloyd prediction traffic by 45.21% and total received bytes by 7.57% on 64 irregular cells. The 8³ switching wave and gas ticks matched serial, including a two-to-four rank restart with 32 pending cells. The shared geometry catalogue and end-to-end scaling remain open.
  [Per-owner path checks](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_PROOFS.md) reduced trajectory-proof traffic from 38,784 to 2,784 bytes on four ranks. All 256 checks, both serial histories and two-to-four-rank restart matched. Total traffic fell 0.27% on the irregular fixture. [Remaining parallel work](M3_PARALLEL_RESULTS.md#parallel-work-to-complete-m3) includes the replicated mesh, synchronized state and rollback parent.
  [Rank-local predictive geometry](../benchmarks/m4/moving-bins/owners/scaling/compact/LOCAL.md) matched the full serial trajectory and the pending restart on two nodes. Per-rank residency fell from 64 to 16 cells per rebuild. Overall traffic grew by 1.96% on this small problem. The accepted geometry and rollback parent remain replicated.
  [Predictive geometry scaling](../benchmarks/m4/moving-bins/owners/scaling/compact/SCALING.md) reproduced the reference at 8³ and 16³ in all 48 rebuilds. At 16³ on eight ranks local prediction cut median rebuild time by 32.0%, peak process memory by 15.6% and receive traffic by 59.0%. Four ranks gave the fastest median. The single-rank case regressed at both sizes.
  [Scheduling the clips](../benchmarks/m4/moving-bins/owners/scaling/compact/PREFETCH.md) reduced the median 16³ rebuild from 6.582 to 3.330 s on eight ranks. Only four ranks had work in each ordered tile. The seven other layouts showed no gain. The integrated solver still uses the original schedule.
  [Owner-local supported geometry](../benchmarks/m4/moving-bins/owners/scaling/compact/SUPPORTED.md) matched the full catalogue on 12 layouts. At 16³ on eight ranks the irregular case kept 512 cells and at most 4,949 of 32,744 faces per rank. Received bytes fell 71.64%. Connect this builder to the accepted moving epoch, distribute site discovery and remove the remaining global state gathers.
  [Periodic site discovery](../benchmarks/m4/moving-bins/owners/scaling/compact/SITE_COVER.md) covered every required face endpoint and vertex contact on 12 layouts. Eight ranks retained at most 1,728 of 4,096 sites on the irregular 16³ mesh and 46,656 of 262,144 on the 64³ product. The directory remains global.
  [Paired clipping from distributed coordinates](../benchmarks/m4/moving-bins/owners/scaling/compact/PAIRED_SITES.md) passed 22 REANA cases and eight two-node Slurm cases. At 32³ eight ranks held at most 13,528 of 32,768 sites. Received bytes rose by 7.01% versus a control with all coordinates already present. The 16³ move reproduced 5,882 face births and 6,450 losses, but its final mesh needed all sites. Tighter halos, coupled integration, rollback and scaling remain open.
  [Ordered magnetic mean](../benchmarks/m4/moving-bins/owners/scaling/compact/FIELD_MEAN.md) split the mixed-tick review across ranks. On the 16³ wave with eight ranks the largest predicted field set fell from 4,096 to 2,604 rows. All 17 REANA histories passed. Twelve two-node MPI runs matched the serial checkpoint with no clear speed or process memory benefit. The estimated communication cost rises when the agreement messages are included. The control still collected gas totals on one rank.
  [Ordered gas reduction](../benchmarks/m4/moving-bins/owners/scaling/compact/GAS_FOLD.md) reduced the largest mixed-tick reduction from 4,096 to 512 rows on eight ranks. All 17 REANA cases and 12 two-node comparisons matched their serial references. On 16³ the estimated payload fell slightly. The smaller cases needed more communication. Median peak memory changed by less than 0.02% with no repeatable speedup. Accepted geometry, common closes and rollback remain global.
  [Owner-local rollback](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_ROLLBACK.md) kept at most 768 of 4,096 backup rows on eight ranks. Rejection, pending restart and 12 paired two-node runs matched their references. Median peak memory fell 0.67% at eight ranks with extra checkpoint traffic. Opening, recovery and synchronized storage still need a full state.
  [Mixed-window inputs](../benchmarks/m4/moving-bins/owners/scaling/compact/WINDOW_INPUTS.md) released the old fluid, closure and rate maps. Across 12 two-node runs, work and traffic agreed with the control. At eight ranks median peak memory fell 0.91% and wall time rose 1.37%. The opening mesh epoch and synchronized state remain replicated.
  [Opening operators](../benchmarks/m4/moving-bins/owners/scaling/compact/OPENING_SUPPORT.md) can be released at the first drift. All 12 two-node runs reproduced their serial histories. With local rollback on eight ranks, the median peak fell 12.64% and wall time rose 3.21%. Complete mesh support and initial stencil fits remain replicated.
  [Ordered stencil identities](../benchmarks/m4/moving-bins/owners/scaling/compact/STENCIL_KEYS.md) replace the opening coefficients after the first drift. All six 16³ pairs used less peak process memory with local rollback. At eight ranks the median peak fell 7.43% and wall time fell 2.49%. The initial mesh and sample table remain global.
  [Window geometry](../benchmarks/m4/moving-bins/owners/scaling/compact/WINDOW_GEOMETRY.md) now uses the initial generators and verifies successive vertex supports across ownership changes. All 17 REANA cases and two-node 16³ and 4³ controls matched in physics. Forced 4³ migrations raised application traffic by 3.20% on three ranks and 4.36% on eight. The active mesh and synchronized state remain global.
  [Retained sweep measurements](../benchmarks/m4/moving-bins/owners/scaling/compact/RETAINED_SWEEPS.md) let ranks release the preceding mesh after a mixed tick. All 12 two-node runs at 16³ matched serial. Median wall time fell 0.88% on four ranks and 2.58% on eight. Peak memory changed little with local rollback and 4³ migration traffic rose. The new mesh and synchronized state remain replicated.
  [Synchronized polygon motion](../benchmarks/m4/moving-bins/owners/scaling/compact/SYNCHRONIZED_POLYGONS.md) cut the largest derivative count from 12,288 to 2,560 at 16³ on eight ranks. All 17 REANA comparisons matched the earlier histories and native payloads. Complete supports and scalar rates remain at closure.
  [Distributed endpoint search](../benchmarks/m4/moving-bins/owners/scaling/compact/DRIFT_SITES.md) reproduced all 17 coupled cases. On the separate irregular 16³ geometry test, each of eight ranks indexed 1,728 of 4,096 generators and aggregate received bytes rose 1.58%. The accepted mesh, certificate exchange and synchronized fields still span the domain.
  [Mixed-clock cell and face motion](../benchmarks/m4/moving-bins/owners/scaling/compact/MIXED_MOTION.md) matched 17 REANA histories and six two-node pairs. On the 16³ wave, cell integrations on the mixed ticks fell to 49,152 from 196,608 or 393,216. Wall time rose 2.21% at 4 × 2 and fell 0.71% at 8 × 1. The accepted geometry and synchronized state remain global.
  [Paired moving endpoints](../benchmarks/m4/moving-bins/owners/scaling/compact/PAIRED_ENDPOINTS.md) reduced exact reconstructions from 4,096 to at most 977 per rank on the irregular 16³ mesh. All 17 REANA histories matched. The one-node 4³ gas run received 53.2% more bytes and took 1.4% longer. The accepted metric catalogue remains global.
  [Incident polygons](../benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_VERTICES.md) reduced received bytes by 53.1% for the two-node 16³ geometry comparison and 19.0% for the 4³ mixed gas run against paired endpoints. The gas timings were similar. Global face metrics and synchronized state remain open.
  [Routing face tensors](../benchmarks/m4/moving-bins/owners/scaling/compact/FLUX_MOMENTS.md) cut received bytes by another 17.1% for the 16³ geometry test and 4.5% for 4³ moving gas. The busiest rank kept 8,440 of 32,746 tensors at 16³. Full-coordinate clipping still transferred fewer bytes. Distributed surface and cell records and the synchronized parent remain open.
  [Owner-held gas records](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_PARENT.md) reduced retained copies at the common clock from 256 to 64 for four ranks on the irregular 4³ gas trajectory. All 17 MPI cases matched. Received bytes rose by 0.45%. The temporary gas exchange, common geometry and inter-node scaling still need work.
  [Magnetic field rows at synchronization](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_FIELD.md) matched serial in five paired MPI runs. Eight ranks computed and retained one eighth as many rows in total.
  [Separate vector and scalar stencils](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_INPUTS.md) matched serial for five mesh and rank combinations and after restarting pending transfers. On 8³ with eight ranks, 3,756 scalar samples and 512 scalar gradients covered the owners. Each rank still needed the full vector potential. Total received bytes fell by 0.070%.
  [Synchronized curl](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_CURL.md) matched serial through the same five pairs, including rollback and a two-to-four rank restart. At 8³ on eight ranks, the synchronized curl stored 82.4% fewer face moments and built 13.3% fewer quadratic fits. Received bytes rose by 3.13% over 16 ticks. Distribute the remaining geometry and measure time and memory across nodes.
  [Synchronized face covariances](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_TENSORS.md) matched serial at every tick in five comparisons and across a two-to-four rank pending restart. On 8³ with eight ranks the geometry retained 7,663 of 32,488 tensor copies at each close. The full run received 1.60% fewer bytes than the owner curl baseline. Surface geometry and cell catalogues remain global.
  [First-ring keys](../benchmarks/m4/moving-bins/owners/scaling/compact/FIRST_RING_KEYS.md) reduced storage for periodic stencil indices and images by 80.7% in the eight-rank 8³ Lloyd shear. Slurm reproduced the serial checkpoint on eight and 96 ranks. The direct graph remains replicated.
  [Checking the moving vertex supports](../benchmarks/m4/moving-bins/owners/scaling/compact/KINETIC_SLACK.md) changed median wall time from 198.79 to 64.41 s in six paired 8³ runs on four ranks with two workers. Integer bounds cover strictly separated planes. Unresolved signs retain the exact polynomial check. All recorded solver histories matched the earlier build.
  [Sparse operator setup](../benchmarks/m4/moving-bins/owners/scaling/compact/SPARSE_SETUP.md) reduced allocation for operator lists and side counts by 64.2% at the first synchronized step on 8³ with eight ranks. Five paired histories, restart and rollback passed with unchanged application traffic. Ordered metrics, stencil identities, generator velocities and multi-node scaling remain open.
  [Operator adjacency during transport](../benchmarks/m4/moving-bins/owners/scaling/compact/TRANSPORT_ADJACENCY.md) matched five paired gas trajectories and a pending restart without extra application traffic. After the first 8³ synchronization on eight ranks, allocation for the operator lists fell 65.4%. This version built all rows before dropping temporary neighbours.
  [Cell-to-face lists on MPI owners](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_INCIDENCES.md) matched five paired gas trajectories and a pending restart. On 8³ with eight ranks the allocation for the lists fell 87.5% and received bytes rose 0.31%. This comparison used global operator adjacency.
  [Grouped geometry measurements](../benchmarks/m4/moving-bins/owners/scaling/compact/RANK_DRIFT_METRICS.md) matched five 16-tick MPI comparisons and a two-to-four rank restart. At 8³ on eight ranks, grouping by owner reduced the metric payload by 40.71% and total application receives by 5.64%. Separate 16³ geometry checks covered eight tiles and an idle rank. Every rank still reconstructs the catalogue.
  [Projection at synchronization](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_MATRIX.md) matched serial at 4³ and 8³. On eight ranks the combined coefficient count fell by 87.5%. The complete physical curl and geometry catalogue are still replicated. Repeat on multiple nodes before assessing speed.
  [Owner gas at synchronization](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_GAS_CLOSE.md) preserved all 12 paired checkpoint comparisons. On the 8³ case temporary gas rows fell from 2,048 to 1,957 across four ranks. Total receives rose by 0.093%. Keep the option experimental. Geometry, magnetic inputs and writer assembly still need distribution.
  [Writer-only rate assembly](../benchmarks/m4/moving-bins/owners/scaling/compact/WRITER_RATES.md) reproduced the 4³ and 8³ checkpoints on one and two nodes with four ranks. Each cell owner checked its own timestep limits. Total measured receives fell by about 0.75%. The shared geometry and synchronized state still need distribution.
  [Compact projection columns](../benchmarks/m4/moving-bins/owners/scaling/compact/COMPACT_COLUMNS.md) reduced measured receives by 4.72% at 4³ and 12.11% at 8³ against stencil opening. All 17 REANA cases and 12 Slurm pairs matched. The timings showed no consistent speedup. Global geometry and synchronized state remain open.
  [Local Lloyd reopening](../benchmarks/m4/moving-bins/owners/scaling/compact/STENCIL_OPEN.md) reproduced mixed 4³ and 8³ gas trajectories on one and two nodes. At 8³ each rank still subscribed to all 512 magnetic inputs and received volume rose 12.06%. Closure still assembles global state. Narrow the subscriptions and measure repeated timings before claiming a speedup.
  [Periodic face replay](../benchmarks/m4/moving-bins/owners/scaling/compact/PLANE_REPLAY.md) reduced received bytes by 6.75% relative to incident polygon closure. All 17 MPI controls matched. Four pairs on each placement showed no clear speedup. Distribute the remaining synchronized state and face measurements.
  [Incident polygons at synchronization](../benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_CLOSE.md) reduced retained polygon copies by 62.3% in the 4³ gas test. Transferring 20 cells and rejecting two bad opening packets preserved the serial checkpoint. Received bytes rose by 8.61% and both timing placements were similar. Global cell state and face measurements remain open.
  [Lloyd window closure](../benchmarks/m4/moving-bins/owners/scaling/compact/LLOYD_CLOSE.md) now collects final fluxes on a single writer in the optional moving gas run. All four ranks recovered after six damaged deliveries. Measured bytes fell 1.87% on 4³. The global parent, geometry and inter-node scaling still need work.
  [Ordered cell checks](../benchmarks/m4/moving-bins/owners/scaling/compact/CLIP_REVIEW.md) reduced received bytes by a further 12.2% on the irregular 16³ drift. The 4³ mixed gas run used 1.5% fewer received bytes and showed no speedup in eight timing pairs. Surface and cell records, the synchronized parent and scaling remain open.
  [Owner-local Lloyd correction](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_LLOYD.md) reproduced the serial gas and wave ticks on REANA and nnewl2. The two-to-four rank restart retained 32 pending cells. The 64-cell fixture needed all coordinates and 1.20% more traffic. Accepted geometry and rollback remain replicated.
  [Restricted clipping halo](../benchmarks/m4/moving-bins/owners/scaling/compact/NARROW_SITES.md) matched the paired controls in 19 REANA and five two-node cases. At 32³ on eight ranks the peak fell from 13,528 to 8,000 sites. The deformed 16³ endpoint still required all positions on the busiest rank.
  [Owner-local motion rates](../benchmarks/m4/moving-bins/owners/scaling/compact/MOTION.md) matched the full reference for all 12 layouts and three prescribed velocity fields. On the 16³ irregular eight-rank cut, the velocity exchange and setup used 264,664 bytes against 2,064,384 bytes of calculated dense payload.
  [Owner-local finite-time sweeps](../benchmarks/m4/moving-bins/owners/scaling/compact/SWEEPS.md) matched the complete reference in 15 layouts through 32 ranks. In one irregular 16³ drift, 5,882 faces appeared and 6,450 disappeared. Maximum relative volume defects were below 6.503e−15 for Euler and 2.352e−15 for Heun. Connect the ledgers to the moving timestep and physical exchanges. The full solver still retains the complete geometry and synchronization state.
  [Swept volumes with individual timesteps](../benchmarks/m4/moving-bins/owners/scaling/compact/DYADIC.md) matched both 16-tick histories and the two-to-four rank pending restart. The largest rank retained 47.49% fewer sweep entries on 64 irregular cells and 67.19% fewer at 8³. Neither paired run was faster. The accepted mesh, synchronized parent and common Heun path still need distribution.
  [Incident vertex supports](../benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_SUPPORT.md) reduced polygon derivatives on the busiest rank by 35.61% on irregular gas and 50.39% on the 8³ wave over 16 ticks. Both serial histories and the pending restart matched. Traffic was unchanged. Site discovery, accepted face and cell metrics, common state and rollback still require distribution.
  [Repeated 16³ trials](../benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_SCALING.md) reproduced the serial wave in all 24 MPI runs across four layouts on two nodes. At fixed 16 cores, 4 ranks × 4 workers had the shortest median advance (14.80 s). Incident supports reduced that median by 2.42% without changing traffic. Peak derivative reduction alone did not identify the fastest layout. Keep M3 open for the remaining distributed state and geometry.
  [Surface moments for magnetic fits](../benchmarks/m4/moving-bins/owners/scaling/compact/MOMENTS.md) matched both serial histories and the pending restart. The largest 8³ rank total fell by 10.40% in tensors, or 3.22% in bytes with ordinals. Peak payload rose 5.32%. The irregular gas needed all moments. Keep the path optional.
  [Projection columns from row owners](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_COLUMNS.md) eliminated transpose-only moments on mixed steps and reproduced both serial histories and the two-to-four rank pending restart. Largest mixed-step moment payloads fell 41.65% on gas and 54.95% on the wave. Counted traffic grew 10.59% and 4.20%. Common closes still retain all moments.
  The [two-node Slurm campaign](M3_PARALLEL_RESULTS.md#moving-mhd-on-two-nodes) measured 36 MPI trials at 8³ and 16³. All matched serial. Weak efficiencies of 14.5–36.2% warrant repeating these measurements after distributing the remaining work.
  [Rank-local quadratic fits](../benchmarks/m4/moving-bins/owners/scaling/fits/README.md) reduced median 16³ advance time from 34.23 to 26.22 s on 16 single-worker MPI ranks. The small irregular control rebuilt all quadratic fits.
  [Local linear fits](../benchmarks/m4/moving-bins/owners/scaling/linear/README.md) reduced the median 16-rank advance from 26.40 to 24.55 s in a separate comparison. Two ranks of eight were fastest at 14.94 s. The irregular mesh restarted correctly from two ranks onto four. The full geometry catalogue, synchronized operators and rollback data remain replicated.
  [Predicted potential and cleaning scalar halos](../benchmarks/m4/moving-bins/owners/scaling/potential/README.md) matched both serial wave controls and the irregular 2 → 4 rank restart. The 16-rank peak dropped from 4,096 to 2,826 predicted field rows. The median advance increased from 24.77 to 24.85 s. Keep the path optional. Geometry, synchronized operators and rollback parents remain replicated.
  [Projection plans from owned rows and transpose entries](../benchmarks/m4/moving-bins/owners/scaling/peers/README.md) matched the 33-image two-node comparison. At 16 ranks, setup fell from 231.6 to 42.5 ms and median advance from 24.093 to 23.940 s. The repeated payload stayed at 3.913 GiB. Keep the path optional.
  The local periodic tessellator uses Rayon for owner clipping and cell closure. The combined changes reduced time for the first tessellation from 806.25 to 301.48 seconds in a matched eight-thread C02 trial on a $32^3$ jittered rigid mesh. Reusing the exact plane minors reduced the same measured phase from 191.85 to 185.11 seconds in a separate matched allocation. On $16^3$, the optimized executable took 61.95 seconds at one thread and 11.51 seconds at eight threads, with identical scientific stage records and checkpoint digests. [Certified periodic search](../benchmarks/m2/alfven/README.md#tighter-certified-periodic-search) · [Exact plane intersections and thread scaling](../benchmarks/m2/alfven/README.md#reusing-exact-plane-minors).
  [Fits of own cells](../benchmarks/m3/own-fits/README.md) cut the largest process of a deforming 64³ wave on eight nodes from 71 to 25 GB and one interval from 512 to 397 s, with the same state to the last bit. The state, the mesh and the cell geometry remain complete on every process.
- [x] Forecast time-bin workload from cell caps and canonical faces for one 3D field epoch.
- [x] [Advance synchronized gas and particle controls across ranks](../benchmarks/cosmology/coupled-box/RESULTS.md#two-node-comparison). Two 8³ cases reproduced serial results across layouts and restarted at 2 → 4 and 96 → 8 ranks with the same physical time. Cell state, the tree and particle storage are replicated.
- [x] [Distribute 3D moving face evaluations](../benchmarks/m4/moving-bins/RESULTS.md#mpi-and-work) across two nodes with individual clocks. Verify serial equality at the pending checkpoint and after 4 → 96 rank resume.
- [x] [Balance adaptive face sweeps](../benchmarks/m4/adaptation/RESULTS.md#balancing-face-work) within one face per sweep on MPICH and [96 Newton cores](../benchmarks/m4/adaptation/RESULTS.md#two-node-restart-on-96-cores). Verify a 4 → 48 rank pending restart, nonempty ranks and the direct 48-rank result against serial.
- [x] [Restart adaptive gas and live particles across 2 → 4 MPICH ranks](../benchmarks/m4/adaptation/GRAVITY.md#collective-comparison-results). Reject a missing force on one rank. Verify both species and PM sites against serial. Only the gas face sweeps are distributed.
- [x] Advance a distributed moving 3D MHD step with local storage. Exchange passive states, rates, timestep metadata and pending registers when stepping asynchronously. Verify ownership migration and restart between rank layouts.
  [Six two-node comparisons](../benchmarks/m4/moving-bins/owners/README.md) reproduced every serial tick, including four levels, an irregular Lloyd trajectory and a 4 → 96 rank pending restart. This qualifies the in-flight cell ledger on fixed-incidence windows. In these original comparisons the rollback parent, geometry, face samples, magnetic projection and checkpoint assembly used global storage.
  The opt-in [persistent Peano–Hilbert policy](../benchmarks/m4/moving-bins/owners/balance/README.md) reuses the cell assignment and checks the new time bins at each mixed window. Switching the fast half on 16 ranks reduced the peak from 96 to 48 actual cell closes. A wall-time advantage remains unproven.
  [Incident face exchange and one checkpoint writer](../benchmarks/m4/moving-bins/owners/halo/README.md) reduced peak retained samples from 1,536 to 68 per rank and measured traffic from 276.8 to 126.3 MiB on the 48-rank wave. Geometry, the synchronized parent, common prediction and projection still require global data. The writer holds a full image.
  [Routing intermediate gas predictions](../benchmarks/m4/moving-bins/owners/stencil/README.md) kept the same four ownership decisions and reproduced 128 serial ticks in five comparisons. On 48 ranks maximum gas rows per rank fell from 512 to 223 and total measured traffic from 126.3 to 99.0 MiB. Wall time rose from 10.72 to 11.01 s. The common rate and synchronized flux exchange still used 66.6% of the advance payload.
  The opt-in [distributed magnetic correction](../benchmarks/m4/moving-bins/owners/projection/README.md) reproduces all 128 serial ticks with owner-local Krylov vectors and distributed matrix actions. On 48 ranks the largest local vector held 16 of 512 cells. Advance payload increased from 92.53 to 724.42 MiB. The geometry, coefficient catalogue, synchronized state and scalar fold still need work.
  The [two-node 16³ comparison](../benchmarks/m4/moving-bins/owners/projection/relay/README.md) reproduced all 16 serial ticks in 18 runs. On 16 ranks the distributed solve cut median wall time from 69.04 to 56.43 s. Forwarding each repeated vector once per remote node saved 48.0% of its inter-node payload with little timing change. Serial took 54.69 s.
  The [synchronized moving curl](../benchmarks/m4/moving-bins/owners/scaling/synchronized/README.md) evaluated 16,384 derivative rows across four closing ticks on 16 ranks, down from 262,144. The 16³ median advance fell from 23.971 to 23.352 s with 24.375 MiB of extra validation traffic. The short irregular trial slowed by 0.53 s. Keep the opt-in path and qualify the remaining global operators and rollback storage.
  The [rank-team and magnetic ownership study](../benchmarks/m4/moving-bins/owners/projection/metric/README.md) repeated the 16³ wave with the same four Peano–Hilbert decisions. Only the switch in window three required a new cut. All 18 MPI runs matched serial. Four ranks of four workers reduced median wall time from 56.94 to 25.70 s against a 55.00 s serial run. Geometry and operator construction still took 12.36 s of the 19.22 s spent advancing the four windows. The mesh catalogue, static fits, synchronized state and ordered reductions remain global.
  The [distributed matrix and gas-fit comparison](../benchmarks/m4/moving-bins/owners/projection/assembly/README.md) reduced the four-rank median from 25.68 to 23.33 s in a separate matched run. All 16 timed MPI runs matched every serial tick and final byte. The Peano–Hilbert check still ran at each of the four synchronized window openings. Only the swap in window three changed owners. The common geometry catalogue and synchronized state still limit scaling.
  The [Peano–Hilbert comparison with magnetic predictions](../benchmarks/m4/moving-bins/owners/projection/assembly/work/README.md) checked the load at each synchronized window opening. Counting intermediate magnetic rows avoided the change of owners at window three and reduced the 16³ four-rank median from 23.38 to 22.12 s. Both 8³ controls were slower and advance traffic increased. Leave the model opt-in and measure larger irregular meshes.

**Gate for this stage.** On the registered layouts, final states, checkpoints and conserved quantities reproduce the serial calculation. The coupled 3D moving-MHD physical gates remain in M2.

### Later work on distribution

- Divide the state, the cell measures and the balance of the swept volumes between processes. This is a matter of memory: 256³ still fits on nodes with 512 GB or more by the estimate above, larger meshes do not. Run times depend mostly on the projection solve, which is divided already. The balance needs a different solver, whose sums will probably change the last bits, so it needs its own protocol and validation.

On 26 December the [64³ timing campaign](../benchmarks/m2/shared-solve/README.md#measured-time-for-eight-steps)
measured 476.1 s on one node and 157.5 s on eight with projection reuse. On 28 December
the same interval took 376.1 s and 114.1 s, after the processes stopped repeating part of the mesh
and sweep work and the solve took its directions in single precision. With four processes per
node and an AVX2 build it takes [325.1 s and 90.4 s](../benchmarks/m2/shared-solve/README.md#fewer-processes-with-more-threads). In 29 runs
the printed magnetic diagnostics matched across builds and profiles. Checkpoint
equality holds within each build and profile. The swept-volume graph solve is
faster but remains replicated, and this 64-plane test uses at most 64 ranks.

## M4 — Mesh adaptation and physical extensions (4–8 weeks)

- [x] [Insert and remove 3D generators](../benchmarks/m4/adaptation/README.md) at periodic MHD synchronization. Verify all five gas integrals, volume overlap, persistent IDs and rejection without partial edits.
- [x] [Transfer A and the cleaning scalar](../benchmarks/m4/adaptation/RESULTS.md) at these edits and rebuild curl. Check mean field and report three independent divergence operators.
- [x] [Compare two PM source choices on 64 moving cells and 64 live particles](../benchmarks/m4/adaptation/GRAVITY.md#measurements-at-fixed-scale-factor) at fixed scale factor. Check force reciprocity through mass assignment, both species’ kick work, energy across cell edits and combined restart.
- [x] [Split after a topology event and restart pending gas](../benchmarks/m4/topology-clocks/RESULTS.md#adaptive-restart-timing) on a 27 → 28 → 27 owner sequence. Verify the final merge and exact restart in all three frames.
- [x] Qualify sustained nonlinear refinement and coarsening under self-gravity, including local mesh and distributed owner updates. **Closed by the owner on 25 December 2026 with two limits:** every process stores the state of all cells, and collapse to 5 times the mean density has not worked.
  The [nonlinear gravitational wave](../benchmarks/m4/jeans-refinement/README.md) passed its registered limits at 8³, 16³ and 32³ with cells that split and merge throughout the run. At 32³ the largest wave error is 1.51% and the energy defect 0.133% of the potential energy released. The gas density reaches about 1.43 times the mean. These runs use one process. [The same wave with individual clocks](../benchmarks/m4/wave-clocks/README.md) then changed owners as well: it passed at 32³ on two and eight processes, where 191,436 cells moved to another process, and 1, 2 and 4 processes ended in the same state bit for bit at 16³. A [magnetized slab](../benchmarks/m4/magnetic-collapse/README.md) passed up to 3.3 times the mean density while cells split and merge, on one process. The limits: every process stores the state of all cells, and trials of the slab up to 5 times the mean density stopped with a negative pressure or density.
  The [mass-threshold comparison](../benchmarks/m4/adaptation/DENSITY.md) tests live particles with three gravity levels over a short opening transient. Mesh edits and PM work still use replicated state.
  The [quarter-box comparison](../benchmarks/m4/adaptation/LIVE.md#measurements-on-20-december-2026) transferred 80 pending updates on the two-rank prefix. Transported gravity weights kept each instantaneous energy change below 8.75e−14, but force sensitivity grew with PM resolution and all three divergence diagnostics still exceeded their limits.
  The [independent periodic force comparison](../benchmarks/m4/adaptation/force_reference/PLAN.md#measurements-on-20-december-2026) found smaller errors in the 26 common modes at all sixteen 8³ closes for gas and particles. Across the wider interior band the transported fit worsened the gas force at ten closes. Retain the force and energy gates.
  The [matched Fourier mode experiment](../benchmarks/m4/adaptation/force_reference/BAND.md#measurements-on-20-december-2026) measured a 10.37% increase in the 4³ dark matter error after CIC compensation with fitted gas. Averaging eight point sampling offsets reduced that residual in the independent calculation. Check translation sensitivity and force and energy convergence before changing the kicks.
  The [interlaced particle test](../benchmarks/m4/adaptation/force_reference/INTERLACE.md#measurements-on-20-december-2026) used two grids during the gravity kicks. Compared with one grid in the same band, the gas, dark matter and binding-energy errors decreased at every close in all four comparisons. The 8³ force solves took longer, and all three divergence diagnostics still failed. The two-rank restart onto four workers reproduced the remaining 15 blocks exactly. The PM calculation and mesh edits remain replicated.
  The [distributed gravity-clock comparison](../benchmarks/m4/adaptation/force_reference/HELD_SLABS.md#results-on-20-december-2026) kept the FFT and slow forces on their slab owners. A two-to-four rank restart matched serial traces and checkpoint bytes through three merges and a split. The four-rank run transferred 88 pending gas updates. Inputs and weighted kicks remain replicated, all three divergence diagnostics exceed 1e−10 and the four-rank case was slower.
  The [distributed binding diagnostic](../benchmarks/m4/adaptation/force_reference/SLAB_ENERGY.md) matched both serial energy terms on 32 combinations of grid, particle assignment and rank layout. The scalar reduction preserves serial order, with at most 125 shared kernel lags. The 8³ MPI checks were slower than one rank. The gas input map remains replicated and the short-range tree term is separate.
- [x] Advance [3D generator trajectories and shared swept volumes](../benchmarks/m4/moving-bins/METHOD.md) between topology events with a capped fluid-driven Lloyd law.
- [x] Implement [hierarchical local timesteps and deferred flux accounting](../benchmarks/m4/moving-bins/RESULTS.md#which-clocks-were-tested) under [#14](https://github.com/arm2arm/openmhd-rs-/issues/14). Verify 2:1 neighbours, actual four-level updates, sustained automatic 2:1 steps, restart, rollback and two clock halvings with moving metrics.
- [x] Compare [regularized moving wave and shock profiles](../benchmarks/m4/moving-bins/RESULTS.md#analytical-wave-and-shock) to exact cell averages with equal and mixed clocks over three axial resolutions.
- [x] Check [shared gravity kicks around moving gas subcycles](../benchmarks/m4/moving-bins/RESULTS.md#self-gravity), including the work of the kicks and restart between force intervals.
- [x] [Switch from individual to synchronized steps and back](../benchmarks/m4/moving-bins/RESULTS.md#returning-to-individual-clocks-after-synchronous-review) with a declined trial, reviewed acceptance and exact restart on the smooth 27-cell control.
- [x] [Advance individual gas clocks through certified changes of neighbours](../benchmarks/m4/topology-clocks/RESULTS.md) on the registered 27-cell paths. Cover pending gas at off-grid contacts, conservative replay, synchronization, rollback and comparison to shared clocks.
- [x] [Qualify repeated nonlinear events, local gravity kicks and owner migration](../benchmarks/m4/wave-clocks/README.md) on a nonlinear gravitational wave with splits and merges, up to 32³ and eight processes. This covers small contrasts, not collapse. The matched-accuracy speedup for magnetic states moved to the [research list](#research-outside-the-milestones) on 24 December 2026 (owner decision). Retain the original cap-ladder failures under [#104](https://github.com/arm2arm/openmhd-rs-/issues/104) and independent pressure-blended vortex failures under [#105](https://github.com/arm2arm/openmhd-rs-/issues/105).
  The [two-node test](../benchmarks/m4/adaptation/OWNERS.md#measured-migration-and-rollback) moved 34 cells with pending flux and recovered the serial endpoint after a two-to-four rank restart. It also checked rollback on a missing closing force.
  [Reusing stationary geometry](../benchmarks/m4/moving-bins/stationary/README.md) sped up the 32³ mixed-clock control by a median paired factor of 4.23 across six orders. It reached parity with equal clocks and reproduced the original magnetic failures. The moving-mesh accuracy and performance requirement remains open.
  [Three-level gravity kicks](../benchmarks/m4/gravity-clocks/README.md) covered live gas and particles across a certified contact and two split/merge cycles. All 18 trajectories repeated on the other node and restarted exactly. The mixed contact showed slower gas-momentum convergence than the uniform fine control. The [held-force follow-up](../benchmarks/m4/gravity-clocks/held/README.md) kept all 128 gas stages fixed before the contact. With the new timing, the gas momentum refinement ratio rose from 1.60 to 4.10 there and from 1.63 to 4.10 through the contact. Work, potential energy, owner migration and a speedup at matched accuracy still require validation.
  A [count of the global solves](../benchmarks/m4/moving-bins/COST.md) shows that individual clocks can at best break even with a magnetic field, at any number of clocks. A speedup needs a local induction correction, which changes the method.
- [x] Measure gas and particle work and periodic potential energy in a [shared-clock, fixed-grid control](../benchmarks/cosmology/coupled-box/RESULTS.md#static-force-and-gravitational-work).
- [x] Qualify self-gravity for combined gas and particles on moving meshes, including work and potential energy. Closed by the owner on 23 December 2026 on the growing gravitational wave below. This covers small contrasts only, not collapse. The [fixed periodic prototype](../benchmarks/gravity/gas-blob/README.md) and [magnetized pair](../benchmarks/gravity/gas-blob/MAGNETIC.md) cover a limited source check. Accepting collapse remains gated on core MHD.
  The [fixed-surface audit](../benchmarks/gravity/blob-surface/RESULTS.md)
  for [#15](https://github.com/arm2arm/openmhd-rs-/issues/15) closes
  the two measured mass, energy and angular momentum balances. The core
  gained 6.40% in mass and 10.80% in magnetic energy. This initially
  stationary gas supplies no evidence of a rotating outflow.
  In the [rotating pairs](../benchmarks/gravity/blob-surface/RESULTS.md#reversing-the-initial-spin)
  gravity increased core mass by 5.91% and the magnitude of angular
  momentum by 5.61% for either spin. No gas left through the two
  axial sides of the core during these 16 steps.
  With [fixed physical boundaries](../benchmarks/gravity/blob-surface/RESULTS.md#the-sign-of-the-specific-angular-momentum-change-depends-on-resolution)
  at the finer clock, specific angular momentum decreased by 0.284%
  on 8³ and increased by 4.552% on 16³. Its sign of change is unresolved.
  The [growing gravitational wave](../benchmarks/m4/jeans-wave/README.md) of gas and particles passed its registered limits at 8³, 16³ and 32³, with and without a magnetic field, on cells that follow the gas or shear through it. At 32³ the largest wave error is 0.88% and the energy defect 0.064% of the potential energy released. Contrasts are small there, and force and gas share one clock.
  The [periodic point reference](../benchmarks/m4/adaptation/volume/work/force/README.md) measures the force and work of 64 particles on two saved paths through a moving contact. Fully opened TSC TreePM gave the lowest force error on 32³ and 64³ grids. The [live gas and particle comparison](../benchmarks/m4/adaptation/volume/work/force/live/README.md) passed all 12 short trajectories and exact restarts across a 27-cell contact. Refining the direct-force timestep reduced successive position and momentum differences by factors of 3.98 and 4.02. The full energy change still reached 3.95e-5 at H/4 with direct particle forces. The [source-by-source energy replay](../benchmarks/m4/adaptation/volume/work/force/live/budget/README.md) attributed 94.27% of that change to the gas response to particles.
  The [face transfer and entropy checks](../benchmarks/m4/adaptation/volume/work/force/live/transfer/README.md) reproduced all 12 trajectories including the accepted transfers through the contact. At direct H/4 the changing keys accounted for 0.00091% of absolute transport in the particle potential over the contact interval. A shared face potential reduced the energy discrepancy in an endpoint replay but decreased the resolved gas entropy in 52 of 56 intervals. Keep the existing kicks.
  The [smooth periodic comparison](../benchmarks/m4/adaptation/volume/work/flux/README.md) tested two reciprocal gas and particle forces with alternating gas clocks. All 12 joint restarts matched. At H/2 constant reconstruction reduced the gas work residual 56-fold for stationary generators and 2.66-fold for translating generators, but the initial gas force error rose from 21.46% to 50%. The motion term accounted for 96.2% of the latter residual. Direct swept-volume integration reproduced the weight change in every interval. The [static rate matrix](../tests/reference/m4_face_work/90b15e9ce7/sweep.json) shows that the linear motion term can reverse sign when only the force grid changes. Keep the spectral reference.
  The [independent grid comparison](../benchmarks/m4/adaptation/volume/work/flux/refine/README.md) preserved 24 passing 4³ controls and 12 failed 8³ gas schedules. The CFL limit shortened the gas window. The two-window schedule passed 48 trajectories. The [particle comparison](../benchmarks/m4/adaptation/volume/work/flux/refine/particles/README.md) passed 48 including 24 common controls. Doubling force resolution reduced the spectral force error but increased the absolute gas work residual on both translating gas grids at H/2. Keep the spectral reference.
  The [gas-driven plane test](../benchmarks/m4/adaptation/volume/work/flux/refine/fluid/README.md) reproduced 24 joint trajectories and 72 work budgets. At 8³ gas cells and H/2 the mesh motion changed the absolute gas work residual by 1.1–2.1%. Particle sampling reversed its sign at 16³ force nodes. The [fixed gas cadence comparison](../benchmarks/m4/adaptation/volume/work/flux/refine/fluid/cadence/README.md) held the four gas windows fixed while halving the gravity interval. All 12 cases and their independent repeats passed. In the gas-driven waves the total energy change shifted by 0.81–1.94e−9 under gravity refinement and by 46.99–51.29e−9 when gas and mesh updates doubled. The [fixed gravity comparison](../benchmarks/m4/adaptation/volume/work/flux/refine/fluid/cadence/motion/README.md) isolated the path update schedule at the same gas steps. All 18 cases repeated exactly. In the corrected waves updating the velocities twice as often accounted for 98.0–98.2% of the shift in total energy change. Qualify nonsymmetric motion and force sampling before collapse.
- [x] MRI and magnetic collapse cases with necessary boundary physics.
  Closed on 26 December 2026 after the [full-period wave decision](../benchmarks/m2/deforming-ladder/c4/README.md).
  The scope is a linear mode with no orbital variation and a moderately compressed slab. Higher contrast still fails positivity.
  Development and small tests may start before M2 is accepted (owner decision, 24 December 2026). This item closes only after the full-period C02 waves pass.
  An MRI test without variation along the orbit is enough here (owner decision, 24 December 2026). [That test passes](../benchmarks/m4/orbital-wave/README.md): at 32³ the growth rate is within 0.1% of theory. [Magnetic collapse passes too](../benchmarks/m4/magnetic-collapse/README.md): a slab that reaches 3.3 times the mean density while cells split and merge, with errors of at most 1.8% at 32³. The [M6 channel and 3D pilots](../benchmarks/discs/magnetic-disc/README.md) include self-gravity and cooling. The nonlinear transport test has separate limits.
  All twelve [crossed-field controls](../benchmarks/m4/adaptation/volume/work/flux/refine/fluid/cadence/motion/crossed/INDUCTION.md#measurements-on-20-december-2026) exceeded the independent divergence limit at the first close. With a [common finer clock](../benchmarks/m4/adaptation/volume/work/flux/refine/fluid/cadence/motion/crossed/RESOLUTION.md#measurements-on-20-december-2026), all three peak and RMS errors grew from 16³ to 32³ at all four times, even on fixed cells without gravity. Separate gas clock and field reconstruction errors before interpreting amplification.
  The [fixed-grid time study](../benchmarks/m4/adaptation/volume/work/flux/refine/fluid/cadence/motion/crossed/TIME.md#measurements-on-20-december-2026) found second-order temporal self-convergence while all 72 evolved samples failed the three independent peak limits. A Fourier reconstruction reproduced both linear divergence measurements within 3.51e−15. Investigate the spatial curl and short waves before extending this case.

**Gate:** adaptive and global-step comparisons show controlled error and budget consistency.

### Research outside the milestones

- A matched-accuracy speedup of magnetic states with individual clocks. The induction correction is one solve over the whole box, so the present method can at best break even. It needs a local correction with its own order, divergence and stability checks.

## M5 — Scientific release-quality validation (3–5 weeks)

- [x] Archived configs, reference curves, scripts and repeatable result tables.
  The [scientific release report](../benchmarks/m5/README.md) links all eleven
  core families to the original evidence. Its offline driver reproduced the
  report from an extracted source archive. Some pilot and application pages
  outside the report still need external inputs.
  [`replay_tables.py`](../benchmarks/replay_tables.py) rebuilds declared tables from committed rows on every change and fails if a printed line is missing from the page. It reports the number of replayed commands on pages that declare one.
  [`replay_archives.py`](../benchmarks/replay_archives.py) runs 130 more documented checks, also on every change. Many need NumPy or SciPy. Thirty-eight compare their output with a committed summary, the others check hashes, identities or limits themselves.
  Ten of them compare single bits. They use the library versions of the original measurement and are skipped, with a message, on runners without AVX-512.
  Pages whose archives or simulation outputs are not in the repository are still without a replay.
  The [offline transport replay](../benchmarks/m2/advection/ARCHIVE_REPLAY.md)
  reproduces the F01 decision and the F02 prerequisites byte for byte.
  It also checks the 144 F02 case reviews and recomputes all 48 refinement
  comparisons. This covers the prescribed transport profiles only.
- [x] Automated small CI tests and scheduled large HPC tests.
  [Slurm release schedule](M5_GEOMETRY_RELEASE.md) and [ordinary CI replay](../.github/scripts/test_geometry_release.py) cover all ten ignored M01 tests. Immediate and delayed job arrays passed 10/10 each with the same executable digest.
- [x] Time breakdowns, rank/thread scaling, memory/communication accounting. The [Slurm campaign for #12](../benchmarks/m4/moving-bins/owners/scaling/README.md) includes per-rank phases, affinity, peak memory, payload, three weak comparisons and 1–16 workers per rank. Job 2330 reproduced the tables and figure from the original outputs. The measurements cover a short two-bin wave and leave the M3 distribution and M2 accuracy gates open.
- [x] Document deviations from the paper and explicit limitations. The [core method register](CORE_SOLVER_LIMITS.md) covers the reviewed M0–M5 source at `e0ffb666` and the changes up to 26 December 2026, including the 64³ wave measurements.
- [x] Document the source contribution policy, software citation and current dependency licenses. [Contribution guide](../CONTRIBUTING.md) · [License review](DEPENDENCIES.md)
- [x] At release, record the tag and check notices against the contents of the distributed artifacts.
  [m5-science-v1](M5_RELEASE.md) includes the scientific reports, source and notices.
  The original historical receipts with native executables remain in Git.

**Gate:** scientific claims supported by public numerical evidence.

**Priority:** Do not optimize MPI or claim exact magnetic divergence before validating the paper-specific magnetic potential scheme.

## M6 — Self-gravitating disc physics

<a id="m6--self-gravitating-disc-physics-future-unscheduled"></a>

**Active since 25 December.** In the [nonmagnetic resolution pair](../benchmarks/discs/gravitoturbulence/README.md)
the sound speed differs by 26.4% against 10%. The separate
[coupled magnetic box](../benchmarks/discs/magnetic-disc/SATURATION.md) passes
the linear channel test. Its first completed nonlinear comparison failed
both fine-grid energy budgets and both ratios between grids. A [revised
heat sum](../benchmarks/discs/magnetic-disc/RECOVERY.md) brings the worst
budget within tolerance without changing the state. Changes to magnetic
diffusion and the electric field failed the time comparison in at least
one run each. Saturation remains open. That box is vertically
periodic. The [stratified magnetic box](../benchmarks/discs/stratified-magnetic/README.md)
passes vertical equilibrium, linear MRI and short cooling checks. In a
[refinement test](../benchmarks/discs/stratified-magnetic/README.md#three-dimensional-magnetic-refinement)
the transverse energy at Ωt = 1 agrees to 2.65% between 96 and 144
planes. The coarsest mesh gets the sign of its change wrong.

The owner added this milestone on 10 December 2026 as future work with no
schedule, dates or cost estimate. It applies the method to local models of
self-gravitating protoplanetary discs. M6a works in a 2D
shearing sheet. M6b adds dust and vertical structure in 3D and depends on
M6a. M6c plans a separate 2D study of spiral growth without a magnetic field.
As for earlier milestones, each gate is registered and frozen before any
run. [Target papers](REFERENCES.md#future-disc-physics)

The [13 December source and code review](galaxy/M6_DISC_METHODS.md)
maps the equations to missing Rust operators and proposed checks. On 25
December the owner started the part without a magnetic field, before M6a.
The [gas disc box](../benchmarks/discs/shearing-box/README.md) works in 3D: sliding
sides, the pull of the star, the gas's own gravity and cooling pass their first tests.
So does [dust with drag](../benchmarks/discs/dust/README.md).
[Turbulent discs](../benchmarks/discs/gravitoturbulence/README.md) hold the balance of stress and cooling over ten cooling times. The [dust-layer comparison](../benchmarks/discs/dust-layers/README.md) fits three resolved height ratios within 5.1% but fails the width and wide-box energy checks. None of these disc runs has a magnetic field. The first two gravity tests isolate a shearing density mode
and a horizontally uniform layer. They require different zero-mode rules.

### M6a — 2D magnetised gravitoturbulence in a local shearing sheet

Target: Riols & Latter (2016), *Gravitoturbulence in magnetised protostellar
discs*, MNRAS 460, 2223, [arXiv:1605.01873](https://arxiv.org/abs/1605.01873).
The paper evolves a razor-thin disc in a 2D shearing sheet with ideal and
resistive MHD and an imposed toroidal field. Self-gravity has no smoothing
length. Cooling removes internal energy at the rate $U/\tau_c$, with
$\Omega\tau_c$ from 1 to 50. M6a builds on the accepted 2.5D vector-potential
solver (M1).

On 26 December the owner started the magnetic boundary work. The
[registered controls and results](../benchmarks/discs/magnetic-shear/README.md)
cover a regular Voronoi lattice advected by the background shear, with
periodic y and z and synchronized steps. The solver has its own update
for the potential. The [coupled disc tests](../benchmarks/discs/magnetic-disc/README.md)
now include two gravity kernels, thermal cooling and an unstratified MRI
channel. This channel tests magnetic instability. The [linear gravitational modes](../benchmarks/discs/sheet-instability/RESULTS.md)
pass in the adiabatic sheet. Nonlinear stress and the published
magnetised comparisons remain open.

- [x] Shearing-sheet source terms (Coriolis and tidal forces) and shear-periodic boundaries for this moving Voronoi lattice.
- [x] Vector-potential and gauge consistency across this boundary, including the imposed mean toroidal field, the cleaning scalar and the affine auxiliary grid. Independent offset and boost controls pass.
- [x] Self-gravity of the razor-thin gas disc coupled to the magnetic update on the affine lattice. The [sheared Fourier solve](../crates/mhd-vector-pot/src/shearing/gravity.rs) uses $\Phi_k=-2\pi G\Sigma_k/|k|$. The sliding rows supply the unsheared coordinates directly. Each cell coincides with its grid node for deposit and gather. [Force and work checks](../benchmarks/discs/magnetic-disc/README.md#source-and-restart-checks) cover both this sheet and a separate 3D periodic kernel. Irregular cells would need another transfer operator.
- [x] β-cooling, $t_{\rm cool}=\beta/\Omega$. Tested in the [3D gas box](../benchmarks/discs/shearing-box/README.md) and with [magnetic winding and disc gravity](../benchmarks/discs/magnetic-disc/README.md#source-and-restart-checks).
- [x] [Explicit Ohmic resistivity](../benchmarks/discs/sheet-transport/RESULTS.md) on the unit-depth sheet. The rate, heat and circular decay controls pass. Section 4’s resistive run sequence at magnetic Reynolds numbers from 10 to 5000 is a separate comparison below.
- [x] [Explicit viscosity and thermal conduction, with viscous and Ohmic heating](../benchmarks/discs/sheet-transport/RESULTS.md). The full shear enters the stress. The laminar heat equals the radial seam work. Matching the paper's Reynolds number 1000 and conductivity 0.06 requires the corresponding physical units and background-shear convention.

Dependencies and blockers:

- M1's acceptance covers periodic, single-process, fixed or rigid 2.5D meshes. The M6a affine motion has its own checks. Irregular motion, shocks and the coupled application need further qualification.
- With AREPO's default scheme, Zier & Springel (2022) found grid noise once strong shear left the mesh unstructured. Higher-order integration of the face fluxes corrected it. [arXiv:2205.07916](https://arxiv.org/abs/2205.07916)
- Gravitoturbulence is shock-dominated and cooled, so pressure robustness applies here too. The opt-in dual-energy closure is available in the 2.5D and 3D drivers. Its energy adjustment needs a separate ledger.
- The paper's runs use $2048^2$ cells (51 per initial scale height) in a box 40 scale heights wide. Runs of that size need the parallel 2.5D path from M3.

Validation outline. Its gates are frozen before runs:

- [x] Steady shear, epicycles, hydrodynamic and magnetic waves and advection of a magnetic pattern across the radial edge on the affine lattice. The [measured budgets](../benchmarks/discs/magnetic-shear/README.md#measurements) include mass, momentum, mean field, energy, boundary work and two divergence operators. The independent face diagnostic is nonzero and decreases on the 3D ladder.
- [x] [Linear gravitational instability](../benchmarks/discs/sheet-instability/RESULTS.md) in the adiabatic form of the Appendix A comparison. At 64² all four axisymmetric rates agree within 0.267%. The unmagnetised and magnetised leading waves pass the independent linear system and refinement tests.
- [ ] Saturated hydrodynamic gravitoturbulence: the stress parameter α against the cooling-time energy-balance relation for $\gamma=5/3$ and 2, as in the paper's Fig. 1, and the mean $Q$. The paper describes fragmentation as stochastic and resolution dependent, so its boundary is a comparison only.
  In [two short runs](../benchmarks/discs/sheet-stress/RESULTS.md),
  energy drawn from storage supplied 89% and 79% of cooling. Neither
  reached a stationary state. The [duration ladder](../benchmarks/discs/sheet-balance/RESULTS.md)
  stopped when the γ = 2 residual reached 10.0937% of cooling in
  the interval from 3 to 4, above the 10% limit. The
  [stage replay](../benchmarks/discs/sheet-balance/RESULTS.md#stage-by-stage-replay-through-ωt--4)
  attributes 61% of the discrepancy to the flux blend. All 65 saved
  samples matched. The cross-build checkpoint hashes differed.
  The [grid comparison](../benchmarks/discs/sheet-balance/RESULTS.md#short-grid-and-clock-comparison)
  reproduced the failure on 32² at both smaller steps. The residual
  fell to 1.76% on 64², still within a short transient.
  A [contact-resolving alternative](../benchmarks/discs/sheet-balance/RESULTS.md#contact-resolving-low-order-flux)
  reduced the 32² residual to 7.87% and passed all 16 short windows
  through Ωt = 4. The default retains the original failure.
  [Both contact runs through time 5](../benchmarks/discs/sheet-balance/RESULTS.md#quarter-cooling-time-with-the-contact-flux)
  passed all 18 windows. Energy from storage still supplied 61–79%
  of cooling. [After one cooling time](../benchmarks/discs/sheet-balance/RESULTS.md#contact-cooling-time-ladder)
  all 28 windows per trajectory passed the balance checks. Stored
  energy supplied 77–87% of the losses and pressure-weighted α
  averaged only 13–22% of its equilibrium prediction. Neither run
  reached saturation. In the [cooled linear control](../benchmarks/discs/sheet-cooled/RESULTS.md)
  both homogeneous sheets reproduced the equilibrium stress with
  viscosity alone. At 64² the final density amplitudes fell short by
  7.26% and 9.30%, above the 5% limit for both gases. On a
  [finer ladder](../benchmarks/discs/sheet-cooled/RESULTS.md#short-linear-response-on-the-finer-ladder)
  these errors fell to 1.29% and 1.67% at 128². Both short linear
  comparisons passed. In the [finite-amplitude comparison](../benchmarks/discs/sheet-onset/RESULTS.md)
  both radial controls reached Ωt = 6. Four runs with leading waves
  stopped at the face CFL limit between 4.22 and 4.53. A [stage trace](../benchmarks/discs/sheet-onset/limits/RESULTS.md)
  reproduced all four rejections. Neither the face nor diffusion
  term alone exceeded 0.9. Their sum crossed it in the second stage.
  Mean gravitational stress was negative over [3,4]. With
  [step halving after rejection](../benchmarks/discs/sheet-onset/dyadic/RESULTS.md)
  all twelve histories reached six. Gravitational stress turned
  positive in the leading waves, but 16 of 84 windows failed
  the energy limit. [Four sampling rules](../benchmarks/discs/sheet-onset/dyadic/SAMPLING.md#results)
  gave the same energy failures. The [face-trace sensor](../benchmarks/discs/sheet-onset/trace/RESULTS.md)
  reduced the largest absolute residual to 7.29% of cooling and
  passed all 84 energy checks. Four γ = 2 pressure checks still
  failed between 4 and 5. [Recording every accepted step](../benchmarks/discs/sheet-onset/cadence/RESULTS.md)
  reproduced those four failures at 16 intervals per unit. On the
  same trajectories all 84 windows passed at both 32 and 64 intervals
  per unit. The largest pressure discrepancy fell from 0.001108
  to 0.0000684 or less at 64. A [fresh six-unit replay](../benchmarks/discs/sheet-onset/extended/RESULTS.md)
  reproduced all twelve trajectories. The leading waves stored
  energy at 3.17 to 4.87 times the cooling rate. Over [6,12] the
  same waves released stored energy at 8.7% to 11.7% of the cooling
  rate. All 16 transport measurements met the diagnostic conditions
  in that interval. [Through 18](../benchmarks/discs/sheet-onset/extended/RESULTS.md#through-ωt--18)
  all 32 transport comparisons passed, but the radial controls
  failed 22 energy windows at both sampling rates. The worst
  residual was 3.498 times cooling against a limit of 0.1.
  The [stage powers](../benchmarks/discs/sheet-onset/extended/stages/RESULTS.md)
  trace 14 of the 16 failed unit windows mainly to the difference
  between high-order Riemann and mean trace fluxes. The applied
  blend contributed most in the last γ = 5/3 unit of both runs.
  The [pressure-weighted stress](../benchmarks/discs/sheet-onset/extended/DRIFT.md)
  in [12,18] was about 64% below the steady prediction for γ = 2
  and 18% below it for γ = 5/3. Saturated transport remains unmeasured.
  With [radial pressure support](../benchmarks/discs/sheet-onset/balanced/RESULTS.md)
  all 276 windows through Ωt = 18 passed at 32 and 64 intervals per
  unit, including the late radial energy check. All 16 late transport
  screens passed. The peak absolute residual was 7.57% of cooling at
  64. Four pressure failures at 16 intervals persist. The half-peak
  widths narrowed to 3.96 and 3.54 columns for γ = 2 and 5/3.
  The [strip preflight](../benchmarks/discs/sheet-onset/balanced/strip/RESULTS.md)
  rules out repeating a 128 × 4 strip at γ = 5/3. At 18, the square
  requires incompatible values in 246 and 289 groups at the two
  caps. The [full-width study](../benchmarks/discs/sheet-onset/balanced/square/README.md)
  passed all twelve histories through Ωt = 18 on 128², 192² and 256²,
  where it ends. The gas contracted into one ring, 10 times as dense as
  the mean for γ = 2 and 16 times for γ = 5/3. It is only 4 to 6 cells
  wide, and stored energy still paid for the cooling. An axisymmetric
  start gives no turbulence. The [runs from random motions](../benchmarks/discs/sheet-turbulence/README.md)
  do. In all twelve, for both γ and cooling times of 10 to 50/Ω, α stays
  within 4.4% of the energy balance over Ωt = 200 to 600, and the budget
  closes within 2.5%. The mean Q failed 6 of its 15 checks: it is 2.5 to 2.6
  at Ωτ = 10, where the paper has 2, and one window is too short for the
  slow drift of Q at Ωτ = 50. A [longer study](../benchmarks/discs/sheet-turbulence/LONG.md#state-on-30-december-2026-part-a-is-complete-b-broke-down)
  has four starts per cooling time. Q rises from 2.57 ± 0.02 at Ωτ = 10 to
  3.35 ± 0.08 at 50, as in the paper, but at 10 it misses its limit of 2.3 again.
  The run with 512² cells stopped with an error, so finer grids have no result.
  At γ = 2 stored energy supplied
  about 65% of late cooling in the unshifted leading wave.

- [ ] The paper's magnetised results: ideal runs at $\Omega\tau_c=20$ and $\gamma=2$ over its range of initial plasma β, the resistive runs and the zero-net-flux decay.

**Gate (frozen before runs):** the shearing-sheet, linear-instability and saturated-stress checks pass their registered tolerances, and the magnetised results are compared quantitatively with the target paper.

### M6b — Self-gravitating gas and dust discs with vertical structure

Targets:

- Rendon Restrepo, Ziegler, Villenave & Gressel (2025), *Gravito-turbulent bi-fluid protoplanetary discs I. An analytical perspective to stratification*, A&A 697, A126, [arXiv:2503.13136](https://arxiv.org/abs/2503.13136). Paper I approximates the vertical hydrostatic equilibrium of a self-gravitating gas and dust disc and defines a bi-fluid Toomre parameter. It also gives exact solutions for benchmarking self-gravity solvers.
- The announced paper II of the same series. Paper I describes it as 3D hydrodynamical shearing-box simulations. A 27 December search by title and authors found no verified identifier for this sequel. [Part 2 of the thin-disc series](https://arxiv.org/abs/2605.13461) concerns a different model.
- Rendon Restrepo & Gressel (2026), A&A 706, A65, [arXiv:2510.10070](https://arxiv.org/abs/2510.10070): a spectral Poisson solver for the shearing box with vertical vacuum boundaries. Use its mixed-boundary solver tests for the horizontal mean layer and nonzero modes.
- Background: Riols, Latter & Paardekooper (2017), [arXiv:1706.06537](https://arxiv.org/abs/1706.06537), on 3D stratified gravitoturbulence, and Riols et al. (2020), [arXiv:2003.01167](https://arxiv.org/abs/2003.01167), on dust settling in 3D self-gravitating shearing boxes.

The [Figure 4 reconstruction](../benchmarks/discs/vertical-equilibrium/README.md)
compares the printed approximation with direct integration. A separate
exploratory normalization fits 13 measured half-density heights to within
0.74% but leaves differences in the error maps. The intended normalization
and the 3D settling comparison remain open.

Paper I describes paper II as hydrodynamical, so the first M6b target needs no magnetic field. Magnetised gas and dust discs would follow.

- [x] A pressureless dust fluid on the moving mesh. Its fluxes are separate from the gas fluxes because dust moves relative to the cells. [Results](../benchmarks/discs/dust/README.md), for stopping times up to about 1/Ω.
- [x] Drag coupling with equal and opposite momentum exchange. Small stopping times make it stiff, so the update must be implicit or exponential and stay accurate when the time step exceeds the stopping time. [Done](../benchmarks/discs/dust/README.md).
- [x] [Self-gravity of gas plus dust](../benchmarks/discs/joint-gravity/RESULTS.md) with shear-periodic horizontal images and vacuum vertical boundaries. The centred and displaced Gaussian columns and horizontal cosine product from [Eqs. 16 and 20](https://arxiv.org/html/2510.10070v2) pass, including the mean layer, a sheared product and short kicks to both fluids. The [gas-only comparisons](../benchmarks/discs/stratified-magnetic/README.md#gravity-in-a-vacuum) remain separate.
- [x] [Prescribed diffusion of the dust-to-gas ratio and vertical support](../benchmarks/discs/dust-support/RESULTS.md) for a low-loading limit of [paper I, Eqs. 4–10](https://arxiv.org/html/2503.13136v1). Constant and Epstein stopping and the concentration flux pass. The pressure prescription does not predict the turbulence.
- [x] A [3D vertically stratified magnetic gas box](../benchmarks/discs/stratified-magnetic/README.md) with stellar tide, vacuum self-gravity and reflecting gas walls. The cooled 48-plane case reaches 0.00976 of the central density with positive pressure. The wall model excludes outflow.
- [x] Extend the M6a shear-periodic lattice and vector potential to a stratified column with β cooling. The [17 evolution checks](../benchmarks/discs/stratified-magnetic/README.md#magnetic-support-growth-and-cooling) cover linear growth and short 3D disturbances. The cooled transverse energy differs by a factor of 2.60 on the original grids. The eight finer runs bring the 96 to 144 plane difference below 2.65% in both thermal models. Saturation and dust remain open.

Dependencies and blockers:

- Accepted 3D moving-mesh MHD. On 9 December 2026 M2 was closed as executed but not passed. The opt-in dual-energy closure restored positive vortex pressure, with a measured energy adjustment. The 12 December Drift recovery passed in the regular fixed/rigid scope. The prescribed deforming C02 families passed on 26 December. The [horizontal shear tests](../benchmarks/discs/magnetic-shear/README.md) cover the potential, mean field and cleaning scalar on a regular affine lattice. The vertical-field wall has its own tests on that lattice. Magnetic outflow boundaries remain open.
- M6a, for the shear-periodic boundary, self-gravity coupling and cooling.
- M3 has small two-node comparisons. Distributed storage, sheared halos and padded vertical FFTs for disc runs remain open. Riols et al. (2017) found results independent of box size only for horizontal sizes above about 40 scale heights.
- Paper I's analytic model also has turbulent dust diffusion and a stopping time that varies with gas density. Paper II will settle which of these the simulations need.

Validation outline. Its gates are frozen before runs:

- [x] Drag: relaxation of a uniform gas and dust velocity difference against the exponential solution, also with time steps far above the stopping time, and a dusty sound wave against its analytic dispersion relation. Total momentum is conserved to round-off. [Passed](../benchmarks/discs/dust/README.md).
- [x] Vertical structure: hydrostatic gas and dust profiles against paper I's exact solutions, including the self-gravitating $\mathrm{sech}^2$ gas slab, and dust settling against the terminal-velocity solution. The [gas slab](../benchmarks/discs/stratified-magnetic/README.md) and [low-loading terminal drift](../benchmarks/discs/dust-support/RESULTS.md) pass. The [joint equilibrium tests](../benchmarks/discs/joint-vertical/RESULTS.md) pass in the tightly coupled and trace-dust limits, including short moving-cell holds with drag recoil. They use prescribed support and do not measure turbulent diffusion.
- [x] Self-gravity: the 3D Poisson solve against analytic potentials with vacuum vertical boundaries. [Errors of 0.2% for a Gaussian layer and 1.4% for a wave on a 32³ grid](../benchmarks/discs/shearing-box/README.md).
- [x] Stratified gravitoturbulence of the gas against Riols et al. (2017). In the paper's box, with its start, grids and least density, [every registered limit holds](../benchmarks/discs/layer-turbulence/PROTOCOL.md#result-every-limit-holds) for cooling times of 20 and 10. With 128² columns Q is 1.15 and 1.18, 7% below the paper. The stress balances the cooling within 1%. There is one seed for each cooling time on this grid.
- [ ] Dust scale heights against Riols et al. (2020), then the paper II results.
  [Converting the archived gas histories to the published units](../benchmarks/discs/riols-comparison/README.md)
  gives mean Q near 1.19 for both long windows. Mean α changes
  from 0.02039 at β = 20 to 0.04214 at β = 10. The early resolution
  test failed. The [last dust maps](../benchmarks/discs/riols-comparison/profiles/RESULTS.md)
  yield four two-sided density crossings. Coarser bins raise their
  widths by 10.6–49.1%. The [matched RMS histories](../benchmarks/discs/riols-comparison/sampling/RESULTS.md)
  preserve the box-width failures. Simultaneous fitted gas heights
  and turbulent flux are unavailable for those runs.
  The [new dust observer](../benchmarks/discs/dust-flux/RESULTS.md)
  preserved native restarts and sampled the vertical flux. The
  initial concentration gradient was unresolved. With a [prescribed
  gradient and two streams](../benchmarks/discs/dust-flux/lanes/RESULTS.md),
  the inferred flux coefficient reversed sign in all 21 selected
  bins at both resolutions, as predicted. This short drag test
  leaves the turbulent dust comparison and paper II open.
  The [independent width comparison](../benchmarks/discs/matched-width/README.md)
  found that 90.99% of the excess vertical second moment came
  from dust outside half a gas scale height. Both changes in
  width exceeded the registered 15% limit.
  In the registered [comparison of dust heights](../benchmarks/discs/layer-dust/PROTOCOL.md#result-38-of-41-checks-hold-three-fail)
  in the turbulent gas 38 of 41 checks hold. With 128² columns the five heights are 5–18% above the paper on the same grid.
  The settling model with the measured diffusion misses its 20% limit at two sizes,
  and the finer grid does not lift the largest grains, whose layer is thinner than a cell on the coarse one.

**Gate (frozen before runs):** the drag, vertical-equilibrium and Poisson checks pass their registered tolerances, and then the 3D results are compared quantitatively with the target papers.

### M6c — Spirals in a self-gravitating shearing sheet

**Planned.** Reproduce the local spiral growth and transport measurements of
Van den Bossche & Gressel (2026), *Formation of spirals in early stage
protoplanetary discs*, [arXiv:2603.23317](https://arxiv.org/abs/2603.23317).
Estimate the cost of each stage and obtain owner approval before any runs.

The [paper](https://arxiv.org/html/2603.23317v1) uses a razor-thin,
nonmagnetic gas sheet with self-gravity and no cooling (§3 and Appendix B).
The box spans $32H$ on each side, with shear-periodic radial boundaries,
periodic azimuthal boundaries and Keplerian shear $q=3/2$. In the paper's
units $c_s=\Omega=1$, $H=c_s/\Omega$, $G=1/\pi$ and $\Sigma_0=1/Q$.
The comparison concerns spirals within the box. It cannot establish the
number of arms in a global disc.

The [sheet solver](../crates/mhd-vector-pot/src/shearing.rs) accepts
cellwise density, pressure and velocity perturbations and can use
[sheet gravity without cooling](../crates/mhd-vector-pot/src/shearing/gravity.rs).
The [turbulence example](../crates/mhd-vector-pot/examples/sheet-turbulence.rs)
starts with random velocities at uniform density and pressure.
The solver evolves energy and [IdealGas](../crates/mhd-core/src/lib.rs)
requires $\Gamma>1$. The [stress diagnostic](../crates/mhd-vector-pot/src/shearing/stress.rs)
requires cooling, integrates gravitational stress vertically and includes
an extra factor $2/(3\Gamma)$ in α.

- [ ] Before measurement, freeze the reference curves, mode definitions,
  sampling cadence, fit windows, tolerances, collapse criteria and stopping
  rules. Register the noise distribution and seeds as project choices.
  Section 3.2 gives amplitudes only.
- [ ] Prepare the uncooled sheet with 10% density noise and random velocity
  perturbations of $0.1c_s$ about the shear. Set $P=c_0^2\Sigma^\Gamma/\Gamma$
  from the perturbed density (Eq. 8). Add diagnostics for the shearing
  waves, azimuthal modes and stresses.
- [ ] Run the first pilot at 512² with $\Gamma=1.1$, $\Sigma_0=0.80$ through
  $\Omega t=50$. Compare the $(\ell,m)=(2,1)$ density wave with the isothermal
  linear solution (Eq. 7) and the amplification maps at $\Omega t=5$ and 15
  with Eq. 12. Measure the departure from linear growth (Figs. 4–5).
- [ ] Repeat at 1024² in the same box with matched initial modes. Compare
  growth rates, spectra and stress histories at common times against 512².
- [ ] Add the isothermal option $P=c_s^2\Sigma$ without an energy equation
  and check the shearing wave with and without gravity (Appendix C).
  Then reproduce all 15 cases in Table 1 at 2048² (64 cells per $H$).
  Combine $\Sigma_0=2/3$, 0.80, 0.90, 0.95 and 0.99 with isothermal gas
  and adiabatic gas at $\Gamma=1.1$ and $5/3$. Record runaway collapse
  separately from numerical failure and report the last resolved time
  for every early stop.

**Gate (to freeze before runs).** Compare the azimuthal growth rates,
especially $m=1$ for $\Omega t<15$, and the density spectra of surviving
runs at $\Omega t=50$ (Figs. 6–8). Divide the mean Reynolds stress and
the mean gravitational stress $\langle g_x g_y\rangle/(4\pi G)$ by
the mean pressure. Fit the growth of their sum, total α, for
$\Omega t<13$ (Eqs. 13–15, Figs. 9–12). Report the resolution dependence
and which cases collapse alongside the quantitative comparisons.

## Cosmological large-scale structure and galaxy formation

See the [planning windows and two-node memory estimates](DEVELOPMENT_STATUS.md#when-can-we-run-cosmology-with-gas-and-dark-matter)
for a small coupled demonstration, a 128³ scaling run and a 256³ validation target.

The [cosmological galaxy-formation slides (PowerPoint)](slides/cosmological-galaxy-formation.pptx) define the comoving variables and give the equations for gravity, moving-mesh magnetohydrodynamics and two-phase star formation.

The companion [code internals slides (PowerPoint)](slides/code-internals.pptx) trace the Rust solvers for gas, magnetic fields and collisionless particles. Benchmark figures illustrate the code paths for mesh motion, field reconstruction, timestepping and MPI exchange. Embedded movies and stills show the 2D Orszag–Tang mesh replay and a prescribed 3D Voronoi deformation.

The existing collisionless merger starts from two assembled galaxies in isolated, non-expanding coordinates. The cosmological target starts from small density fluctuations and follows the growth of haloes and galaxies. C1 is closed with one failed halo count on record. The C2 operator controls below can run independently. C3 depends on C2. [Isolated merger setup](galaxy/NBODY_MERGER_100.md#initial-conditions-and-evolution)

### C1 — Periodic dark-matter cosmology

- [x] [Experimental mutual TreePM](C1_TREEPM.md) with full second
  moments, direct leaves and block clocks. [Three static catalogs
  and fourteen short trajectories](../benchmarks/cosmology/treepm/README.md)
  exercised periodic seams, force errors, mixed clocks and restart.
- [x] [Static 64³ particle MPI comparison](../benchmarks/cosmology/treepm/README.md#newton-results).
  Peano–Hilbert ownership distributes reciprocal octree jobs over
  96 ranks. A separate FFT on rank zero supplies the long force.
- [x] Distribute storage and FFT work beyond the small synchronized 3D pilot.
  The [four-rank slab solve](../benchmarks/cosmology/treepm/SLABS.md)
  reproduced the rank-zero PM path byte for byte with 64³ particles
  and a 128³ force mesh. Each rank owned a quarter of the grid per
  phase. The median full step took 15.0% longer. In the later
  [rank-owned solver](../benchmarks/cosmology/treepm/distributed/README.md),
  each process stores its own particles, builds local trees and imports
  nearby cells. A clustered 128³ restart covered 14 steps and four bins.
  At 512³, four nodes reproduced the earlier final file with 696.8 s per
  step and 99.6 s mean wait. Cell summaries remain replicated and all
  trees rebuild at each finest substep. An [opt-in import filter](../benchmarks/cosmology/treepm/distributed/active-imports/RESULTS.md)
  saved 1.09% to 17.97% of particle rows in two simulated eight-rank
  steps. Cluster speedup remains unmeasured. This covers dark matter only.
- [x] Verify on the matched 3D cosmological initial conditions.
  Require convergence in opening angle, local and coarse time limits,
  PM resolution and softening separately. At a = 1 the
  [spline difference check](../benchmarks/cosmology/nonlinear-clock/softening/RESULTS.md)
  matched the independent force change to within 3.07 × 10⁻¹⁵ relative
  RMS. Halving ε from 0.01 changed the field by 50.37% in RMS.
  In [six short restarts](../benchmarks/cosmology/nonlinear-clock/softening/trajectories/RESULTS.md)
  over a = 1 to 1.0048 all three clock comparisons passed. The same
  softening change gave a velocity difference of 9.70 km/s RMS and
  added 67 same-group pairs without changing any binned halo count.
  This continuation does not test the original expansion history.
  The [late force comparisons](../benchmarks/cosmology/nonlinear-clock/late-force/RESULTS.md)
  passed the absolute limits. The errors did not fall monotonically,
  and none of the 64 direct-reference targets lay inside spline support.
  A [direct sum over all 2,339 affected particles](../benchmarks/cosmology/nonlinear-clock/late-force/close/RESULTS.md)
  and 128 dense neighbours passed all 36 limits. In both sets
  the origin error rose on each PM refinement.
  With the [physical Gaussian split held fixed](../benchmarks/cosmology/nonlinear-clock/late-force/physical/RESULTS.md),
  the origin and half-cell errors instead fell by about eightfold
  per refinement in all three sets. All 66 force comparisons passed
  on this snapshot. A [short PM trajectory study](../benchmarks/cosmology/nonlinear-clock/late-force/physical/trajectories/RESULTS.md)
  held this split fixed through a = 1.00030. On both clocks the position
  and velocity changes from 256³ to 512³ were 8.66 times smaller than
  from 128³ to 256³. All 216 groups kept the same members. The effect of
  the clock alone was larger than either mesh change. This comparison
  does not resolve the full-history halo count below.
  The [opening-angle comparison](../benchmarks/cosmology/nonlinear-clock/opening/RESULTS.md)
  found decreasing errors for both multipole orders on all three
  evolved catalogues. At z = 63 no group was accepted. The opening
  and original PM force measurements were static. A separate [trajectory
  comparison](../benchmarks/cosmology/nonlinear-clock/opening/trajectories/PROTOCOL.md)
  varies θ with the time intervals held fixed. [It passed](../benchmarks/cosmology/nonlinear-clock/opening/trajectories/RESULTS.md)
  over a = 1 to 1.0048. The [full histories with three softenings](../benchmarks/cosmology/nonlinear-clock/softening/histories/RESULTS.md)
  passed all 144 power comparisons between clocks and 23 of 24 halo counts.
  One count at the largest softening and coarsest clock missed its limit.
  Doubling ε changed the power by at most 0.34%.
  The [matched object study](../benchmarks/cosmology/nonlinear-clock/softening/histories/matched-objects/RESULTS.md)
  found 35 groups with 256–511 particles at ε = 0.02 comoving Mpc/h
  on the coarse clock and 42 with tighter local steps. GADGET-force
  gave 43 at ε = 0.01. Two joins added 72 and 98 members, while
  counts in fixed-radius spheres changed by zero and one particle.
  All 144 external power bands passed. The change of softening makes
  the external comparison diagnostic. The original halo failure remains.
  The [encounter study](../benchmarks/cosmology/nonlinear-clock/softening/histories/approaches/RESULTS.md)
  delayed a proposed timestep increase for one long-force interval
  when a pair crossed the softening radius. Position and momentum
  residuals against a finer clock fell for all 20 incoming and eight
  outgoing pairs in separate controls. The largest momentum RMS
  change over the full box was 0.447%.
  [Holding the finer step for one interval](../benchmarks/cosmology/nonlinear-clock/softening/histories/crossing-clock/RESULTS.md)
  reduced both residuals in all 28 pairs. Two [direct gravity
  restarts](../benchmarks/cosmology/nonlinear-clock/softening/histories/crossing-restart/RESULTS.md)
  reproduced six particle snapshots, six clock files and all 110
  holds. [Repeated crossings](../benchmarks/cosmology/nonlinear-clock/softening/histories/repeated-crossings/RESULTS.md)
  also preserved release, a second justified hold and immediate
  refinement. On 30 December 2026 the
  owner [closed this item](../benchmarks/cosmology/nonlinear-clock/softening/histories/closure.json)
  with that failed limit on record. No limit changed.

- [x] [Planar 50 Mpc/h demonstration](../benchmarks/cosmology/planar/README.md).
  Six REANA workflows at 64² and 128² passed the registered controls
  with collisionless matter and shared clocks. The measured long-wave
  amplitude differs by 0.3155% from theory.
  [Movie](images/c1_planar_20261212/collapse.mp4) · [Resolution check](images/c1_planar_20261212/resolution.png)

- [x] [Compare mixed particle steps on one nonlinear 64³ window](../benchmarks/cosmology/nonlinear-clock/RESULTS.md).
  On Newton, eight PM intervals with short-force substeps passed
  position and velocity limits with direct buckets and reciprocal
  quadrupole TreePM at θ = 0, 0.15 and 0.30. A 122-interval reference
  retained the decisions. Two PM intervals failed the position limit.
  Preserve these distinctions when selecting the common step.
- [x] Repeat convergence measurements at later times and through the
  full history. All [five adaptive histories](../benchmarks/cosmology/nonlinear-clock/MATCHED.md) agree in
  time step and mesh within the registered limits at three epochs.
  Earlier shared-step failures stay on record. Track halo membership as well as Fourier power. On
  this short window, the 0.005 shared step passed all four power bands
  yet changed 6,463 same-group pairs relative to the reference.
  [All 18 matched snapshots](../benchmarks/cosmology/nonlinear-clock/HISTORY.md)
  now have membership comparisons. Changing the mesh at fixed step
  changes 8,101,734 same-halo pairs at a = 1 despite passing all four
  power bands. In a [late restart](../benchmarks/cosmology/nonlinear-clock/LATE.md)
  from a = 1 to 1.0048, all six mixed clocks passed. Two shared steps
  failed both particle limits despite matching all four power bands
  and every retained group. All [five high-redshift starts](../benchmarks/cosmology/nonlinear-clock/ADAPTIVE.md#early-controls-and-full-history-launch-on-27-december-2026-utc)
  passed. The [coarse adaptive history](../benchmarks/cosmology/nonlinear-clock/CLOCKS.md)
  reached a = 1 with 976 mixed intervals in 1,664 steps. Its maximum
  relative momentum drift was 2.95 × 10⁻¹⁴. Reducing the local η
  fourfold with the same PM clock increased mixed intervals to
  1,230 and nearly doubled scheduled pair kicks. Halving the PM
  interval at the original η instead gave 1,896 mixed intervals
  over 3,328 steps and increased the kick count by 6.32%. The
  maximum relative momentum drift was 5.50 × 10⁻¹⁴. At 256³ the mesh
  run reached a = 1 with 1,953 mixed intervals in 3,328 steps.
  [Matching particle IDs](../benchmarks/cosmology/nonlinear-clock/particle-clocks/RESULTS.md)
  at a = 1 gave RMS displacements of 0.434 and 0.437 comoving Mpc/h
  from coarse when changing the PM cap and local η separately.
  Only 955 of the 2,622 largest displacements shared an ID across
  the two changes. The synchronized power and halo comparisons
  followed on 27 December.
  The [two outer force softenings](../benchmarks/cosmology/nonlinear-clock/softening/histories/SHORT.md)
  passed eight high-redshift starts and eight clustered restarts.
  The latter preserved all retained same-group particle pairs over
  the short interval. The [full histories](../benchmarks/cosmology/nonlinear-clock/softening/histories/RESULTS.md) are of 29 December.

The [periodic collisionless reference](C1_PERIODIC_DARK_MATTER.md) supplies
the comoving particle-mesh and Gaussian-split gravity foundation, including
block steps. The matched GADGET-4 power checks passed 0/12 bands at 32³ and
6/12 at 64³. The independent 64³ timestep comparison passed only 1/12
bands. Both shared-step campaigns remain failed. The adaptive histories
[pass](../benchmarks/cosmology/nonlinear-clock/MATCHED.md) under [#66](https://github.com/arm2arm/openmhd-rs-/issues/66).

- [x] Evolve a small dark-matter-only box in an expanding ΛCDM universe. Specify the expansion history, scale-factor integration and comoving units. Read the same high-redshift particle initial conditions as a pinned GADGET-4 run, with explicit mass, position and velocity conventions. The [64³ matched histories](../benchmarks/cosmology/nonlinear-clock/FOUNDATION.md) run from z = 63 to zero.
- [x] Compute periodic gravitational forces from the density contrast. Check the uniform-density force, the force and linear growth of a single density mode, and convergence with timestep and force resolution. All [16 analytic and code controls](../benchmarks/cosmology/nonlinear-clock/FOUNDATION.md#analytic-control-replay-on-27-december-2026-utc) pass. The linear test refines particles and mesh together. The nonlinear comparisons with shared steps failed.
- [x] [Adaptive steps match GADGET-4](../benchmarks/cosmology/nonlinear-clock/MATCHED.md) in 12 of 12 power bands, with differences up to 0.24%, and in both halo mass bins. Compare the matter power spectrum and halo mass function at matched redshifts using the same estimators and halo definition. Register tolerances and statistically resolved scales and mass bins before running. Archive the inputs, reference version, REANA outputs and measured differences. C1 passes when the analytic checks and matched-box comparisons meet those thresholds. [GitHub milestone](https://github.com/arm2arm/openmhd-rs-/milestone/1) · [Tracking issue #66](https://github.com/arm2arm/openmhd-rs-/issues/66)

### C2 — Gas and magnetic fields in an expanding box

- [x] [Shared-clock non-magnetic 3D controls](../benchmarks/cosmology/coupled-box/RESULTS.md).
  The amended static force, work and linear growth comparisons passed.
  Their 17 scalar histories repeated byte for byte with the MPI-capable
  source in serial mode. A separate four-case study reached 32³ per
  component. The two work estimates approach one another as both
  species are refined. The growth errors do not decrease monotonically.
- [x] [Compare softening at fixed resolution](../benchmarks/cosmology/coupled-box/RESULTS.md#how-the-spline-scale-affects-the-result).
  At 32³ per component, PM 128³ and ε = 1/32, the near-pressureless mode
  grew within 0.032% for gas and 0.041% for dark matter. Smaller ε worsened
  the gas error. Isolate sampling and relative lattice offsets before
  choosing adaptive softening.
- [x] [Test fixed 64³ growth on PM 128³](../benchmarks/cosmology/coupled-box/RESULTS.md#fixed-grid-growth-at-64-cells-per-axis).
  At ε = 1/64 the measured errors were −0.01040% for gas and −0.01265%
  for dark matter. At ε = 1/32 halving the step changed both growth
  factors by less than 0.00237%.
- [x] [Resume each large growth control](../benchmarks/cosmology/coupled-box/RESULTS.md#restart-from-a-saved-large-grid).
  The original executable reproduced every later row and all three
  endpoints exactly. Use [the same binary](../benchmarks/cosmology/coupled-box/RESTART64.md)
  when opening these checkpoints.
- [x] [Stop between scheduled writes and change MPI layout](../benchmarks/cosmology/coupled-box/RESULTS.md#rolling-mpi-restart).
  A checkpoint at step 3 of 8 continued from two ranks to four.
  Midpoint, rolling and final state comparisons all passed.
- [x] [Repeat first crossing on 96 ranks](../benchmarks/cosmology/coupled-box/RESULTS.md#two-node-first-crossing)
  at 8³ with replicated state and a shared timestep. Both rank-changing
  restarts reproduced the crossing time and central entropy.
- [x] [Measure gas compression and collisionless first crossing](../benchmarks/cosmology/coupled-box/RESULTS.md#first-crossing).
  All four 8³ and 16³ controls passed the registered reversal,
  time refinement and gas diagnostics. The original source adds
  too much work during infall.
- [x] [Compare the discrete field with integrated layers](../benchmarks/cosmology/coupled-box/RESULTS.md#gravity-reconstructed-from-the-recorded-states)
  and [reconstruct local heating](../benchmarks/cosmology/coupled-box/RESULTS.md#where-the-thermal-energy-went)
  across 1,412 accepted steps. The work and kinetic terms disagree
  early in infall. The pressure issue persists under time refinement.
- [x] [Compare two gas reconstructions with one integrated layer potential](../benchmarks/cosmology/coupled-box/RESULTS.md#gas-reconstruction-on-the-same-layer-force).
  Both reconstructions failed the physical tests. At 8³ each lost
  pressure. At 16³ the finer clock gave only 75–78% of the minimum
  adiabatic thermal energy. These are isolated diagnostics.
- [x] [Compare the fixed 32³ layer cases with 16³](../benchmarks/cosmology/coupled-box/RESULTS.md#energy-at-matched-spatial-resolution).
  The density difference on common volumes stayed below 0.62% in the
  finer-clock runs. Native thermal energy changed by a factor of about
  three. The [local budgets](../benchmarks/cosmology/coupled-box/RESULTS.md#local-heat-loss-during-first-crossing)
  identify the main loss in the difference between work on transported
  mass and kinetic energy added by the impulses.
- [x] Reconcile the gas momentum and work sources. The
  [opt-in face source](../benchmarks/cosmology/coupled-box/RESULTS.md#gravitational-work-and-positivity)
  balances transported work but loses pressure at all three tested
  softening lengths. Preserve those rejections. [First-update bounds](../benchmarks/cosmology/coupled-box/RESULTS.md#can-sharing-work-alone-prevent-the-first-loss)
  rule out a change of work shares alone at 8³. A [reflected closing
  impulse](../benchmarks/cosmology/coupled-box/paired-impulse/RESULTS.md)
  balances first-step work in all 12 layer cases. Each still fails local
  entropy. The [first-step decomposition](../benchmarks/cosmology/coupled-box/entropy-projection/README.md)
  separates initial cell averaging from flux errors. At 32³ the latter
  explain 89% of the worst Drift loss. The [face ledger](../benchmarks/cosmology/coupled-box/entropy-faces/RESULTS.md)
  locates it in the first flux evaluation. A separate [viscosity trial](../benchmarks/cosmology/coupled-box/entropy-viscosity/RESULTS.md)
  passed all 12 first steps at the cost of dissipating more than twice
  the minimum heat deficit. At a [common endpoint](../benchmarks/cosmology/coupled-box/common-viscosity/RESULTS.md)
  the smallest common impulse passed all 12 scaled cases. It dissipated
  1.18 to 1.97 times the deficit. Heating fell on refinement with
  limited linear reconstruction and peaked at 16³ with Drift.
  In the [16³ to 64³ refinement](../benchmarks/cosmology/coupled-box/common-viscosity/refinement/README.md)
  all 24 cases passed entropy and work checks. Both reconstructions
  added less heat on finer grids. Drift passed the clock test. Limited
  linear failed at 16³. In the [eight to 64 interval study](../benchmarks/cosmology/coupled-box/common-viscosity/tail/README.md)
  both methods passed on that grid. The original failure reflects
  a loss of cancellation between layers. The excess over the summed
  deficits still grows with the linear method. The [work decomposition](../benchmarks/cosmology/coupled-box/common-viscosity/source-split/README.md)
  shows why the reflected impulse needs a separate force check.
  With limited linear reconstruction at 16³, refining eight intervals to
  64 leaves the absolute work mismatch near 271 parts per million of the
  initial thermal energy. The correction still changes 3.75% of the
  closing impulse. The [initial force and power integrals](../benchmarks/cosmology/coupled-box/common-viscosity/covariance/RESULTS.md)
  show a larger force error with the correction on all three grids.
  At 64³ the nominal error of 0.0816% rises to 0.4997% or 0.5649%.
  A [smooth material sheet](../benchmarks/cosmology/coupled-box/material/RESULTS.md)
  with moving layer boundaries closed the mechanical work budget
  to 5.11 × 10⁻²⁰ in all 45 intervals. On the finest clock the
  maximum density difference grew from 4.49 × 10⁻⁸ to 6.03 × 10⁻⁸
  on grid refinement. [Using the same 16 mass intervals](../benchmarks/cosmology/coupled-box/material/RESULTS.md#why-the-largest-density-difference-grows)
  reduced the second difference to 1.38 × 10⁻⁸. Pressure dominated
  the width difference at both original maxima.
  This one-dimensional isentropic model omits
  shock heating and changes the initial velocity representation.
  Check momentum, energy, local entropy, central heating and pressure
  together before extending the short interval to 3D.
  **Closed on 30 December 2026 with the 3D moving mesh of the gas box.** Mass that moves between
  cells takes the work of gravity from the heat. Before the fold, momentum, energy, entropy, heat and
  pressure of the [plane collapse](../benchmarks/cosmology/gas-box/angle/heat/README.md#before-the-fold) hold together at 64³:
  energy is open by at most 0.034%, the heat is within 0.3% of the exact one and near the plane within 1.3%.
  In the full box the energy equation closes to 0.09% of the kinetic energy. The failures above stay recorded.
- [x] Resolve the gas shock and quantify heating before the fold.
  - The [affine inertia control](../benchmarks/cosmology/gas-box/shock/planes/inertia/RESULTS.md)
    on 30 December missed the 30% front and 10% heat limits with
    +47.54% and +11.67% at a = 1.20. The [subcell work check](../benchmarks/cosmology/gas-box/shock/planes/subcell/RESULTS.md)
    preserved impulse balance but increased heat-profile errors at the finer
    resolutions. Neither candidate advances to live feedback.
    The [internal node trial](../benchmarks/cosmology/gas-box/shock/planes/subcell/crossing/relative/flux/coupled/node/RESULTS.md)
    increased work error by 0.97–2.59% in all 24 comparisons and stays disabled.
  The [archived profiles](../benchmarks/cosmology/coupled-box/shock-profile/README.md)
  quantify pre-fold heating. At 32³ the two fine-clock runs still
  had 11.36% and 16.10% of gas mass below the entropy bound. None
  of 1,323 post-fold snapshots supported a two-sided jump measurement.
  The [isentropic reference](../benchmarks/cosmology/coupled-box/material/precursor/RESULTS.md)
  reached the last common epoch before the fold on all six clocks
  and grids. On the finer clock at 32 layers its integrated heat
  was 1.17% below Drift and 1.86% below limited linear. Velocity
  variation inside the same slabs carried kinetic energy equal to
  12.52% of the reference heat. The comparison keeps this separate.
  In a separate [Mach-two gas collision](../benchmarks/cosmology/coupled-box/material/collision/RESULTS.md)
  the two measured shock speeds reached 0.87499 versus 0.875.
  All three profile errors fell on grid refinement. Time refinement
  increased some errors. This control omits gravity and expansion.
  [Subtracting common compression](../benchmarks/cosmology/coupled-box/material/collision/strain/RESULTS.md)
  reduced all three profile errors at 256 layers on the finer clock,
  but pressure variation grew with spatial refinement. On the coarser
  clock the 256-layer iteration stopped at step 1,258, because rounding
  of the positions kept it in a cycle. [Closing speeds taken from the
  velocities](../benchmarks/cosmology/coupled-box/material/collision/strain/velocity/RESULTS.md)
  removed the cycle. All six cases then passed, and the other results
  changed by less than 1e-10. This pressure may now be registered for
  the expanding sheet. The growing pressure variation stays open.
  In the [expanding sheet with live particles](../benchmarks/cosmology/coupled-box/material/crossing/RESULTS.md)
  the 64-layer gas already held 8.95% more heat than the reversible
  run before the cold fold on the finer clock. All 90 fine-grid
  samples after the fold through the second release passed the
  independent jump checks. [Including entropy](../benchmarks/cosmology/coupled-box/material/crossing/jump/RESULTS.md)
  ruled out a common ideal shock in all 90. The 64-layer solve
  on the coarser clock stopped at step 173. On the preceding
  boundary the [pressure response](../benchmarks/cosmology/coupled-box/material/crossing/iteration/RESULTS.md)
  had spectral radius 0.5174 against 0.2418 at the finer step.
  [Reducing the trial gas correction](../benchmarks/cosmology/coupled-box/material/crossing/relaxed/RESULTS.md)
  let both clocks reach a = 0.625 with the original convergence test.
  None of 282 samples after the fold supported a joint jump.
  At [128 layers](../benchmarks/cosmology/coupled-box/material/crossing/refine/RESULTS.md)
  the pre-fold heat excess fell to 2.49%. The jump test still
  rejected all 563 post-fold frames. Comparing the same physical
  intervals on both grids increased the measured entropy shortfall
  on refinement at every one of 36 comparable epochs.
  At both 128-layer rates the [two cells beside the steepest pressure drop](../benchmarks/cosmology/coupled-box/material/crossing/budget/RESULTS.md)
  produced 89% of the post-fold entropy per side. The moving window
  changes which layers it includes. Those exchanges reversed the sign
  of the late momentum change at 128/768. The ideal jump remains unresolved.
  [Exact pressure work along the recorded paths](../benchmarks/cosmology/coupled-box/material/crossing/budget/affine/RESULTS.md)
  raised the post-fold K change by 0.01175% at 128/768. All 751
  samples per side retained their jump verdicts. The much larger
  spatial and trajectory contributions have opposite signs. The
  [paired pressure experiment](../benchmarks/cosmology/coupled-box/material/crossing/paired/RESULTS.md)
  kept 128 layers and 128 particles. Applying the dissipative pressure
  to pairs raised pre-fold excess heat from 2.49% to 8.91% at both
  clocks. The original 64-layer result was 8.95%. After the fold,
  live motion offset 99.5% of the increase predicted on the original
  paths. Native entropy and jump ranges overlapped on 140 of 188
  and 279 of 375 samples per side. The [same physical intervals](../benchmarks/cosmology/coupled-box/material/crossing/paired/support.png)
  admitted no overlap at any of the 188 common epochs. A
  [joint solution](../benchmarks/cosmology/coupled-box/material/crossing/paired/states/RESULTS.md)
  found one consistent pair of gas states at all of those 140 and 279
  native samples per side. The same test missed the known shock in 3
  to 12 of 32 isolated samples. The shock remains unresolved.
  With the [common-strain pressure](../benchmarks/cosmology/coupled-box/material/crossing/strain/RESULTS.md)
  the pre-fold heat excess at 128 layers fell from 2.49% to 0.039%, so
  98% of it had come from the pressure law. No front appeared through
  a = 0.461. The group to a = 0.625 failed: at a = 0.569 one of three
  runs needed more than 32 trials. The other two show a first front
  near a = 0.54 on 128 layers, which contradicts an ideal shock.
  In 3D the [moving mesh of the galaxy program](../benchmarks/cosmology/gas-box/shock/PROTOCOL.md) follows the same kind of
  collapse against an independent solution. With 64³ cells its heat before the fold is within 0.23% of pure compression,
  on two clocks. After the fold two registered runs broke down, because
  [sites ran into each other](../benchmarks/cosmology/gas-box/shock/MERGING.md#result-failed). A
  [third registration](../benchmarks/cosmology/gas-box/shock/HALF.md) that joins light cells runs through. At a = 1.5 its total heat is
  within 0.2% of the reference, but the profiles of density and heat miss their limits at 64³.
  A [fourth registration](../benchmarks/cosmology/gas-box/shock/STACKS.md) with smoother gravity and cells that move in stacks
  keeps every limit at 64³ on both clocks and at 128³.
  **Closed on 31 December 2026 for the 3D moving mesh of the galaxy program.** At 128³ the heat before the fold is within 0.7% of pure compression.
  After it the profiles of density and heat are within 4.8% and 2.8% of the independent solution, and all errors fall from 32³ to 64³ to 128³.
  This holds for a plane wave. The one-dimensional solver and the first three registrations keep their failures.

- [x] [Planar pilot with gas and collisionless matter](../benchmarks/cosmology/planar-gas/README.md).
  Six REANA workflows covered uniform expansion, growth and collapse
  with a shared PM field, predictive Lloyd motion, conservative insertion
  and synchronized time. The 3D and magnetic tests below remain separate.

- [x] [Test regularized 3D gas with live dark matter](../benchmarks/m4/adaptation/GRAVITY.md) over four short PM intervals without expansion, including two splits, two merges and local gas steps.
- [x] Check the evolution of the gas quadrature sites against a refined force reference. Bound sampling error and memory as the mesh changes. Repeat with expansion and reciprocal short-range forces.
  The [live comparison](../benchmarks/cosmology/volume-expansion/sites/RESULTS.md)
  covers 27 continuously deforming product cells and 27 particles.
  All 64 fresh sampling refinements reduced the mass-weighted RMS
  error. At the finest level during expansion the peak particle
  error was 1.80 × 10⁻⁷ with fresh sites and 1.88 × 10⁻⁶ with retained
  sites. The largest rule used 42,473,376 bytes of arrays. Peak
  resident memory reached 64,876 KiB. Split and merge with expansion,
  long histories and general cell shapes remain outside this result.
  The [volume-integrated reference](../benchmarks/m4/adaptation/volume/README.md)
  now covers 4³, 8³ and 16³ periodic PM meshes. Refined tetrahedral
  samples approached the integrated forces for gas and particles.
  The [retained samples and constrained volume weights](../benchmarks/m4/adaptation/volume/remap/README.md)
  have now been compared through four shared gravity intervals.
  At 8³ the respective gas acceleration RMS differences from the
  uncorrected integral were 1.464 and 0.006211. Both differences grew
  with finer PM sampling. [Refining the retained sites](../benchmarks/m4/adaptation/volume/remap/sampling/RESULTS.md)
  reduced the 8³ gas error to 0.1161, against 0.0005155 with fresh sites.
  The first split alone separated these forces, before drift or kicks.
  [Rebuilding the volume weights in batches](../benchmarks/m4/adaptation/volume/stream/RESULTS.md)
  matched 35 cached forces and all 16 live checkpoints. On a static
  32³ product, the 4,096-node batch limit reduced peak resident memory
  by 11.7% and increased force time by a factor of 8.90. Expansion
  and reciprocal short-range forces were absent.
  The [centroid transport test](../benchmarks/m4/adaptation/volume/transport/README.md)
  now covers periodic translation, shear and mass changes. It leaves
  grid dependence and energy drift in the short two-species runs.
  The [common translating grid](../benchmarks/m4/adaptation/volume/grid/README.md)
  removes the measured boost response for prescribed uniform motion.
  The work audit leaves a gas residual even with edits disabled.
  The [face transfer replay](../benchmarks/m4/adaptation/volume/work/README.md)
  reproduces that residual on equal and mixed clocks. Both candidate
  energy allocations worsen the minimum local entropy ratio. Changing
  just the particle gather would leave a net impulse. The [passive
  entropy comparison](../benchmarks/m4/adaptation/volume/work/entropy/RESULTS.md)
  preserved all twelve synchronized gas and particle states. The donor
  and centred estimates gave 40 and 112 negative local residuals per
  256 updates respectively, with either PM grid or no force. Separate
  advective uncertainty from heating and compare reciprocal updates.
  The [expanding volume control](../benchmarks/cosmology/volume-expansion/RESULTS.md)
  kept net force below 5.04 × 10⁻¹⁹ on 27 deforming cells and 27
  particles with reciprocal short forces. Both restarts matched.
  Halving the step reduced the energy defect by just 0.025%.
  [Motion of the extended gas weights](../benchmarks/cosmology/volume-expansion/ASSIGNMENT.md#what-the-archive-shows)
  contributed about eleven times the magnitude of the PM mass
  transfer with opposite sign. [Width changes](../benchmarks/cosmology/volume-expansion/SHAPE.md#results)
  supplied 56.1% of that signed motion term in the expanding
  four-step 30³ case. With an [independent periodic kernel](../benchmarks/cosmology/volume-expansion/adjoint/RESULTS.md),
  the moving force closed the instantaneous power balance but
  differed by 34.72% RMS from the physical gas force at the final
  sample. Test the short forces, long-time errors
  and storage on larger, changing meshes.

The first target for joint collapse is non-radiative gas plus dark
matter. Star formation is a later C3 question. A regularized mesh
or a gas-only collapse cannot test the shared gravitational potential.

The first adaptive 3D coupled target is **64³ dark-matter particles and 64³
initial moving gas cells**. Follow the flow with regularized Voronoi
generators. Test conservative split and merge separately from compression
by mesh motion. Open refinement headroom beyond the current 64³ geometry
limit only with measured memory and topology checks. Transfer gas integrals
by overlap, reconstruct A, specify cleaning-scalar transfer, and recheck
curl, mean magnetic field, energy and independent divergence operators.
For gravity, compute long-range modes with periodic PM and the complementary
short-range force with a Barnes–Hut octree, including a quadrupole
comparison. Check reciprocal impulses, potential derivatives and mixed
clocks against exact short-range sums before attempting adaptive collapse.

The intermediate comparisons below have separate gates. The [first
protocol](../benchmarks/cosmology/coupled-box/README.md) covers the fixed,
zero-field subset of steps 1 and 2. Register each extension before running.

1. In a non-expanding periodic box, deposit gas and particles on the
   same gravity mesh. Verify a homogeneous solution and reciprocal
   gas–particle impulses. Compare the changes in gas, particle and
   potential energy as force spacing and time resolution vary separately.
2. In an expanding box, verify homogeneous expansion, then the growth
   and phase of a single density mode in **both** components. Include the
   separate pressureless and adiabatic limits and monitor expansion work.
3. Follow planar collapse past the first particle crossing. Measure the
   gas shock position, density and entropy profiles separately from the
   collisionless phase-space structure. Repeat at higher resolution and
   compare synchronized, individual-step and cross-rank runs.
4. Proceed to matched 3D initial conditions only after these controls.
   Compare the gas and dark-matter spectra, halo masses and baryon
   fractions over preselected resolved scales. The M4 split/merge
   comparison must demonstrate conservation before enabling refinement.

- [ ] Build on C1 and the validated moving 3D MHD operators. Review the scale-factor conventions for gas, magnetic field and vector potential in Appendix A, and couple gas and dark matter to the same periodic gravity solver. [Equation map](PAPER_IMPLEMENTATION_SPEC.md)
- [ ] Verify homogeneous adiabatic expansion and magnetic flux freezing, then compare a non-radiative gas and dark-matter box with AREPO from matched initial conditions. Measure convergence, baryon mass conservation and independent magnetic-divergence diagnostics. [AREPO cosmological examples](https://arepo-code.org/wp-content/userguide/simtypes.html#cosmological-simulations)
  The [isolated magnetic expansion test](../benchmarks/cosmology/magnetic-expansion/RESULTS.md)
  passed the homogeneous limits. The Alfvén wave failed joint refinement.
  Holding the transverse lengths fixed improved the error but gave only
  a factor of 1.37 at the original cadence against a required two.
  The [in-place expansion source](../benchmarks/cosmology/magnetic-expansion/HARMONIC.md)
  reproduced the reset waveform at N = 8 after a guide rounding fix.
  [Separating the time error](../benchmarks/cosmology/magnetic-expansion/TIME_SPLIT.md#results-on-27-december-2026-utc)
  shows near cancellation at N = 16. The magnetic remainder changes
  by 1.88 × 10⁻⁵ when the transverse width doubles at N = 32.
  At the initial instant the [crossed screen comparison](../benchmarks/cosmology/magnetic-expansion/screen/RESULTS.md)
  attributes 98.95% of the signed width effect to the factor multiplying
  the curl solve's diagonal. With an [opt-in longest-side scale](../benchmarks/cosmology/magnetic-expansion/extent/RESULTS.md)
  the joint error fell by a factor of 3.91 to 3.99 from 16 to 32
  cells per wavelength on both clocks and widths. The volume scale
  failed three of the six comparisons. The [in-place source](../benchmarks/cosmology/magnetic-expansion/extent/live/RESULTS.md)
  reproduced all eight longest-side waveforms with 272 identical
  checkpoints after restart. The [Appendix A review](../benchmarks/cosmology/magnetic-expansion/CONVENTIONS.md)
  derives the project fluxes and identifies differences in the printed
  pressure, momentum and energy fluxes and magnetic source. With
  [both species sourcing gravity](../benchmarks/cosmology/magnetic-expansion/joint/RESULTS.md)
  two homogeneous 8³ boxes reproduced the analytic expansion ratios
  and all 34 restart states. Symmetry suppressed the accelerations.
  In [eight warm boxes](../benchmarks/cosmology/magnetic-expansion/growth/RESULTS.md)
  a uniform transverse field slowed the growing compression. The
  gas growth error fell from 0.391% to 0.138% on the 64-step guide
  pair. The particle error rose from 0.048% to 0.144%. All growth,
  phase, clock and work checks passed on these fixed cells.
  The [moving-plane comparison](../benchmarks/cosmology/magnetic-expansion/growth/motion/COMPARISON.md)
  preserves all eight linear and four compact growth failures at 8³.
  With the five-cell product reconstruction all 20 cases and 468
  restart comparisons passed. On moving cells the 64-step guide
  gas error fell from 1.176% at 8³ to 0.330% at 16³. The dark
  error rose from 0.052% to 0.144%. The [local flux error](../benchmarks/cosmology/magnetic-expansion/growth/motion/flux/README.md)
  fell by a factor of 6.14 relative to the same guide-field scale.
  The calculation assumes reflection symmetry, rectangular cells
  and centroid gravity. General flux freezing remains open.
  [Halving the softening](../benchmarks/cosmology/magnetic-expansion/growth/motion/half/RESULTS.md)
  improved all eight dark matter results at 16³ and worsened
  all 16 gas results, with all original physical limits still met.
  [Integrating the force from dark particles over the gas volume](../benchmarks/cosmology/magnetic-expansion/growth/motion/half/force/README.md)
  restored the expected sign of the initial gas response.
  [Integrating both gas interactions during evolution](../benchmarks/cosmology/magnetic-expansion/growth/motion/volume/RESULTS.md)
  recovered the sign for all 16 matched softening comparisons.
  All 40 histories passed the planar limits, including 936 exact
  restart comparisons. Against centroid gravity at the same
  softening, absolute gas growth errors improved in 24 of 32 cases
  and dark matter errors improved in eight. The method requires
  transverse symmetry.
  At equal finest drift width, [individual dark pair clocks](../benchmarks/cosmology/magnetic-expansion/growth/motion/volume/dark-steps/RESULTS.md)
  cut scheduled half kicks by 22.95–24.93%. All 42 endpoint errors
  against a finer reference increased. Tighter clocks reduced them.
  All 484 checkpoint comparisons matched. Synchronized stepping
  remains the default.
  The [synchronized moving-volume cases](../benchmarks/cosmology/volume-expansion/magnetic/RESULTS.md)
  passed all 32 intervals and four restart comparisons with 27 live
  gas cells and 27 particles. With a transverse guide field the
  expanding offset case retained a positive energy defect of
  1.304 × 10⁻¹⁰ in code units. Halving the time step changed that
  defect by only 0.027%. [Integrating the work over both cell volumes](../benchmarks/cosmology/volume-expansion/magnetic/transport/RESULTS.md)
  reduced the four-step residual to −1.092 × 10⁻¹³. A separate
  calculation attributes almost all the remainder to dark self-gravity
  on the particle mesh. The update costs about twice as much and nine
  cells in the guide case lost log entropy. General cosmological gauge
  cleaning and energy convergence remain open. The separate gas solver without a magnetic field has run the
  [matched box against AREPO](../benchmarks/cosmology/gas-box/arepo/README.md). Two of its seven limits failed.
  In the [nonradiative z = 1.5 comparison](../benchmarks/cosmology/formation-history/host/matched/ancestry/native/epoch7/README.md),
  original dark IDs identify all eight lower-mass reference pairs and
  the one higher-mass pair across both grids. The largest gas power
  difference below 0.4 h/Mpc falls from 8.22% to 2.67%. All eight groups
  have higher associated gas fractions in OpenMHD at both resolutions.
  [Enclosed profiles](../benchmarks/cosmology/formation-history/host/matched/ancestry/native/epoch7/PROFILES.md)
  at 64³ show a median gas mass excess of 60% inside 200 physical
  kpc/h, falling to 2.8% inside 800 kpc/h. In a separate
  [transport work experiment](../benchmarks/cosmology/formation-history/host/matched/ancestry/native/epoch7/work/README.md),
  suppressing that term reduces the inner excess to 2.4% but fails
  the energy limit on both grids. A [donor-density test](../benchmarks/cosmology/formation-history/host/matched/ancestry/native/epoch7/work/slip/README.md)
  restores the first mass moment in a bounded box. In one step
  from z = 1.5 the absolute work changes sum to 6.17 and 3.77 parts
  per million of absolute transport work at 32³ and 64³ respectively.
  [One, three and eight MPI processes](../benchmarks/cosmology/formation-history/host/matched/ancestry/native/epoch7/work/slip/mpi/README.md)
  matched every cell record. At 200 physical kpc/h the medians
  across eight haloes were 5.84 and 4.01 parts per million.
  The correction stays opt-in. C2 stays open.
  With a [magnetic field](../benchmarks/cosmology/gas-box/magnetic/README.md) the 64³ box keeps its own limits, but three of
  thirteen against AREPO fail. In the thinnest gas the field is 1.6 to 1.7 times too strong.
  The [serial dark gravity controls](../benchmarks/cosmology/gas-box/magnetic/clocks/README.md)
  give an exact shared-step match at bin zero. In a 4³ box two dark
  particles used eight substeps while 62 stayed on the outer clock.
  The field still advances with the gas. On the common clock the
  [periodic MPI control](../benchmarks/cosmology/gas-box/magnetic/divided/README.md)
  and [bounded galaxy](../benchmarks/galaxy/carried-mpi/README.md)
  each matched eight two-step physical histories bit for bit, including
  restarts between two and three ranks in both directions. These
  [#561](https://github.com/arm2arm/openmhd-rs-/issues/561) runs use
  the carried field with 16³ gas cells. The galaxy retains global gas
  around gravity and has final normalized divergence of 0.125 and 0.127.
  The [distributed dark clock follow-up](../benchmarks/cosmology/gas-box/magnetic/divided/blocks/README.md)
  matched all nine physical comparisons exactly, including two changed-rank
  restarts and bin zero against the shared clock. At the first gas step,
  2,048 dark particles used two subintervals and 2,048 used four.
  The gas and magnetic field still synchronize at each outer step.
  The [MPI box with stellar sources](../benchmarks/cosmology/formation-history/magnetic/README.md)
  now advances the carried field with feedback at fixed gas count.
  Distributed validation of the full MHD method, mesh adaptation with
  fields and multi-node scaling remain open.

- [x] [Gas and dark matter in a box to today](../benchmarks/cosmology/gas-box/README.md) with the separate
  gas solver that has no magnetic field. The 32³, 64³ and 128³ boxes of 50 Mpc/h passed all five
  registered limits at z = 0. Their gas temperatures have not converged.
  The separate [collapse of cold gas to a plane](../benchmarks/cosmology/gas-box/collapse/README.md) failed on Linux
  until 29 December 2026. It passes with a new mesh motion, which new boxes use after a [comparison](../benchmarks/cosmology/gas-box/motion/README.md)
  at 32³ and 64³. [Joining and splitting cells](../benchmarks/cosmology/gas-box/refinement/README.md) halved the
  temperature at 32³ and was withdrawn. At 64³ the box [compares with AREPO](../benchmarks/cosmology/gas-box/arepo/README.md) from the same first
  state in five of seven registered measures. The mass and temperature of the largest halo differ by 7.7% and 12.9%, above their limits.
  Since 30 December the mesh [steers only cells with a wide face](../benchmarks/cosmology/gas-box/angle/README.md). That keeps the cell masses even
  at all densities and brings the mean temperature within 2.3% of AREPO. The same two measures of the halo still miss, by 7.0% and 10.9%.
  The [cause](../benchmarks/cosmology/gas-box/angle/heat/README.md) is an energy that AREPO gains from nowhere, a fifth of its heat at 64³. Without the
  term that prevents this, all seven limits hold at 32³ and 64³ and both programs gain the same energy within 2%.

### C3 — Galaxy formation in large-scale structure

The [C3 milestone](https://github.com/arm2arm/openmhd-rs-/milestone/2)
tracks two new physical inputs requested on 30 December. Keep the
non-radiative C2 box and the direct primordial `stars-zero-uv` model as
separate controls. The latter already includes the evolving microwave
background. See [the source model](galaxy/COSMIC_STARS.md#radiation-and-cooling-in-cosmological-runs).

The [31 December MPI controls](../benchmarks/cosmology/formation-history/magnetic/README.md)
couple the field to stellar births, winds, a single black hole and
individual short gravity steps. All eleven small comparisons matched
exactly. Changing from eight to four ranks on the 32³ redshift-four
parent preserved physical rows, fields and source history. All three
[64³ comparisons](../benchmarks/cosmology/formation-history/magnetic/README.md#eight-versus-sixteen-ranks)
on eight and sixteen ranks matched exactly, including the adaptive
particle schedules. Synthetic UV raised final thermal energy by 17.84%
at 32³ and 7.81% at 64³. The coarse runs produced no stellar particles
and the finer runs each produced one. A resolved halo population and
validation of physical radiation and cooling inputs remain requirements
for C3.

The [matched synthetic UV experiment](../benchmarks/cosmology/ultraviolet/README.md)
now runs on both source paths. The 8-to-16 rank continuation reproduces
the physical rows exactly. In this series, changing the UV cap from
0.05 to 0.001 dex changes the sampled star count from one to two.
The [16 matched source histories](../benchmarks/cosmology/ultraviolet/paired/README.md)
show a thermal increase of 7.86–7.94% on average at 64³, versus about 18%
at 32³. No matched UV pair changed the sampled birth count. The
[one-zone histories](../benchmarks/cosmology/ultraviolet/reference/README.md)
converge while all nine fixed-threshold pressure comparisons miss.
The [pressure scans](../benchmarks/cosmology/ultraviolet/onset/README.md)
locate all 22 ordinary joins at 10⁴ K. Six illuminated thermal scans
fail the full density search. The production calibration is unchanged.
The [four-axis interpolation study](../benchmarks/cosmology/cooling-tables/README.md)
includes a bounded hot carbon control. Its [expanding comparisons](../benchmarks/cosmology/cooling-tables/coupled/README.md)
use the same primordial composition at two gas resolutions.
The [low-temperature carbon experiment](../benchmarks/cosmology/cooling-tables/cii/expanding/mpi/README.md)
passed 19 MPI controls, including two-to-four rank restarts in a
uniform 16³ volume with no ionizing radiation. All eight [manufactured
feedback controls](../benchmarks/cosmology/cooling-tables/coupled/feedback/README.md)
passed for ordinary and star-forming gas. The largest four-to-eight
step change in formed mass was 0.0684%. The physical FG20 run,
threshold choice under UV, physical enriched multiphase gas and converged
galaxy population remain open.

- [ ] [#546](https://github.com/arm2arm/openmhd-rs-/issues/546) Couple the evolving ultraviolet background to H I, He I and He II ionization and heating. Specify the treatment before the table begins, resolve the reionization transitions in time and check the thermal history, energy budget and star formation threshold. Verify that serial, MPI and restarted runs use the same rates. Use a matched zero-UV control.
  - In [12 evolving 64³ histories](../benchmarks/cosmology/ultraviolet/onset/volume/evolving/README.md)
    under synthetic UV or zero UV, all fixed controls matched the archived
    histories. With UV the moving ionized target reduced gross formation
    by 75.0–78.2%. The atomic target produced none. The default stays
    fixed. Physical reionization and a resolved population remain open.
  - The [wind-enabled threshold check](../benchmarks/cosmology/ultraviolet/onset/volume/README.md)
    recovered the box calibration of 0.049076 H cm⁻³. The synthetic UV
    pressure exceeds its ionized target by 14.69% at a = 0.205.
    In a 1 Myr source calculation on the standard 64³ endpoint,
    matching ordinary gas at 10⁴ K lowered gross formation by 75.1%.
    The changed-rank restart gave identical responses. Only two
    cells formed stars under the fixed rule. Keep the calibration
    unchanged pending an evolving comparison with physical rates.
- [ ] [#547](https://github.com/arm2arm/openmhd-rs-/issues/547) Add cooling and heating tables that depend on physical density, temperature, redshift and metallicity. Record composition, radiation, units, provenance and input hashes. Test interpolation and bounds, recover the matched primordial limit and measure enriched gas cooling times, equilibrium, energy conservation and convergence in a matched expanding volume. Count each UV and microwave term once.
  - In the [expanding enrichment test](../benchmarks/cosmology/cooling-tables/coupled/feedback/expanding/README.md),
    the opening abundance controlled the first step. Fresh metals changed
    cooling on the second. A two-rank checkpoint restored on three simulated
    ranks matched exactly. An earlier step could leave the table after
    stellar return. The corrected solver rejects that trial on every owner.
    The metal dependence is manufactured. Physical enriched rates remain open.
  - In [uniform hot gas](../benchmarks/cosmology/cooling-tables/coupled/fuel/README.md)
    carbon increased the integrated cooling loss by 0.347% and the
    conditional Bondi rate by 0.00151%. The initial serial comparison
    failed exact budget agreement. Four pairs using the divided solver
    at both rank counts agreed exactly. A prescribed host and zero
    ionizing radiation leave the forming-galaxy comparison open.
    A [fixed-epoch test](../benchmarks/cosmology/cooling-tables/coupled/fuel/SEED.md)
    found that the transfer cap extended seed assembly from one call
    at 16³ and 32³ to four at 64³. All three MPI rank pairs agreed.

- [ ] Combine the validated C2 solver with the cooling, multiphase interstellar medium, star formation and feedback model after its one-zone and isolated-galaxy tests pass. [Galaxy physics stages G3 and G4](GALAXY_MERGER_PLAN.md#dependency-order-and-acceptance)
  - The one-cell part exists since 24 December: primordial cooling, the two-phase gas of Springel & Hernquist (2003), star formation, supernova heating and metals. It passes its [registered checks](../benchmarks/g3/one-zone/README.md). A separate gas solver without a magnetic field now uses it in three-dimensional galaxies with gravity and star particles. One galaxy [keeps its disk for 1 Gyr](../benchmarks/galaxy/merger-3d/README.md) at two resolutions. Two of them [merge within 2.5 Gyr](../benchmarks/galaxy/merger-3d/README.md#two-galaxies-merge) at both resolutions. The starburst peak increases from 13.8 to 16.8 solar masses per year. In isolated galaxies, black holes that grow, heat the gas and merge exist since 25 December ([plan](galaxy/BLACK_HOLES.md), [results](../benchmarks/galaxy/black-holes/README.md)). The heated bubble failed on 32³ and passed on 64³ under its registered amendment.
  - On 26 December the [expanding source experiment](galaxy/COSMIC_STARS.md) added G3 cooling, stellar gravity, restarts and optional [paired winds](galaxy/KINETIC_WINDS.md) with a single process and zero ultraviolet radiation. The [wind restart control](../benchmarks/galaxy/wind-restart/README.md) tests the isolated solver. The [rotating galaxy experiment](../benchmarks/galaxy/stellar-winds/PROTOCOL.md) measures vertical flow separately from launches. C1 and C2 validation, resolved star formation, and convergence in an expanding volume remain open.
  - The nonmagnetic [expanding box](galaxy/COSMIC_STARS.md) has a single-process zero-UV source with optional paired stellar winds and [one central black hole](galaxy/COSMIC_BLACK_HOLE.md). The [short controls](../benchmarks/cosmology/k08/README.md) use manufactured gas and stars formed in the box. Validation in a resolved halo remains open.
  - On 30 December the [distributed source controls](galaxy/COSMIC_MPI.md) combined rank-owned gas, dark matter, live stellar births, one gas-funded central sink and adaptive short-range dark gravity. In the [active test](../benchmarks/cosmology/active-k08-clocks/README.md), four MPI ranks matched the serial particle and force records through seeding and two heating steps. The two clocks chose seed sites 30.62 comoving Mpc/h apart in an almost exact tie on a repeating lattice. [Displacing one dark particle](../benchmarks/cosmology/seed-gap/asymmetric/README.md) broke the symmetry and both clocks chose the same site. These checks cover source integration only. C2, scientific C3 validation and multi-node scaling of the combined solver remain open.
  - The [joint particle clock](../benchmarks/cosmology/particle-blocks/README.md)
    includes short forces between dark matter, stars and one black hole.
    An active MPI restart on three ranks after a two-rank write
    reproduced the same physical records and clock decisions. A close
    six-body test reduced both position and velocity errors fourfold
    per halving over 8, 16 and 32 substeps. Only short particle pairs
    use these clocks. Gas dynamics keep their Courant limit, and source
    events, the long force and interactions with gas stay synchronized.
  - [MPI profiling and threaded cooling](../benchmarks/cosmology/source-profile/README.md)
    reproduced the 16³ physical records with one, two, three, four
    and eight MPI ranks. At eight ranks, four had no gas cells.
    Four hybrid layouts failed the exact source payload check under
    time-dependent gravity balancing, including a one-thread repeat.
    The separate counted-work profiles repeated remote and reduction
    totals at fixed rank count. Multi-node source scaling remains open.
  - [Distributed stellar checkpoints](../benchmarks/cosmology/source-restart/README.md)
    resumed a live black hole on 4 → 3 → 2 ranks and thermal stars on
    1 → 4 → 1 ranks. The [file-based MPI driver](../benchmarks/cosmology/source-driver-mpi/README.md)
    also matched the uninterrupted gas, dark matter, 8,192 stars and
    black-hole histories on a dense test. The [recovery checks](../benchmarks/cosmology/source-restart-guards/README.md)
    cover corruption, inconsistent settings and failed publication.
    In a separate [cold start](../benchmarks/cosmology/source-catalogue/README.md)
    the one- and three-rank readers agreed before and after two steps
    from the original 128³ catalogue grouped to 16³ gas and 16³ dark
    elements. No stars formed by a = 0.016.
  - [Distributed kinetic winds](../benchmarks/cosmology/wind-mpi/README.md)
    produced 4,092 pair launches and 8,192 births with one, two and
    four MPI ranks and across a two-to-three rank restart. The two-step
    16³ control uses artificially high loading. Loading 2 stored the
    energy without launching a pair. Settling available local pairs
    reduced four-rank wind traffic by 88.8% with the same physical
    records. The [32³ case](../benchmarks/cosmology/wind-mpi/owners/README.md)
    used four adaptive particle bins and produced identical physical
    records after a four-to-eight rank restart. The
    [history preflight](../benchmarks/cosmology/resume-audit/README.md)
    rejects mismatched histories before append. Refinement with reserves,
    general individual clocks, physical validation and multi-node source
    scaling remain open.
  - The [optional single TreePM walk](../benchmarks/cosmology/wind-mpi/owners/single-pass/README.md)
    uses the first particle partition for the force when births
    change the catalogue. It preserved the physical records and
    cut gravity-refresh traffic by 8.22% on four ranks and 12.51%
    on eight in the manufactured 32³ test.
    The [rank placement records](../benchmarks/cosmology/wind-mpi/owners/domains/README.md)
    show one shared-memory group throughout. The driver took
    22.25 s on four ranks and 13.40 s on eight, while checkpoint
    time grew from 1.29 s to 2.14 s. [Batching adjacent pages](../benchmarks/cosmology/wind-mpi/owners/checkpoint/README.md)
    preserved all four physical histories and reduced the three saves
    to 0.266 s and 0.422 s in one repeat. Multi-node scaling is open.
- [ ] Demonstrate galaxy formation in a periodic volume with haloes resolved well enough to host the modelled galaxies. Measure cosmic star-formation-rate density, stellar mass versus halo mass, and baryon accounting across resolution. A subsequent zoom-in should reproduce its target halo in the parent dark-matter volume and quantify contamination by coarse particles.
  - The [rate reader](../benchmarks/cosmology/formation-history/README.md)
    separates processed gas, return, sampled births, seed mass and
    accretion. The [group catalogue](../benchmarks/cosmology/formation-history/groups/README.md)
    reproduced all seven mass bins in each of two dark C1 snapshots.
    No group in any of the six source checkpoints contained more
    than one dark particle. The 65,536 stars in the artificial
    case therefore supply no resolved stellar mass relation.
    A [later transfer from two non-radiative snapshots](../benchmarks/cosmology/formation-history/host/README.md)
    selected haloes with 1,265 and 203 dark particles. At redshift one
    three clocks retained 98.34% of the original dark members.
    No star formed. The MPI restart repeated all gas and particle
    rows but failed exact identity of two cumulative energy sums.
    A [repeat with exact per-cell sums](../benchmarks/cosmology/formation-history/host/sums/README.md)
    reproduced all 20 physical files and the native checkpoint on
    the 8-to-16-rank restart. Its halo had no stellar births.
    At redshift four the original runs produced a positive expected
    formation rate before a negative metal mass stopped the solver.
    With conservative face retries all three clocks advanced 57.93 Myr.
    They drew one star particle in a different halo from the inactive
    black hole. The [full ledgers](../benchmarks/cosmology/formation-history/host/dense/evidence/results.json)
    distinguish the expected rate from the single birth.
    These short starts omit the earlier history of radiative sources.
    The [native particle histories](../benchmarks/cosmology/formation-history/host/matched/ancestry/native/README.md)
    retain all dark IDs from z = 63 to 10 on both grids. At z = 10 the
    [mean temperature in AREPO](../benchmarks/cosmology/formation-history/host/matched/ancestry/native/debt/README.md)
    remains 24.72% lower at 64³, and no dark group has more than four
    particles. A resolved stellar mass comparison is still needed.
