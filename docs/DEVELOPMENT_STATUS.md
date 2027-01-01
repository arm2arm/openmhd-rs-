# OpenMHD-RS development review

**1 January 2027.** [The expanding MPI box](../benchmarks/cosmology/formation-history/magnetic/README.md)
now includes a carried magnetic field alongside live stellar sources,
winds and one black hole. Gravity subcycles for collisionless particles.
Gas and field share the outer step. Eleven small physical comparisons
matched exactly. A 32³ redshift-four continuation on four ranks after
an eight-rank start matched all nine particle schedules. Across three
[64³ cases on eight and sixteen ranks](../benchmarks/cosmology/formation-history/magnetic/README.md#eight-versus-sixteen-ranks),
the physical rows, temperatures and gravity schedules agreed exactly.
[The thermal response](../benchmarks/cosmology/formation-history/magnetic/evolution.svg)
changed with resolution. Each 64³ run sampled one stellar particle.
The [128³ gas shock](../benchmarks/cosmology/gas-box/shock/STACKS.md#result-every-limit-holds)
closed one C2 item. **Fourteen roadmap items remain open**, including
five for the planned [disc spiral study](ROADMAP.md#m6c--spirals-in-a-self-gravitating-shearing-sheet).

At `21efdd01d` REANA passed [2,109 root tests](../benchmarks/cosmology/cooling-tables/coupled/feedback/expanding/full.json)
and [four MPI workspace tests](../benchmarks/cosmology/cooling-tables/coupled/feedback/expanding/mpi.json)
with zero failures and 114 ignored tests. The scientific limits below
remain separate.

### Nonradiative halo comparison on 1 January

[Both ID-tracked boxes reached redshift 1.5](../benchmarks/cosmology/formation-history/host/matched/ancestry/native/epoch7/README.md).
OpenMHD recovered all eight AREPO pairs at 64 / 512 dark members
and the single pair at 100 / 800. Another OpenMHD pair straddled
the fine-grid cutoff between codes. The largest gas power difference
below 0.4 h/Mpc fell from 8.22% at 32³ to 2.67% at 64³. In every
matched group the associated gas fraction stayed higher in OpenMHD
under all four measurement choices. The [fixed-radius comparison](../benchmarks/cosmology/formation-history/host/matched/ancestry/native/epoch7/PROFILES.md)
found 60% more enclosed gas in the median 64³ pair at 200 physical
kpc/h and 2.8% more at 800 kpc/h. The corresponding dark mass
differences were 1.04% and 0.05%. These runs used no magnetic field or stellar feedback.

[Removing the work of gravity on transported mass](../benchmarks/cosmology/formation-history/host/matched/ancestry/native/epoch7/work/README.md)
reduced the median enclosed gas excess at 200 physical kpc/h to 2.4%
on the fine grid. All eight groups came closer to AREPO in gas
fraction there. Both modified runs failed the 2% energy limit.
The production and modified fine-grid residuals were −0.075% and
+2.614% respectively. The production solver retains this work.

The [opt-in gas work calculation](../benchmarks/cosmology/formation-history/host/matched/ancestry/native/epoch7/work/slip/README.md)
uses the actual donor mass for the swept-volume correction. In a
closed moving box the first-moment residual fell from 1.30 × 10⁻⁸
to 9.35 × 10⁻¹⁶. Replaying a single step from z = 1.5 changed
transport work by 6.17 parts per million at 32³ and 3.77 at 64³
when summing absolute differences over cells. The
[MPI comparison](../benchmarks/cosmology/formation-history/host/matched/ancestry/native/epoch7/work/slip/mpi/README.md)
matched every cell record with one, three and eight processes.
Inside 200 physical kpc/h the median changes across eight haloes
were 5.84 and 4.01 parts per million of absolute work. The effect on halo
profiles over an entire evolution remains unmeasured.

### Metal return in expanding gas

The [new two-step check](../benchmarks/cosmology/cooling-tables/coupled/feedback/expanding/README.md)
caught a step that committed gas outside the cooling table after stellar
return. The corrected solver rolls it back. With adequate table coverage
the first step matched the pristine control exactly and the second used
the returned metals. The abundance dependence is artificial.

### UV and the star formation threshold

In [12 matched evolving runs](../benchmarks/cosmology/ultraviolet/onset/volume/evolving/README.md)
the moving ionized pressure match reduced gross stellar formation by
75.0% and 78.2% under synthetic UV. The atomic match produced no
stars on either clock. Only one seed was tested. The fixed rule
remains the default.

The [wind-enabled source check](../benchmarks/cosmology/ultraviolet/onset/volume/README.md)
passed on five saved snapshots. On the standard 64³ endpoint, switching
the field at fixed threshold reduced smooth formation by 0.054%.
Matching the ordinary 10⁴ K pressure under synthetic UV reduced it
by 75.1%. One of the two forming cells stopped forming stars.
Both did so on the tighter-clock state. These 1 Myr calculations
hold volume and redshift fixed. The changed-rank restart matched
exactly. The new example passed two tests alongside 91 galaxy-ism
tests, formatting and workspace Clippy on REANA.

### Cooling and black hole fuel

The [hot carbon experiment](../benchmarks/cosmology/cooling-tables/coupled/fuel/README.md)
found a 0.347% increase in radiation loss and a 0.00151% increase in
the conditional Bondi rate. Doubling the grid resolution reduced the
rate by 0.823% as the 40-neighbour radius halved. The initial serial
and MPI comparison failed exact agreement in two radiation totals.
[All 16,384 individual losses](../benchmarks/cosmology/cooling-tables/coupled/fuel/ROUNDING.md)
matched exactly. Summing those contributions in cell order or with
one rounding per interval reproduced the two totals.
All 16 cases using divided ownership passed, including four exact
rank comparisons. The gas formed no stars. A prescribed stellar host
activated the sink after expansion. In [six fixed-epoch tests](../benchmarks/cosmology/cooling-tables/coupled/fuel/SEED.md)
the seed took one transfer at 16³ and 32³ and four at 64³. Physical UV, multiphase gas and
growth in a live halo remain open.

### Where the parallel work stands

On 1 January 2027 at 08:04 UTC GitHub listed 16 open issues and two open
pull requests. Ten issues cover parallel magnetic work. The roadmap
has 136 of 150 checked items. Issues and roadmap items have different
scopes.

| Work | Evidence | What remains |
|---|---|---|
| Moving 3D waves in `mhd-vector-pot` [#552](https://github.com/arm2arm/openmhd-rs-/issues/552)–[#560](https://github.com/arm2arm/openmhd-rs-/issues/560) | The opt-in [owner update](../benchmarks/m3/owned-wave/README.md) handles one prescribed synchronized interval. The [geometry certificate](../benchmarks/m3/owned-geometry/README.md), [local sweeps](../benchmarks/m3/owned-sweeps/README.md), [projection](../benchmarks/m2/shared-solve/projection/README.md) and [profiler](../benchmarks/m2/shared-solve/profile/README.md) have separate controls. | Some geometry and operator metadata still scale with the whole mesh. Native output gathers state. The [earlier deforming 64³ wave](../benchmarks/m3/node-scaling/README.md) gained 12% going from four nodes to eight. Matched end-to-end timings and memory measurements on the new path are outstanding. |
| Carried fields in `galaxy-sim` [#561](https://github.com/arm2arm/openmhd-rs-/issues/561) | The [periodic box](../benchmarks/cosmology/gas-box/magnetic/divided/README.md) checked opposite contributions on all 12,288 faces. [Adaptive short gravity](../benchmarks/cosmology/gas-box/magnetic/divided/blocks/README.md) and [eight galaxy comparisons](../benchmarks/galaxy/carried-mpi/README.md) include changes of rank count. | The galaxy path reunites state outside the magnetic update. The fixed-count experiments leave magnetic step adaptation and distributed remeshing open. Three external magnetic box limits still fail. |
| Radiation and star formation [#546](https://github.com/arm2arm/openmhd-rs-/issues/546)–[#547](https://github.com/arm2arm/openmhd-rs-/issues/547) | [Eight manufactured feedback tests](../benchmarks/cosmology/cooling-tables/coupled/feedback/README.md) track stellar metal return and source energy. The [weak-field volumes](../benchmarks/cosmology/formation-history/magnetic/README.md) transport metals and use primordial rates. | Validate a physical radiation history, the pressure threshold and enriched rates across the relevant gas phases. Resolve enough haloes for a population comparison. |

The [30 December cosmology and MPI follow-up](../benchmarks/roadmap-20261230/README.md)
compares synthetic UV histories at matched source times, cold carbon
cooling, particle identities, shock work and magnetic transport across
MPI ranks. The galaxy and periodic magnetic tests use a shared clock
without stellar sources.

The [30 December simulation report](SIMULATION_FOLLOWUP_20261230.md) covers
the 64³ halo runs, adaptive clocks, magnetic work and Figure 15.
The [perpendicular magnetic shock](../benchmarks/m2/planar-motion/perpendicular/README.md)
passed the registered profile test on the moving mesh. The fixed mesh
failed the final refinement. This comparison uses a planar jump in
3D cells and does not qualify the expanding cosmological shock.

The [30 December progress report](DEVELOPMENT_PROGRESS_20261230.md)
compares the original 142 roadmap items with the measurements, identifies the
ten items outstanding at that review and records the local revisions.
Two have since closed. The [gravity work comparison](../benchmarks/cosmology/gas-box/angle/heat/README.md)
passed. The owner [closed the matched C1 comparison](../benchmarks/cosmology/nonlinear-clock/softening/histories/closure.json)
with one failed halo count on record.
The [C3 milestone](https://github.com/arm2arm/openmhd-rs-/milestone/2)
adds two items for the radiation background and cooling tables.
The [follow-up measurements](DEVELOPMENT_UPDATE_20261230.md)
cover the paired expansion study, direct clock restart, MPI placement,
stellar inventory, Figure 15 and the gas shock over two cell spacings.

**27 December 2026 UTC · Milestones, disc results and cosmology**

**30 December update on cosmology.** The [MPI source driver](galaxy/COSMIC_MPI.md)
now supports synchronized restart across rank counts for stellar
sources, paired winds and one black hole. A [dense box](../benchmarks/cosmology/source-driver-mpi/README.md)
repeated all 8,192 stellar records. A [cold catalogue](../benchmarks/cosmology/source-catalogue/README.md)
gave identical gas and dark records on one and three ranks through
a = 0.016 with no stars. These results extend the single-process
controls described below. The [joint short gravity clock](../benchmarks/cosmology/particle-blocks/README.md)
adds adaptive pair steps for dark matter, existing stars and one sink.
The gas retains its Courant clock and sources synchronize at the outer
boundaries. In the [MPI and Rayon study](../benchmarks/cosmology/source-profile/README.md),
the thermal update preserved physical records through eight ranks.
The normal gravity partition varied the source payload in four
comparisons. The counted-work diagnostic repeated it. In a separate
[wind comparison](../benchmarks/cosmology/wind-mpi/README.md), resolving
local pairs before exchanging offers cut four-rank wind traffic by
88.8%. Loading 10⁸ drove 4,092 launches in that test. Loading 2 gave
no launches. The [32³ box](../benchmarks/cosmology/wind-mpi/owners/README.md)
used four levels of short gravitational steps. A four-to-eight rank
restart reproduced its 65,536 stars, 32,766 launches and active sink.
Two [source starts on cosmological haloes](../benchmarks/cosmology/formation-history/host/README.md)
now separate a resolved dark group from the presence of star-forming
gas. At redshift one no gas crossed the threshold at either endpoint.
The [8-to-16-rank restart](../benchmarks/cosmology/formation-history/host/sums/README.md)
now repeats every physical table and the final 64³ checkpoint exactly.
The redshift-four start contained eleven dense cells. All three clocks
produced one [stellar particle in a different halo from the black hole](../benchmarks/cosmology/formation-history/host/hosts.png).
The original negative metal mass failure is kept with the completed
replays.

The [synthetic UV histories](../benchmarks/cosmology/ultraviolet/README.md)
on the same parent shift final heat by +7.81% and gross stellar
formation by −0.55%. The clock change alone shifts gross formation
by +9.86%. The MPI restart repeats every physical row and the source
table across eight and sixteen ranks. [Cooling tables](../benchmarks/cosmology/cooling-tables/coupled/README.md)
now enter the gas update, phase decisions and restart checks.
The [C2 affine](../benchmarks/cosmology/gas-box/shock/planes/inertia/RESULTS.md)
and [subcell](../benchmarks/cosmology/gas-box/shock/planes/subcell/RESULTS.md)
shock corrections failed their registered tests. C3 still needs
private-input validation, a physical enriched model, convergence of
galaxy populations and multi-node scaling measurements.

OpenMHD-RS evolves a cell-centred vector potential on a moving Voronoi mesh.
Its strongest results are for periodic ideal MHD. The [2.5D reference](M1_FINAL_OUTPUT_ARCHIVE_REVIEW.md)
passed 214 cases and 58 checks. In 3D the implementation includes conservative
face exchange, changes of neighbours, individual gas clocks, refinement and gravity.
Each test below has its own scope. No one experiment combines these features in
a magnetized cosmological volume or a galaxy merger.

**136 of 150 items checked.** The [full breakdown](#roadmap-at-a-glance)
separates the 92 closed core and release items from fourteen open application
items. [Roadmap measurements and replay](../benchmarks/roadmap-20261227/README.md) · [Release evidence](M5_RELEASE.md) · [Knowledge graph](KNOWLEDGE_GRAPH.md)
· [Manuscript](../paper/final/main.pdf)

## Which magnetic solver runs

| Implementation | What it advances | Evidence and scope |
| --- | --- | --- |
| [Coupled 2.5D reference](../crates/mhd-vector-pot/src/general.rs) | Gas and a vector potential, with three vector components on a 2D grid | The [accepted profile](../tests/reference/m1_final_acceptance/acceptance.json) is periodic, fixed or rigidly moving. Acceptance applies to the named configuration. |
| [Moving 3D solver](../crates/mhd-vector-pot/src/moving3.rs) | Five conservative gas integrals, a three-component potential A and a cleaning scalar φ at cell centroids | Rebuilds B from the periodic mean and a discrete curl of A. Checks divergence with cell least squares, arithmetic face averages and limited face reconstruction. |
| [Constrained transport](../crates/mhd-vector-pot/src/ct.rs) | Magnetic fluxes on a fixed or rigid Voronoi mesh | Independent [2.5D comparator](M1_CT_COMPARATOR.md). It supplies no evidence for a deforming 3D calculation. |
| [Magnetic shearing box](../crates/mhd-vector-pot/src/shearing.rs) | Gas, a residual vector potential, cleaning scalar, winding mean field, sheared self-gravity and thermal cooling on regular sliding Voronoi rows | [Horizontal boundary controls](../benchmarks/discs/magnetic-shear/README.md) in 2.5D and 3D and [coupled MRI tests](../benchmarks/discs/magnetic-disc/README.md). Periodic in y. In z use periodic boundaries or [reflecting vertical-field walls](../benchmarks/discs/stratified-magnetic/README.md) with vacuum gravity. Motion is prescribed and steps are synchronized. |
| [Carried field in the expanding box](galaxy/COSMIC_MPI.md#magnetic-field-with-live-sources) | Moving gas cells, comoving vector potential and field energy, coupled to particle gravity and optional stellar sources in `galaxy-sim` | [Matched 64³ runs](../benchmarks/cosmology/formation-history/magnetic/README.md#eight-versus-sixteen-ranks) agree on eight and sixteen ranks. Gas cell count stays fixed. Three [external magnetic comparisons](../benchmarks/cosmology/gas-box/magnetic/README.md) still fail. |

The [moving-face solver](../crates/mhd-core/src/lib.rs) uses HLLD with HLL fallback.
Each shared gas flux enters the two neighbouring cells with opposite signs.
The [3D update](MHD_METHOD_COMPARISON.md) corrects the potential using the induction
target from the faces. Cleaning acts on A. The three diagnostics of B can still
report nonzero divergence even for exact fields sampled on the same cells.

## What the tests establish

All twelve [3D wave families](../benchmarks/m2/deforming-ladder/c4/README.md)
passed the registered full-period check on 26 December. Magnetic field errors
are 0.170–1.958% at 64³ against a 2% limit. Fitted orders are 2.516–2.934
against a minimum of 1.8. The four waves on prescribed deforming cells have
errors of 0.206–1.356%. In all 48 periods, density and pressure stay positive.

[Paired divergence](../benchmarks/m2/deforming-ladder/c4/DIVERGENCE.md) measures
how much each operator differs from its value on exact cell averages on the same
mesh. All three diagnostics pass this comparison. The raw RMS fails to fall
on both refinements for at least one operator in eight of the twelve families.
The peak local value of h|∇·B|/|B| at 64³ is 0.00665 against 0.01.

The [linear magnetorotational instability](../benchmarks/m4/orbital-wave/README.md)
grew at 0.7494 against 0.7500, for waves with no variation along the orbit.
A [magnetized slab](../benchmarks/m4/magnetic-collapse/README.md) reached
3.3 times the mean density with adaptive cells. At higher contrast some cells
lost positive pressure or density. The [gauge comparison](../benchmarks/m2/gauge-moving/README.md)
missed the required order, and a [strong wave](../benchmarks/m2/flow-mesh/README.md)
missed the local divergence limit in one cell. These failures stand.

In the [stratified magnetic box](../benchmarks/discs/stratified-magnetic/README.md)
the linear channel grows at 0.74986 Ω against 0.75 Ω. At 96 vertical planes
the relative density errors in the three equilibrium tests are at most
0.034%. The cooled layer at Ωt = 1 is 1.82% thinner than the uncooled
one on the 48-plane grid. The transverse magnetic energy differs by a
factor of 2.60 between 24 and 48 planes. The [finer comparisons](../benchmarks/discs/stratified-magnetic/README.md#three-dimensional-magnetic-refinement)
meet the separate 5% limit at 96 and 144 planes, with differences of
2.55% for cooled gas and 2.65% without cooling. Wind, turbulence and
magnetized dust remain open.

## Where parallel performance stands

The [eight-step magnetic benchmark](../benchmarks/m2/shared-solve/README.md#fewer-processes-with-more-threads)
uses 64³ displaced, deforming cells. Starting the projection from earlier solutions
halves the iteration count. With reuse, four MPI ranks per node and an AVX2 build it takes 325.1 s on
one 48-core node, 190.7 s on two, 123.0 s on four and 90.4 s on eight. This gives a 3.60× speedup
from 1 to 8 nodes. At the start of 26 December one node took 525.8 s and eight took 210.4 s. With 128³ cells
the same number of steps takes 1,901.5 s on two nodes and 769.6 s on eight, 2.47 times faster. Within each build and profile the checkpoints match
across layouts. The short timings and the full-period accuracy runs use different builds.

MPI ranks share the projection solve, mesh construction and much of the curl
calculation. Each still holds the full accepted state, cell measures and swept-volume
graph. The lattice solve uses at most 64 ranks on this grid. The [8 ↔ 96 rank
restart](../benchmarks/m3/restart/README.md) tested a smaller problem.
Scaling the magnetic solver to a thousand ranks will require distributing more
of the mesh and state and overcoming the plane limit in the solver.

The 1-to-96 process speedups of [64× for a gas box](../benchmarks/cosmology/gas-box-ranks/README.md),
[27× for a galaxy merger](../benchmarks/galaxy/node-scaling/README.md) and
[34× for a dusty disc](../benchmarks/discs/node-scaling/README.md) are for
the separate solver without magnetic fields. In that solver the [dust study](../benchmarks/discs/dust-layers/README.md)
fits three resolved heights within 5.1%, but doubling the horizontal dimensions
changes the dust height by 32.6% and the gas height by 17.2%. Both exceed 15%.
The wider run also fails its energy check. In the separate
[gas resolution pair](../benchmarks/discs/gravitoturbulence/README.md#resolution-at-fixed-cooling-time),
the stress difference passes (12.7% against 15%) and the sound speed
difference fails (26.4% against 10%).

[Detailed roadmap](ROADMAP.md) · [Code review](SOLVER_REVIEW.md) ·
[Validation protocol](VALIDATION.md) · [Open GitHub work](https://github.com/arm2arm/openmhd-rs-/issues)

## Roadmap at a glance

The [roadmap](ROADMAP.md) has **136 of 150 items checked**, including **92 of 92**
for M0–M5. A checked item may record a scoped decision with failed limits.
The counts measure neither general scientific validity nor time remaining.

| Milestone | Checked | Open | What still determines readiness |
| --- | ---: | ---: | --- |
| M0 · method | 7/7 | 0 | Preserve the distinction between the equations and project choices. |
| M1 · serial reference | 9/9 | 0 | Acceptance covers the named periodic fixed and rigid 2.5D variant. |
| M2 · 3D moving MHD | 39/39 | 0 | All prescribed wave families pass. The shared-face curl, the evolving gauge, one-box advection and repeated nonlinear neighbour changes were closed by the owner with failed limits on record. |
| M3 · MPI and Rayon | 16/16 | 0 | Closed by the owner on 25 December 2026 with a [limit](ROADMAP.md#later-work-on-distribution): every process still stores the state and the measures of all cells. In an earlier [memory measurement](../benchmarks/m3/near-faces/README.md) the largest rank used 5.9 GB on eight nodes. |
| M4 · refinement, clocks and gravity | 15/15 | 0 | The linear MRI and adaptive slab checks now have their wave prerequisite. Stronger collapse and turbulent magnetic shear remain outside this scope. |
| M5 · release | 6/6 | 0 | [m5-science-v1](M5_RELEASE.md) reproduces the eleven core benchmark families. The release record preserves the Mac grid replay discrepancy. A binary distribution needs its own review. |
| M6a · razor-thin discs | 8/10 | 2 | Linear gravitational modes and explicit transport pass. Saturated stress and quantitative magnetised run comparisons remain open. |
| M6b · stratified gas and dust | 10/11 | 1 | [Joint vacuum gravity](../benchmarks/discs/joint-gravity/RESULTS.md) and [prescribed support](../benchmarks/discs/dust-support/RESULTS.md) pass. The [joint vertical profiles](../benchmarks/discs/joint-vertical/RESULTS.md) pass. The [turbulent gas](../benchmarks/discs/layer-turbulence/PROTOCOL.md#result-every-limit-holds) keeps every limit against Riols et al. (2017). In the [dust comparison](../benchmarks/discs/layer-dust/PROTOCOL.md#result-38-of-41-checks-hold-three-fail) 38 of 41 checks hold, so turbulent settling remains open. |
| M6c · disc spirals | 0/5 | 5 | Planned. Freeze the comparisons, estimate costs and obtain owner approval before any runs. |
| C1 · dark matter | 10/10 | 0 | [Analytic tests and matched inputs](../benchmarks/cosmology/nonlinear-clock/FOUNDATION.md) and [distributed dark matter](../benchmarks/cosmology/treepm/distributed/README.md) are in place. With adaptive steps the 64³ history [matches GADGET-4](../benchmarks/cosmology/nonlinear-clock/MATCHED.md) in power and halo counts. The [softening histories](../benchmarks/cosmology/nonlinear-clock/softening/histories/RESULTS.md) missed one of 24 halo counts. The owner closed the item with that failure on record. |
| C2 · gas plus dark matter | 16/18 | 2 | The [energy equation](../benchmarks/cosmology/gas-box/angle/heat/README.md) of the gas box closes. A [plane shock](../benchmarks/cosmology/gas-box/shock/STACKS.md#result-every-limit-holds) keeps every limit up to 128³. Open are magnetic expansion and a matched 3D box. |
| C3 · galaxy formation | 0/4 | 4 | Validate the [UV history](https://github.com/arm2arm/openmhd-rs-/issues/546) and [cooling tables](https://github.com/arm2arm/openmhd-rs-/issues/547), couple sources to C2 and measure galaxy formation across resolutions. |

## What changed since the 25 December snapshot?

The [earlier inventory](https://github.com/arm2arm/openmhd-rs-/blob/cb8a0cadc1d5cf2c44f0b51c21d5b8f0089839a4/docs/ROADMAP.md)
had 101 items checked. The increase of 35 comprises three in M2, one
in M3, two in M4, two in M5, eight in M6a, ten in M6b, six in
C1 and three in C2. The 128³ gas box reached
redshift zero, but its five endpoint checks do not resolve the
matched-box and magnetic tests.

### Recommended order of work

1. **Magnetic discs.** The [measured flux blend](../benchmarks/discs/sheet-balance/RESULTS.md)
   accounts for 61% of the failed γ = 2 energy residual in the cooled
   sheet. Check its resolution dependence before extending the stress
   and Toomre Q comparison. Establish the contribution of numerical
   dissipation to the stress in the 3D box. Keep the two seeds, the
   original averaging window and the earlier failures in each comparison.
2. **Stratification and dust.** Compare turbulent support and dust
   diffusion with the [joint equilibrium controls](../benchmarks/discs/joint-vertical/RESULTS.md). The
   [one-dimensional comparison](../benchmarks/discs/vertical-equilibrium/README.md)
   agrees with the published profile widths only after an exploratory
   change in normalization. The 3D box-width and resolution limits still fail.
3. **Cosmology.** Verify magnetic flux freezing under general motion in C2.
   Compare the non-radiative runs before interpreting the source terms.
   The [dark IDs](../benchmarks/cosmology/formation-history/host/matched/ancestry/native/README.md)
   identify a comparison target at scale factor 0.4. Check whether both
   mass cuts retain the same host across resolutions. The short C3 runs
   have too few stars to measure a population trend.

<a id="what-do-the-13-checked-c2-items-cover"></a>

<a id="what-do-the-14-checked-c2-items-cover"></a>

## What do the 16 checked C2 items cover?

The [expanding gas and dark matter boxes](../benchmarks/cosmology/gas-box/README.md)
use the nonmagnetic gas code. With 128³ cells and as many particles, the
energy residual at z = 0 was 0.01% of the kinetic energy. The relative
change in gas mass was 2.9 × 10⁻¹¹. The three resolutions passed their
five endpoint checks, but the median cell temperature rose from 0.25
to 0.48 million K between 64³ and 128³.

Some checked items record completed diagnostics with failed physical
tests. In the [separate collapse controls](../benchmarks/cosmology/coupled-box/RESULTS.md)
a face-based work prescription lost pressure at all three tested softening
lengths. The [gas sampling study](../benchmarks/cosmology/volume-expansion/sites/RESULTS.md)
measured force errors and memory on 27 deforming cells at fixed scale
and during expansion. It did not combine expansion with split and merge.
The [gravity work](../benchmarks/cosmology/gas-box/angle/heat/README.md)
and [shock heating](../benchmarks/cosmology/gas-box/shock/STACKS.md#result-every-limit-holds)
checks have since passed. The [two open items](ROADMAP.md#c2--gas-and-magnetic-fields-in-an-expanding-box)
cover magnetic evolution in the expanding gas and a matched
non-radiative comparison with AREPO, including flux freezing. The rotating disc tests below
do not include cosmological expansion.

## Can we form stars in a cosmological volume?

**Yes, including in an expanding magnetic MPI box.** The
[57.93 Myr runs](../benchmarks/cosmology/formation-history/magnetic/README.md#thermal-response-and-stellar-sampling)
produced one stellar particle per 64³ run and none at 32³. The seed
black hole did not accrete. A separate dense control exercised feedback
and accretion under artificial conditions.

The [one-cell tests](../benchmarks/g3/one-zone/README.md) cover primordial cooling,
cold clouds in a hot medium, star formation, immediate recycling, supernova heating
and cloud evaporation. Metals are a passive tracer. The [galaxy driver](../crates/galaxy-sim/src/system.rs)
couples these terms to gas and star particles. The [expanding box](galaxy/COSMIC_STARS.md)
enables them in the separate `stars-zero-uv` mode. Optional sources include paired stellar winds and [one central black hole](galaxy/COSMIC_BLACK_HOLE.md).
The [25 short controls](../benchmarks/cosmology/k08/README.md) include a dense synthetic cloud.

- **G1–G2** provide particle dynamics, gravity and gas coupling for the galaxy tests.
  **G3–G5** have a [nonmagnetic demonstration](../benchmarks/galaxy/merger-3d/README.md).
  The isolated galaxy keeps its disc for 1 Gyr at both resolutions. The mergers ran
  for 2.5 Gyr. The starburst peak rises from 13.8 to 16.8 solar masses per year
  on the finer mesh. The total new stellar mass changes by 4%. The peak is unconverged.
  [Black holes](../benchmarks/galaxy/black-holes/README.md) accrete, heat the gas and merge.
  The heated bubble failed at 32³ and passed at 64³. In [three bar pairs and one finer pair](../benchmarks/galaxy/bar/README.md)
  the bars with a black hole ended stronger and slower. The [full merger goal](GALAXY_MERGER_PLAN.md)
  still needs magnetic boundaries and a coupled, independently checked calculation.
- **C1–C2** have a [128³ dark matter volume](../benchmarks/cosmology/treepm/box128/README.md)
  and [32³, 64³ and 128³ gas plus dark matter volumes](../benchmarks/cosmology/gas-box/README.md)
  at redshift zero. All three 50 Mpc/h gas boxes pass the five registered endpoint checks.
  The mass-weighted mean temperature still rises by 10% between the finest two grids.
  The 64³ comparison with GADGET-4 passed only six of twelve power bands with shared steps and
  [all twelve](../benchmarks/cosmology/nonlinear-clock/MATCHED.md) with adaptive steps.
- **C3** applies cooling, supernova heating and sampled births in physical units at
  the accepted epoch. Stars enter the periodic gravity solve and the restart.
  The optional black hole takes mass from gas and uses a stellar aperture to
  estimate host membership. The ten stellar source checks passed on REANA.
  The microwave background evolves in the zero-UV control and the
  [synthetic UV histories](../benchmarks/cosmology/ultraviolet/README.md).
  The [fine H/He grid](../benchmarks/cosmology/cooling-tables/coupled/README.md)
  includes photoheating and adds microwave exchange once. The coupled
  magnetic runs transport metals but use primordial cooling rates.
  A validated cosmic
  star formation history, a stellar-to-halo mass relation and a resolved
  cosmological black hole comparison remain open.
- **Stellar winds** spend a configurable share of supernova energy on opposing
  [impulses](galaxy/KINETIC_WINDS.md) to adjacent gas cells. An isolated
  [MPI restart](../benchmarks/galaxy/wind-restart/README.md) keeps the balances
  and reproduces the final bytes after a change of rank count. The
  [disc experiment](../benchmarks/galaxy/stellar-winds/PROTOCOL.md) measures
  gas moving away from and back toward the plane. Neither launch counts nor
  an instantaneous outward flux establish escape.

## Which protoplanetary disc simulations can we run?

The [local disc code](../crates/galaxy-sim/src/disc.rs) has sliding gas boundaries, rotation,
vertical tides, self-gravity, cooling and dust drag. The [earlier M4 linear magnetic instability](../benchmarks/m4/orbital-wave/README.md)
uses a separate solver and suppresses variation along the orbit.

The [magnetic shear tests](../benchmarks/discs/magnetic-shear/README.md)
now include variation along the orbit. At 64² the relative magnetic
error is 0.15% for an Alfvén wave and 0.32% for a pattern carried across
the boundary. At 32³ the larger field-component error in the winding
wave is 1.27%. All three final MPI checkpoints match across one and
two ranks and a restart between the two layouts. Each rank stores the full state.

### M6a progress on the two-dimensional sheet

The [M6a checklist](ROADMAP.md#m6a--2d-magnetised-gravitoturbulence-in-a-local-shearing-sheet)
has eight of ten items complete. The gravitational instability of a thin
sheet and the magnetorotational instability of a volume are different
tests. The latter cannot close a sheet item.

| Work in the sheet | Checked | Evidence or next measurement |
| --- | ---: | --- |
| Orbital forces and sliding boundaries | 1/1 | Steady flow and epicycles on the shearing lattice. |
| Magnetic potential and gauge | 1/1 | Mean toroidal field, cleaning scalar, row offsets and boosts. |
| Self-gravity and cooling | 2/2 | Sheared Fourier sheet, force, work and heat loss. |
| Resistivity, viscosity and heat transport | 2/2 | [Six controls](../benchmarks/discs/sheet-transport/RESULTS.md) cover diffusion, conduction, heat and seam work. |
| Wave and advection controls | 1/1 | Magnetic waves and a pattern crossing the radial boundary. |
| Linear gravitational instability | 1/1 | [Twenty-one histories](../benchmarks/discs/sheet-instability/RESULTS.md) include four Toomre Q values and leading waves with and without a mean field. |
| Saturated hydrodynamic stress | 0/1 | Compare stress against thermal balance for both adiabatic indices and measure mean Q. |
| Magnetic comparisons | 0/1 | Imposed-field series, resistive runs and decay without net flux. |

### Three-dimensional magnetic boxes

The [coupled magnetic box](../benchmarks/discs/magnetic-disc/README.md)
has both razor-thin and 3D periodic gravity, with thermal cooling. In the
3D box the linear channel grows at 0.7480 Ω against 0.75 Ω at 32 cells per
wavelength. The channel has no horizontal variation. The two seeds on each
of two grids add 3D perturbations for a separate nonlinear transport test.
All five [continuations](../benchmarks/discs/magnetic-disc/SATURATION.md) reached Ωt = 60.
The channel breaks up and transports angular momentum, but the nonlinear test
fails. Fine-to-coarse ratios of 2.065 for magnetic fluctuation energy and
2.534 for stress over pressure exceed 2. Both fine runs miss the absolute
energy budget of the original solver. Eight earlier magnetic pilots and
one source test also failed. The archive retains all nine.

The [heat correction](../benchmarks/discs/magnetic-disc/RECOVERY.md)
reduces the largest energy residual in the worst fine case from
1.265 × 10⁻⁹ to 1.937 × 10⁻¹¹. The 241 physical samples and both
cell arrays agree with the original calculation. Changes to magnetic
diffusion then produced a decline in the coarse Maxwell stress in
version 5 and a second burst in version 6. Version 6 meets both grid
ratios, but three of its four magnetic cases miss a time limit.
Fitting the electric field
from tangential fluxes in version 7 gives late to early ratios of 3.67
for energy and 5.61 for Maxwell stress on the coarse grid with seed 29.
The periodic reference retains the original transport with corrected
heat accounting. Saturation remains open.

The [stratified gas](../benchmarks/discs/stratified-magnetic/README.md)
passes the vertical support, linear MRI and short cooling checks.
The measured growth at 96 planes is 0.74986 Ω. The transverse energy
after one inverse orbital frequency differs by at most 2.65% between
the 96- and 144-plane grids. The coarsest grid gets the sign of the
change wrong. No sustained stratified turbulence, dust coupling or
outflow has been established.

| Target | Present scope | Work still needed |
| --- | --- | --- |
| [Rendon Restrepo et al. 2025](https://arxiv.org/abs/2503.13136) and [Rendon Restrepo & Gressel 2026](https://arxiv.org/abs/2510.10070) | Hydrodynamic settling experiments, a fitted height model and separate vacuum gravity controls with magnetic gas | Resolve the thinner dust layers and establish independence of width and resolution. Magnetic gas and dust still need to be tested together. |
| [Gressel & Ziegler horizontal shear](https://arxiv.org/pdf/astro-ph/0701903) | Ideal-MHD shear work, winding and radial transport, plus the coupled gravity, cooling and linear channel tests | Test sustained magnetic transport in a stratified layer. The local solver now has reflecting vertical-field walls and vacuum self-gravity. It cannot launch a wind through the walls. |
| [Gressel et al. 2015](https://arxiv.org/abs/1501.05431) and [2020](https://arxiv.org/abs/2005.03431) | No global disc wind simulation | Global wind geometry and boundaries, Ohmic and ambipolar diffusion with heating, and ionization chemistry. The later model also needs stellar irradiation, radiation transport and thermochemistry. |

See the [disc method review](galaxy/M6_DISC_METHODS.md) for the distinction between local
self-gravity and a global wind. A turbulent magnetized disc is a separate application
from the isolated growing wave.

## Manuscript

[Version 25](../paper/final/main.pdf) is a methods and verification draft.
The [change log](../paper/final/CHANGES.md) lists its evidence. The final author and
contribution list, BMFTR grant number and ErUM-Data-Hub reference still need confirmation
before submission. See the [editorial review](../paper/final/REVIEW.md).

## Earlier engineering notes

The following measurements and statements about open work describe earlier revisions,
starting with the review of 20 December. The table above gives the current counts.

The [Slurm schedule](M5_GEOMETRY_RELEASE.md) ran all ten release-scale
geometry cases twice. Ordinary CI verifies the archived outputs.
The [owner-local moving MHD checks](../benchmarks/m4/moving-bins/owners/README.md)
and [sparse face and checkpoint comparisons](../benchmarks/m4/moving-bins/owners/halo/README.md)
extend M3. The [distributed restart](../benchmarks/m3/restart/README.md)
also reproduced all 14 remaining updates after switching between
eight and 96 ranks in either direction. On 96 ranks, the median
elapsed time to resume and finish the 8³ gas test fell from 125.46
to 26.09 s. The [reconstruction tests](../benchmarks/m3/restart/geometry/README.md)
also verified one clip per irregular cell and one solve per face,
including a 64-cell case with 96 ranks. The [operator measurements](../benchmarks/m3/operator-faces/README.md)
show that a second face array can be removed on drifts and
reopenings. In the 8³ case this saves 422,344 bytes of array
storage per rank per operator. Each rank still stores the full
accepted geometry.
The [magnetic reconstruction comparison](../benchmarks/m3/owner-slopes/README.md)
reduced 8³ drift fits by 33.6% on four ranks and 43.9% on eight
ranks during a mixed-clock restart. All six continuations matched
the serial checkpoint. Across four REANA pairs per layout, median advance time fell 25.0% on eight ranks and rose 3.4% on four ranks with two workers each. The order dependence prevents a general speedup claim. M3 remains at 15 of 16.
The [swept-cover measurements](../benchmarks/m3/swept-cover/README.md)
compare the same solver with a tighter distance bound. Across three 8³ reopenings the tighter search reduced candidate visits from 158,382 to 52,860. Median proof time fell 52.9% at four ranks and 44.2% at eight ranks on REANA.
The [distributed path index](../benchmarks/m3/trajectory-halo/README.md)
matched every per-cell verdict across five REANA comparisons.
At 32³ on eight ranks the largest search index held 10,400 of 32,768 trajectories (31.74%).
The [clock and magnetic comparisons](../benchmarks/m3/clock-caps/README.md)
reproduced all twelve mixed-clock continuations. On eight ranks the 8³
run avoided 104,832 bytes of limit packets over three reopenings and
reused 56,854 face assignments across 14 ticks. Fixed-size collectives
remain. In the [six-round study](paper/AI_NATIVE_METHODS_DRAFT.md#53-separating-magnetic-reconstruction-from-the-neighbour-search)
of earlier revisions, owner slopes alone changed paired median advance
time by −1.9% on four ranks and +2.1% on eight. The tighter search
shortened all twelve comparisons with owner slopes. The distributed
catalogue and inter-node qualification remain open.
The [motion index comparison](../benchmarks/m3/motion-indices/README.md)
measured 93.05% less heap payload for cell and face lookups at 8³
on eight ranks. The measurement excludes the geometry itself and
cannot predict the reduction in peak process memory.
At 8³ on eight ranks, [local face delivery lists](../benchmarks/m3/peer-faces/README.md) used at least 85% less peak storage per rank. The grouped magnetic request planner preserved the same face routes, serial tick histories and final checkpoints.

The [8³ mixed-clock comparison](../benchmarks/m3/incident-clocks/README.md) reduced each of the two posting passes on eight ranks from 4,061 to at most 1,042 visits per rank and tick. The magnetic delivery lists peaked at 14,208 bytes per rank against a previous minimum of 16,384. The MPI milestone remains at 15 of 16.
See also the [M5 methods and limitations register](CORE_SOLVER_LIMITS.md).
The [constant-gauge and magnetic-mean review](../tests/reference/m2c_oblique_wave/b01-gauge-w96-20261220/README.md)
covers 576 frame windows through 75% of the period. The [moving-cell comparison](../benchmarks/m4/moving-bins/owners/scaling/evolved/README.md)
resolves the 32³ geometric stop and compares all ten short wave runs
against analytic volume means. The M2 full-period requirement stays open.
The [disc programme](galaxy/M6_DISC_METHODS.md) and cosmology account
for the other 50 tasks. A completed measurement can record a failure.
These counts give no estimate of the remaining computing time.

The [extended replay](../tests/reference/m2c_oblique_wave/b01-gauge-w96-20261220/README.md)
covers both waves through 96 of 128 windows in all three frames.
The constant gauge matched at 576 checkpoints across 295,972 Heun
stages. Each trajectory needs 32 more windows. The [8³ field error history](../tests/reference/m2c_oblique_wave/b01-errors-w96-20261220/README.md) shows a 69.26% initial error relative to the perturbation amplitude. At W96 the errors were 68.84% for the standing wave and 68.79% for the travelling wave. A [separate projected opening](../tests/reference/m2c_oblique_wave/split-projection-20261215/README.md) reduced the initial error to 68.81% with identical gas and geometry. The first accepted interval showed only a 0.648% relative reduction. The original wave series is unchanged.

A [separate compact quadratic projection](../tests/reference/m2c_oblique_wave/compact-split-20261215/README.md)
reduced first-step magnetic error from 68.81% to 12.93% of the wave
amplitude in all six pairs. All 36 raw divergence comparisons worsened.
The arithmetic-face diagnostic on the analytic averages explains
part of this discrepancy. Keep this method experimental.

The [69-cell contact
census](../benchmarks/m2/events/COUPLED.md#independent-p28-census-and-exposure)
verified 246 components. One M2 item remains open.

The [incident polygons](../benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_VERTICES.md) comparison on two nodes reduced
received traffic by 53.1% on one irregular 16³ endpoint and 19.0%
on the 4³ gas trajectory relative to the paired builder. Timings
on the gas trajectory were similar. Global face metrics remain.

[Face tensor routing](../benchmarks/m4/moving-bins/owners/scaling/compact/FLUX_MOMENTS.md) reduced received bytes
by a further 17.1% on the 16³ geometry sample and 4.5% on the
4³ mixed gas run. Both used two nodes. The gas timing and peak
memory were similar. Distributing the remaining surface and cell
measurements and the synchronized state is still necessary.

[First-ring stencil storage](../benchmarks/m4/moving-bins/owners/scaling/compact/FIRST_RING_KEYS.md) reduced the index and image
arrays from 3,712,576 to 714,736 bytes on eight ranks at the first
synchronization of the 8³ Lloyd shear. Serial, eight and 96 ranks
on the Slurm cluster agreed at all 16 ticks. Six paired REANA
timings showed no consistent speedup. Global mesh data and
synchronized restart still limit M3.

[Checking continuous mesh motion](../benchmarks/m4/moving-bins/owners/scaling/compact/KINETIC_SLACK.md) with integer bounds
changed median proof time from 134.44 to 39.67 s on the irregular 8³
gas shear with four ranks and two workers. All 15 comparisons,
including restart and rejected steps, reproduced the earlier
solver histories. Multi-node scaling is still open.

[Sparse operator setup](../benchmarks/m4/moving-bins/owners/scaling/compact/SPARSE_SETUP.md) reduced allocated space for the
neighbour lists and their checks from 1,474,560 to 527,168
bytes during fitting at the first synchronized step on 8³ with
eight ranks. Five MPI comparisons matched serial. Application
traffic was unchanged and no step rebuilt the missing rows.
The ordered face metrics and sample identities remain global.

[Transport adjacency](../benchmarks/m4/moving-bins/owners/scaling/compact/TRANSPORT_ADJACENCY.md) kept 31,924 of
64,976 directed operator entries at the first 8³
synchronization on eight ranks. Allocation for those lists fell
65.4%. All 16 ticks, restart and rollback matched the controls
without additional application traffic. This earlier option built
all rows before releasing the temporary ones.

[Owner cell-to-face lists](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_INCIDENCES.md)
reduced the storage allocated for those lists by 87.5% on eight
ranks at 8³. The solver received 0.31% more application bytes.
All five paired trajectories matched serial. The 16³ geometry
comparison verified motion on 27,847 faces assigned to a rank
that owned neither endpoint. That run used a separate global
neighbour list for the field operators.

[Grouping geometry measurements by rank](../benchmarks/m4/moving-bins/owners/scaling/compact/RANK_DRIFT_METRICS.md)
reduced application receives by 5.64% across 16 ticks at 8³ on eight
ranks. All five paired runs matched serial. Four geometry checks covered
multiple tiles, idle ranks and a stretched box. The accepted catalogue
still occupies memory on every rank.

[Routing face covariances at synchronization](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_TENSORS.md)
reduced received bytes by 11.75% on the four closing ticks and 1.60%
over all 16 ticks at 8³ on eight ranks. All five comparisons matched
serial. These single-workflow pairs do not establish a speedup.

[The synchronized owner curl](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_CURL.md)
passed all 15 REANA cases. At 8³ on eight ranks, the synchronized curl
stored 82.4% fewer face moments and built 13.3% fewer quadratic fits.
Received bytes rose by 3.13% over 16 ticks. Inter-node speed and peak
memory still need measurements.

[Separate magnetic inputs](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_INPUTS.md) matched serial for five mesh and rank combinations.
On eight ranks at 8³, 3,756 cleaning samples served 512 scalar
gradients. The vector stencil still spanned the mesh. Total received
bytes fell by 0.070% relative to the owner-held field run. Measure
peak memory and time across nodes before drawing scaling conclusions.

[Owner-held magnetic fields](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_FIELD.md) reproduced five
MPICH comparisons and a two-to-four rank restart. On eight ranks the
field evaluation and retained row count fell by 87.5%. Temporary
delivery and global magnetic inputs still limit scaling. This result
covers irregular mixed Lloyd steps on 4³ and 8³ cells.

[Owner-held synchronized rows](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_PARENT.md) kept 12, 12, 16 and 24
gas records on four ranks across each mixed Lloyd close. The 17 MPICH
cases and eight Open MPI pairs reproduced the prior checkpoints.
The two-node medians were 12.504 and 12.452 seconds. The extra 0.45%
in received bytes includes explicit checkpoints. Common gas assembly,
global geometry and larger scaling tests keep M3 open.

[Recovering periodic face planes](../benchmarks/m4/moving-bins/owners/scaling/compact/PLANE_REPLAY.md) lowered application traffic on
the 4³ gas trajectory from 19,733,480 to 18,401,812 bytes. All 17 MPICH
cases and both Open MPI placements matched the prior checkpoint data.
The two-node medians were 12.239 and 12.256 seconds. Keep M3 open.

[Retaining incident polygons at synchronization](../benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_CLOSE.md) reduced
polygon copies across four ranks from 2,148 to 809. Received bytes
rose 8.61%. Four paired two-node runs gave nearly identical median
times. All 17 REANA cases matched. Keep the route opt-in while the
synchronized cells and face measurements remain replicated.

[Lloyd window closure](../benchmarks/m4/moving-bins/owners/scaling/compact/LLOYD_CLOSE.md)
saved 346,068 received bytes per irregular 4³ gas run. The two-node
median changed from 12.314 to 12.399 seconds. All four ranks rolled back
after six injected faults. The synchronized state remains replicated.

[Ordered cell checks](../benchmarks/m4/moving-bins/owners/scaling/compact/CLIP_REVIEW.md)
reduced traffic another 12.2% in the 16³ drift, taking it below
complete-coordinate clipping for that case. The 4³ gas comparison
matched the reference payload while receiving 1.5% fewer bytes.
Four pairs on each placement showed no timing improvement.

The [G1–G5 galaxy plan](GALAXY_MERGER_PLAN.md#dependency-order-and-acceptance)
has separate gates. The isolated pair is an experiment outside these
141 items. Its isolated disk control needs to be stable before a
merger can qualify.

## What is actually available

[PR #107](https://github.com/arm2arm/openmhd-rs-/pull/107) merged the
recovery, moving clocks, MPI and gravity controls at `76490d4f`.
[PR #108](https://github.com/arm2arm/openmhd-rs-/pull/108) added the
adaptive 3D solver at `6995ba77`. The [historical #100 benchmarks](../benchmarks/m4/mhd_local_steps/README.md)
retain their original solver revisions and failed checks. See the
[integration record](CODEX_HANDOFF.md#integrating-the-individual-timestep-work)
for the restart format and archive identity.

The evidence column distinguishes accepted scopes
from experiments. Counts refer to their own test sets. Adding them into
one percentage would treat a static geometry test and a whole coupled
solver as equal amounts of work.

| Area | Evidence and scope | Still required |
| --- | --- | --- |
| M0 · method | [Equation and stencil map](PAPER_IMPLEMENTATION_SPEC.md) accepted under the labelled AI review. | Keep project choices and unresolved details explicit, including the [comparison in #73](https://github.com/arm2arm/openmhd-rs-/issues/73). |
| M1 · periodic 2.5D | [214 fresh runs, 58 checks](../tests/reference/m1_final_acceptance/acceptance.json) on the selected fixed/rigid reference. | Preserve these results when integrating shared operators. No general deforming-mesh claim. |
| M2a/b · 3D geometry and operators | [Static geometry](galaxy/M2A_FINALIZATION_STATUS.md) and [revision 2 spatial operators](galaxy/M2B_STATIC_OPERATORS.md) accepted in scope. | Keep the failed original O02 result and independent divergence diagnostics. |
| 🟢 Moving Voronoi mesh · smooth periodic 3D | [Fluid velocities and predictive Lloyd corrections](../benchmarks/m4/moving-bins/RESULTS.md#where-the-mesh-moves) passed the independent 4³ irregular and plane-constrained 8³ tests. [Regular waves](galaxy/M2C_GATE_STATUS.md) and a [69-cell transient face](../benchmarks/m2/events/COUPLED.md) have separate evidence. | Full-period jittered and deforming waves, extra boost windows, repeated nonlinear topology changes and complete stage records. |
| M2c · earlier wave histories | [Windows 10–17](../tests/reference/m2c_oblique_wave/b01-early-w17-20261215/README.md) passed 12,636,160 cell-stage comparisons per fit and all 48 auxiliary endpoint checks, starting at the registered chart change. | The [W1 damping control](../tests/reference/m2c_oblique_wave/b01-start-w1-20261215/README.md) failed on all six original streams. W2–9 remain stopped and the connection to W36 is open. |
| M2c · repeated changes | [Two transient faces on 128 cells](../benchmarks/m2/events/TWO_CONTACTS.md#measured-convergence-on-this-trajectory) passed the physical and convergence checks on 415, 821 and 1,392 guarded intervals. Both finer levels bounded the relative area errors below 1.975e−7. The sites follow prescribed paths. |
| M2c · evolving cleaning scalar | [Window 36](../tests/reference/m2c_oblique_wave/b01-cleaning-w36-20261214/README.md) checked 1,576,960 cell values over both stages of the standing and travelling waves in three frames. [Windows 37–44](../tests/reference/m2c_oblique_wave/b01-cleaning-w44-20261215/README.md) added 12,623,872 comparisons per fit. The [S9 replay](../tests/reference/m2c_oblique_wave/b01-origins-w44-20261215/README.md) matched all 48 window endpoints. | Extend to a full period and test the remaining advective gauge terms. |
| M2c · shocks and transport | See the six-case recovery below. [Planar motion](../benchmarks/m2/planar-motion/README.md) completed 12 regularized/control comparisons. The [new wave and shock runs](../benchmarks/m4/moving-bins/RESULTS.md#analytical-wave-and-shock) with equal and mixed clocks passed 24/24 checks. | Qualify general fluid-driven deformation separately from periodic Cartesian results. |
| M2c · advective potential | [Window 40](../tests/reference/m2c_oblique_wave/b01-advective-w40-20261215/README.md) checked both stages on six deforming waves. All 3,080 stages detected the three scalar-gradient and distortion errors. | Extend the [geometric derivative check](../tests/reference/m2c_oblique_wave/b01-moving-w40-20261215/README.md) across finite topology changes. Its maximum W40 discrepancy was below 1.182e−16. |
| M2c · magnetic correction | The [screened equations](../tests/reference/m2c_oblique_wave/b01-screen-w40-20261215/README.md) passed for 3,080 stages and the [independent fluxes](../tests/reference/m2c_oblique_wave/b01-flux-w40-20261215/README.md) passed for 9,584,748 face evaluations in window 40. | Test additional frames and discontinuities, including degenerate fans. |
| M2c · coupled gas and induction | [Six W40 histories](../tests/reference/m2c_oblique_wave/b01-gas-w40-20261215/README.md) reproduced the two stages from opening gas, A, φ, origin and both meshes. Each interval restarts from the recorded state. The gas error was below 5.56e−15. |
| M2c · moving-cell transport | [Six W40 paths](../tests/reference/m2c_oblique_wave/b01-donor-w40-20261215/README.md) passed for 1,576,960 cell-stage evaluations. The independent check recovered 300 faces from exact periodic geometry. | Extend across the other windows and test nonlinear states. |
| 🟢 Individual timesteps · gas and MHD | [Four levels, automatic CFL and deferred flux](../benchmarks/m4/moving-bins/RESULTS.md#which-clocks-were-tested) passed on moving volumes. The wave's time orders were 2.01–2.08. Two pending restarts matched serial across 4 → 96 ranks. Both [64³ Drift vortices](../benchmarks/m4/drift-steps/scale/RESULTS.md) passed the frozen field and spectrum checks at t = 1. | Reduce the [35–38% extra face work](../benchmarks/m4/drift-steps/README.md#measured-cost-at-comparable-accuracy) at matched accuracy. Extend the [held-force comparison](../benchmarks/m4/gravity-clocks/held/README.md) to changing owners and sustained motion. The original varying-cap ladder passed three of eight. |
| 🟢 Individual timesteps · certified 3D contacts | [Two local bins and three refinement levels](../benchmarks/m4/topology-clocks/RESULTS.md) passed for off-grid crossing, layer shear and fluid motion on 27 cells. Gas transfers stayed with their owners through face birth and retirement. | [Five short PM cases](../benchmarks/m4/topology-clocks/GRAVITY.md) passed. Test repeated changes on larger nonlinear meshes, MPI ownership and gravity work. All faces still use the common guarded grid. |
| M3 · MPI and Rayon | [21 families reproduced serial outputs](M3_PARALLEL_RESULTS.md). [Peano–Hilbert weighting](M3_CURVE_COMPARISON.md) and the [adaptive 4 → 48 rank restart](../benchmarks/m4/adaptation/RESULTS.md#two-node-restart-on-96-cores) passed. The new [owner-local 4 → 96 restart](../benchmarks/m4/moving-bins/owners/README.md) reproduced all ticks with pending cell exchanges. [Routing face results and collecting checkpoints on one writer](../benchmarks/m4/moving-bins/owners/halo/README.md) cut measured traffic by 54.4% on the 48-rank wave. [Gas stencil exchange](../benchmarks/m4/moving-bins/owners/stencil/README.md) reduced it by a further 21.6% to 99.0 MiB. The 48-rank wall time increased from 10.72 to 11.01 s. A separate [owner-distributed induction solve](../benchmarks/m4/moving-bins/owners/projection/README.md) matched all 128 ticks. Repeated matrix exchanges increased 48-rank advance traffic by 7.83×. At [16³ on two nodes](../benchmarks/m4/moving-bins/owners/projection/relay/README.md) the distributed solve cut median time by 18.3% on 16 ranks. Forwarding reduced the inter-node vector payload by 48.0%. The [follow-up with threaded geometry and owner-local magnetic work](../benchmarks/m4/moving-bins/owners/projection/metric/README.md) matched all 18 MPI runs to serial. Four ranks of four workers took 25.70 s against 55.00 s in serial. The [distributed matrix and gas-fit comparison](../benchmarks/m4/moving-bins/owners/projection/assembly/README.md) reduced the matched four-rank median from 25.68 to 23.33 s. All 16 timed MPI trials matched serial with the same window-three change of owners. The [comparison including magnetic prediction work](../benchmarks/m4/moving-bins/owners/projection/assembly/work/README.md) kept all owners in place through the same switch. On four ranks the 16³ median fell from 23.38 to 22.12 s. Both 8³ controls slowed down. In a separate 4³ irregular gas trial the four-rank opening time fell from 73.60 to 16.10 s. | On the 16³ wave, geometry and operator construction took 9.99 s of the 16.84 s advance. Peak memory was 601 MiB per rank. Quadratic and linear fits can run locally on intermediate ticks. [Synchronized derivative ownership](../benchmarks/m4/moving-bins/owners/scaling/synchronized/README.md) reduced median advance by 2.58% at 16 ranks in a separate trial. [Owner-local rollback](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_ROLLBACK.md) stores up to 768 of 4,096 rows per rank in the eight-rank wave. [Opening geometry](../benchmarks/m4/moving-bins/owners/scaling/compact/WINDOW_GEOMETRY.md) can be released after the first drift. Distribute the next geometry and synchronized state, then repeat scaling. |
| 🟢 Adaptive 3D cell splitting and merging · synchronized periodic MHD | [Seven comparisons](../benchmarks/m4/adaptation/RESULTS.md) checked changing the owner count, gas integrals, A and scalar transfer, curl, mean B, boosted motion, smaller spatial errors and exact restart. [Slice and volume shares](images/adaptive-remap-3d.png). | Limit divergence and mixing over longer runs. Replace global rebuilds with local geometry, migrate owners and test coupled collapse. |
| M4 / G1–G2 · gravity | [63 static gates](galaxy/STATIC_GRAVITY_COMPARISON_RESULTS.md), [seven force-gradient catalogs](galaxy/G1_FORCE_GRADIENT.md) [22 fixed gas checks](../benchmarks/gravity/gas-blob/MAGNETIC.md) and [seven moving-gas checks](../benchmarks/m4/moving-bins/RESULTS.md#self-gravity). | The [3D two-component pilot](../benchmarks/cosmology/coupled-box/RESULTS.md) now measures reciprocal gravity, potential energy and work of mass transfer. Extend the short moving-volume test to equilibrium, resolved collapse and scalable force accuracy. |
| C1 · expanding dark matter | [Particle-mesh, Gaussian split and block stepping](C1_PERIODIC_DARK_MATTER.md) exist. [Mutual TreePM](C1_TREEPM.md) passed small force, particle clock and restart controls. [64³ mixed particle clocks](../benchmarks/cosmology/nonlinear-clock/RESULTS.md) passed a short nonlinear restart with eight PM intervals at all three tree openings. With shared steps matched power passed **0/12** bands at 32³ and **6/12** at 64³. With [adaptive steps](../benchmarks/cosmology/nonlinear-clock/MATCHED.md) it passed **12/12** at 64³. | The [softening histories](../benchmarks/cosmology/nonlinear-clock/softening/histories/RESULTS.md) missed one of 24 halo counts, and the owner closed C1 with that failure on record. A larger sample of haloes would settle it. |
| C2 · fixed 3D gas and dark matter | [17 controls](../benchmarks/cosmology/coupled-box/RESULTS.md) and [3/3 fixed 64³ + 64³ growth tests](../benchmarks/cosmology/coupled-box/RESULTS.md#fixed-grid-growth-at-64-cells-per-axis) passed. [All three restarts](../benchmarks/cosmology/coupled-box/RESULTS.md#restart-from-a-saved-large-grid) were byte exact. The [8³ sheet](../benchmarks/cosmology/coupled-box/RESULTS.md#two-node-first-crossing) restarted on 96 ranks. [Rolling saves](../benchmarks/cosmology/coupled-box/RESULTS.md#rolling-mpi-restart) passed across 2 → 4 ranks. | Resolve the default energy error. The [face-work alternative](../benchmarks/cosmology/coupled-box/RESULTS.md#gravitational-work-and-positivity) failed four collapse runs and four additional smoothing diagnostics. |
| C2 · gas heating during collapse | [Four 32³ plane-symmetric cases](../benchmarks/cosmology/coupled-box/RESULTS.md#spatial-comparison-at-fixed-softening) passed pressure, central heating and time refinement. Both 192-step restarts were exact. | Local entropy loss reached 15%. Both gas reconstructions lost pressure at 8³ and failed central heating at 16³. Resolve the [work and impulse mismatch](../benchmarks/cosmology/coupled-box/RESULTS.md#local-heat-loss-during-first-crossing). Keep 3D TreePM separate. |
| C2 · adaptive 3D collapse | [Moving 3D gas and 64 live particles](../benchmarks/m4/adaptation/GRAVITY.md#measurements-at-fixed-scale-factor) passed short nonexpanding PM, kick-work and restart comparisons. The [planar pilot](../benchmarks/cosmology/planar-gas/README.md) includes expansion. | Force resolution and work through collapse, moving 64³ + 64³, gravity clocks during expansion, distributed storage and FFTs, magnetic expansion and matched 3D boxes. |
| C3 · galaxy formation | [Serial controls](../benchmarks/cosmology/k08/README.md) and [distributed stellar, wind and BH controls](../benchmarks/cosmology/wind-mpi/README.md) on synthetic data. | Validate C2, add a radiation history, test resolved haloes, and check convergence of the stellar and feedback observables. |
| Isolated pair · side experiment | [Two disks and live halos](../benchmarks/galaxy/isolated-merger/README.md) with 10,000 gas cells and 10,000 halo particles each. Original centers stayed together through 10 Gyr. The strongest secondary aperture ended at 1.15% of gas. | The isolated gas disk contracted by 72% in radius over 7.70 Gyr. Stabilize the control and check resolution before interpreting central densities. Gas stays in the plane and there are no stars. |
| G3–G5 · galaxy physics | [Cooling and interstellar-medium design](galaxy/ISM_STAR_FORMATION_SPEC.md) and [galaxy plan](GALAXY_MERGER_PLAN.md). | One-zone controls, star formation and feedback budgets, isolated galaxies, then a resolved merger. |
| M5 · release | The [two-node wave results](M3_PARALLEL_RESULTS.md#moving-mhd-on-two-nodes) include phases, input hashes, resource use and a reproduced figure. Weak efficiency was 14.5–36.2%. | Unified release matrix, reproducible archives, scientific review and tag checks. |
| M6 · discs | [Gressel papers and Rust code reviewed](galaxy/M6_DISC_METHODS.md). Unscheduled. | Shear boundaries and gauge, sheet and vertical vacuum gravity, cooling, non-ideal transport, dust drag and diffusion. These are independent of the first gas and dark-matter box. |

### Latest build and physical checks

[Paired moving endpoints](../benchmarks/m4/moving-bins/owners/scaling/compact/PAIRED_ENDPOINTS.md) passed all
17 coupled comparisons. On the separate irregular 16³ mesh the
busiest rank reconstructed 977 cells, including imports. All ranks
still receive the measured geometry. One mixed 4³ gas run used
53.2% more receive bytes and took 1.4% longer. Keep M3 open until
the global transfers are removed and scaling is measured across nodes.

The [gravity work build](../tests/reference/m4_face_work/8d3cca55dc/checks.json)
at `8d3cca55dc` passed 895 workspace tests on nnewl2, ten separate
release geometry tests and a debug restart. REANA passed 25 MPI
application tests. Both builds passed 40 focused release tests. Each
ran eight cases with one process, including one exact midpoint restart.
Both replays verified 47,244 committed face transfers across the two
archives, excluding duplicate restarts.

The [translating grid build](../tests/reference/m4_pm_grid/2dee1ae974/checks.json)
at `2dee1ae974` passed 893 workspace tests in 70 suites on nnewl2,
including all 889 previously enabled tests. Ten separate release
geometry tests and a debug restart also passed. REANA passed 25 MPI
application tests. Both builds passed 31 library and seven example
release tests. Each ran 18 one-process cases, including three exact
midpoint restarts. Both systems replayed the joint archive and the
[work identity](../benchmarks/m4/adaptation/volume/grid/CONTINUITY.md).

The [motion tests](../tests/reference/m4_pm_transport/46fb6a0b41/checks.json)
at `46fb6a0b41` passed 889 workspace tests in 70 suites on nnewl2,
including all 885 previously enabled tests. The ten
excluded geometry tests passed in release mode. The debug restart
and 25 standalone MPI application tests also passed. Both nnewl2
and REANA passed 27 library and five example release tests and
ran 14 cases each. Both platforms checked all 28 executions, four
exact restart comparisons and the [grid displacement study](../benchmarks/m4/adaptation/volume/transport/README.md).

The [adaptive gravity checks](../tests/reference/m4_pm_remap/a555f1fc6c/checks.json)
at `a555f1fc6c` passed 885 workspace tests in 70 suites on nnewl2,
including all 882 previously enabled tests. All ten separate release
geometry cases, a debug restart and 25 standalone MPI application tests
passed. The [remap study](../benchmarks/m4/adaptation/volume/remap/README.md)
ran 14 one-process cases on each of nnewl2 and REANA with four exact
restart comparisons. Both systems replayed the full archive.

The [build and regression record](../tests/reference/m4_volume_cic/4fe11a1392/checks.json)
at `4fe11a1392` covers 882 enabled workspace tests, all ten ignored
geometry cases run individually in release mode and a debug restart on
nnewl2. All passed. REANA rejected the initial standalone MPI build
because its separate Cargo lockfile lacked the new moving-mesh
dependency of cosmology. Revision `5f1dff38` added that entry without
changing the solver. All 25 MPI application tests passed on REANA.
The new volume-force experiments ran with one process per case.

The [64³ vortex with local gas timesteps](../benchmarks/m4/drift-steps/scale/RESULTS.md)
passed both pending-flux restarts and reached t = 1 on nnewl2.
Fixed and rigid-rest used mixed clocks in 2,660 of 2,661 and 2,735 of
2,736 intervals. Both charts passed all 13 comparisons for each of the
three pairs of local, synchronized and CT128 solutions. The closest result
was rigid-rest x-momentum at 98.11% of its limit. nnewl2 and REANA
replayed all 78 comparisons and rejected 14 altered records. Cost at
matched accuracy and deformation remain separate questions.

The [volume-integrated gravity comparison](../benchmarks/m4/adaptation/volume/README.md)
uses the measured 3D Voronoi cells to deposit the gas and return
its average acceleration. Both nnewl2 and REANA completed seven
adaptive cases and a [five-run follow-up](../benchmarks/m4/adaptation/volume/CONTACT.md)
with exact restarts. On the 27-cell changing contact the original
energy diagnostic fell from +0.07583% to +0.02581%. All five potential
definitions still showed a drift. The [centroid clock study](../tests/reference/m4_contact_gravity/6f7901a721/force-clock/README.md)
found little benefit from shortening the synchronized gravity step.

The [live gas and particle comparison](../benchmarks/m4/adaptation/volume/work/force/live/README.md)
tested 64 moving particles and 27 gas cells across one contact at three
gravity timesteps. All 12 trajectories matched their restarts. At the
finest step the 64³ TSC force mesh reduced the final RMS particle
position difference from direct periodic gravity to 4.02e-9 box
lengths, compared with 2.03e-5 for 8³ CIC. Even with direct particle
forces the full-system energy change remained 3.95e-5 in code units.
The [energy replay](../benchmarks/m4/adaptation/volume/work/force/live/budget/README.md)
traced 94.27% of this change to gas responding to particles. The
independent Fourier calculation recovered the applied accelerations
and the budget closed to roundoff on all 12 trajectories. These are
force mesh sizes for a nonexpanding control.

The [changing contact audit](../benchmarks/m4/adaptation/volume/work/force/live/transfer/README.md)
verified 1,250,016 face updates with both gravity kicks and a restart.
At the finest direct step, 95.9% of the signed residual from gas
responding to particles accumulated outside the contact interval.
An independent trial using a common face potential cut the total
energy discrepancy 76-fold at this step. It also decreased the
periodic mean gas entropy in 52 of 56 intervals across the twelve
runs. The existing update had zero such decreases. We rejected the
trial and retained the original solver.

The [three-level PM comparison](../benchmarks/m4/gravity-clocks/README.md) paired each gas cell and
particle on the faster gravity clock. The 18 trajectories included
a changing contact, repeated edits on 64–65 moving cells and a
boosted repeat. Every trajectory matched a second run on the other
node and a midpoint restart. The mixed contact reproduced the
deferred transfers. Its final gas-momentum difference under
refinement fell by a factor of 1.63, compared with 3.92 using
uniform fine kicks. The energy discrepancy persisted. Each block
took thirteen masked solves compared with five in the control.

A [second gravity schedule](../benchmarks/m4/gravity-clocks/held/README.md) holds each slow interaction's force
between samples and corrects its total impulse at the next sample.
At fixed gas cadence it reduced the finest pre-contact gas momentum
difference 422-fold. At the finest resolution through the contact,
the difference fell 53-fold. Both comparisons use uniform fine gravity
as the reference. The mixed schedule still needed 13 grid solves
per block. Energy drift remained near +4.66e−4 through the contact.

The [smooth density wave](../benchmarks/m4/adaptation/volume/work/flux/README.md)
compares two reciprocal gas and particle forces with the spectral
reference on 64 gas cells and 64 particles. Both alternatives balance
the impulse and the work of interpolated momentum. All 12 restarts
matched and the mean gas entropy rose in all 36 gravity intervals.
Constant reconstruction reduced the gas work residual 56-fold on the
fixed mesh but only 2.66-fold on the translating mesh. Its initial
gas force error was 50%, compared with 21.46% for the reference.
The linear alternative left most of the flux discrepancy. Neither
alternative is adopted. A separate [swept-volume calculation](../benchmarks/m4/adaptation/volume/work/flux/README.md#a-separate-check-on-the-moving-faces)
reproduced the motion work in all 36 intervals. With eight gas cells
along the wave the initial linear motion term changed sign when the
force mesh doubled from eight to sixteen nodes.

The [live grid comparison](../benchmarks/m4/adaptation/volume/work/flux/refine/README.md)
keeps 512 particles while varying gas and force spacing. On 4³ gas
cells with translating generators the initial spectral force error
fell from 5.194% to 0.730% as the force grid doubled. The residual
gas work increased by 4%. All 12 first levels with 8³ gas cells
failed the specified gas schedule. Refinement stopped. The new
two-window schedule passed all 48 trajectories and 144 intervals.
The [particle comparison](../benchmarks/m4/adaptation/volume/work/flux/refine/particles/README.md)
also passed 48 trajectories, including 24 shared controls. A smaller
initial force error did not consistently improve the total energy
balance. Coupled self-gravity remains open on deforming cells.

The [fixed gas cadence experiment](../benchmarks/m4/adaptation/volume/work/flux/refine/fluid/cadence/README.md)
compared two and four gravity intervals on the same four gas windows.
The change in total energy balance was 0.81–1.94e−9 for gas-driven
motion. Doubling gas and mesh updates at fixed gravity shifted it by
46.99–51.29e−9. Gas self-gravity accounts for most of that shift.
The [fixed gravity comparison](../benchmarks/m4/adaptation/volume/work/flux/refine/fluid/cadence/motion/README.md)
held the path through the midpoint while halving gas steps. The
energy change shifted by 0.93e−9. Updating the Lloyd-corrected paths
twice as often added 46.06–50.36e−9. All 18 cases repeated exactly.
The sign of gas work from particles still depends on particle sampling.
Full self-gravitating collapse remains open.

On the separate adaptive test with 64 initial gas cells, the largest
instantaneous potential jump on the 8³ grid was 2.75e−5 in code units.
The recorded density mixing predicts it even with gravity kicks
disabled. Keeping each donor density on its own piece removed the
jump to roundoff in a snapshot calculation. Transport of these pieces,
long-term accuracy and cost are still open. No default changed.

The [constrained weights](../benchmarks/m4/adaptation/volume/remap/README.md)
preserved the gas mass at PM nodes during edits. The maximum jump at
8³ fell to 3.15e−14. Total energy still drifted by −5.76e−8 over
four short intervals. A one-spacing translation with fixed factors
changed a force component by 0.0306. Translating the correction
along with the matter restored agreement to roundoff on saved
states.

The [centroid motion experiment](../benchmarks/m4/adaptation/volume/transport/README.md)
retained the small 8³ edit jump while recomputing the correction at
both kicks. A displacement of one grid spacing passed. Under a small
bulk boost on a fixed PM grid, particle acceleration still changed by
9.08e−5. Replaying the saved states with gas and particles both shifted
back reduced the difference to 1.36e−14 at the finest sampling.
The unboosted calculation had ΔE = −5.78e−8.

With the [gravity grid moving at the imposed velocity](../benchmarks/m4/adaptation/volume/grid/README.md)
the recorded gas and particle accelerations agreed exactly after both
unit boosts on three grids. At 16 times the velocity their largest
difference was 1.34e−15 or less. In the 64-cell rest test at 8³,
the gas contribution to ΔE was −5.79e−8, with −5.91e−8 in the
no-edit control. In the separate 27-cell changing-contact test with
volume assignment, particles contributed +4.28e−4 of +4.67e−4.
These are short tests in a fixed-size periodic cube. General motion
and energy closure remain open.

The [per-face audit](../benchmarks/m4/adaptation/volume/work/README.md)
at 8³ recovered the same gas residual with equal and mixed clocks.
Two allocations of work closed the global sum in diagnostic copies
but increased the worst local decline in P/ρ^γ. On the changing-contact
control, the gradient of the deposited particle potential differs from
the applied force. That difference accounts for 99.89% of the particle
residual with volume assignment. An isolated change in particle force
would introduce a net impulse. Neither correction was adopted.

The [changing-contact gravity test](../benchmarks/m4/topology-clocks/GRAVITY.md)
at `6f7901a721` passed five cases on each of Newton and REANA. The same
source passed 878 workspace tests, all ten separate geometry cases, a
debug restart and 25 MPI regressions. Two
local gas bins crossed 20 face births and 20 retirements with 64 live
particles present. Each platform restarted exactly. A late force
failure and a rejected history each left the parent checkpoint intact.
This short serial test retains synchronous gravity. The PM pair-energy
budget drifted by 0.07583% with either gas schedule. See the
[independent energy partition](../benchmarks/m4/topology-clocks/GRAVITY.md#why-the-energy-test-stays-open).

The [changing-neighbour solver](../benchmarks/m4/topology-clocks/RESULTS.md#combined-result)
passed **24/24 cases on each of nnewl2 and REANA**. It retains gas
balances by cell ID through face insertion and removal.
Both Newton and REANA passed the six uniform controls and the three-frame
nonuniform comparisons for a prescribed crossing, shear, fluid advection
and two predictive Lloyd meshes. The initially rejected Lloyd path
had 121 births and 20 retirements after the polygon derivative repair.
The irregular path had six births and seven retirements. Its finer
comparison had the larger gas difference. Keep repeated nonlinear
convergence and distributed event execution open.

The [adaptive continuation](../benchmarks/m4/topology-clocks/RESULTS.md#adaptive-restart-timing)
split the moving central cell after a contact change. It restarted
with 18 pending owners, retired the new child at the next synchronized
boundary and reproduced the final checkpoint exactly on both platforms.

The [adaptive 3D suite](../benchmarks/m4/adaptation/RESULTS.md)
passed seven comparisons and three magnetic cycling controls. The
first insertion received volume from ten neighbours. All five gas
totals stayed within 4.45e−16 of their reference scales in the short
moving test. The complete trace matched after two restarts. Eight
split–merge cycles damped the fluctuating magnetic energy by 0.188%
at 4³ and 0.00171% at 8³. Independent divergence peaks increased
versus the fixed-count control on the moving 4³ mesh.

The [coupled 4³ gas and particle controls](../benchmarks/m4/adaptation/GRAVITY.md)
identified an instantaneous change in deposited PM energy whenever
the gas sources moved during a cell edit. Retaining 64 source sites
cut the largest jump in the active mixed-clock run from 8.42e−4
to 5.56e−17 or smaller. The gas, particle and pair energy still
drifted by −2.03e−8 over four intervals. The retained sites have
fixed sampling resolution. The method is experimental.
The [coupled two-to-four rank restart](../benchmarks/m4/adaptation/GRAVITY.md#collective-comparison-results)
matched the serial gas, particle and PM checkpoint after all four
intervals. A missing force on rank 1 caused a collective rollback.
The MPICH test partitions the hydro faces and replicates the force.

[The combined revision 779654b2bd](../tests/reference/m4_adaptation/779654b2bd/checks.json)
passed formatting, strict Clippy, 873 workspace tests, all ten separate
geometry regressions, debug restart, the MPI build and 25 MPI tests.
The seven serial PM traces reproduced every physical line of the
earlier release. Checkpoint equality is checked within each build.

[Revision 6737bf0462](../tests/reference/m4_adaptation/6737bf0462/checks.json)
passed 872 workspace tests, ten standalone geometry regressions and
23 MPI tests. The earlier [adaptive implementation](../tests/reference/m4_adaptation/3616148cd5/checks.json)
passed 870 workspace tests before the two additional balance checks.
The following earlier results have their own source pins.

The [moving solver at 330acffa06](../tests/reference/m4_moving_bins/330acffa06/checks.json)
passed 862 workspace tests, all ten separately run geometry tests and
23 MPI tests on REANA. Both release and debug restart checks passed.
The [full comparison](../benchmarks/m4/moving-bins/RESULTS.md) records
25/25 moving-volume checks, 7/7 irregular checks and 7/7 gravity checks.
All four [Newton runs](../tests/reference/m4_moving_bins/330acffa06/newton-1728.json)
reproduced serial checkpoints with 96 ranks. Cell storage is replicated.

At 64 × 4 × 4 the mixed-clock density errors were 0.00948% for a
smooth wave and 2.046% for the Sod shock. The guide field is constant
in both analytical solutions. Each run used 512 or 1,024 steps per
owner. At the same macro interval the mixed schedule used 67% more
face solves than the synchronous one. See the [analytical tests and
work counts](../benchmarks/m4/moving-bins/RESULTS.md#analytical-wave-and-shock).

![Numerical profiles against the exact gas solutions with the two sets of generator tracks](images/moving-clocks-profiles.png)

![Measured moving gas cell widths and compression](images/moving-bins.png)

The earlier [REANA record](../tests/reference/c2_coupled_box/27553dae41/checks.json)
for `27553dae41` covers 16 successful workflows. The workspace passed
851 tests. The ten geometry tests ignored in that invocation each
passed separately. Strict Clippy, formatting, 23 standalone MPI tests,
64 release checks and a debug restart check passed. Some suites share
tests. The physical checks above keep their own verdicts. In particular,
[work sharing alone](../benchmarks/cosmology/coupled-box/RESULTS.md#can-sharing-work-alone-prevent-the-first-loss)
cannot prevent the first thermal deficit at 8³ with the observed
mass transfer and momentum.

## Where the Rust methods differ from the paper

The conservative moving-face gas update and cell-centred vector
potential remain the core design. The code reconstructs B with a
discrete curl and adds the mean field. Project-specific choices include
the time integrator, projected initial field, screened correction and
the Cartesian Drift flux. The [operator comparison](SOLVER_REVIEW.md#3-motion-reconstruction-and-adaptation-have-different-evidence)
details the checks. The Cartesian reconstruction assumes regular
lines of cells. A successful vortex on that grid cannot justify using
the same stencil on an arbitrary Voronoi mesh. Keep independent
least-squares, face-mean and limited-face divergence measurements.

## Six previously failed C03 checks

The [Drift release](../tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json)
`bdeda42e1f` recovered **six of six** on REANA. The full 28-case review
includes two sphere and two tube refinement ladders, eight boost pairs,
and independent endpoint measurements for each 64³ blast and vortex.
The rigid vortex matched [all 13 Newton checkpoints](../tests/reference/m2_c03_recovery/bdeda42e1f/thread-parity.json).
Its x-momentum error of 0.01468371 was 1.91% below the limit of 0.01496891.
The earlier Guide, Slip and Centered builds recovered five of six each.
The [full history](../benchmarks/m2/c03/RECOVERY.md) preserves those
misses. Keep the opt-in profile separate from default behaviour and
from the pending deforming-mesh tests.

![Six benchmark verdicts by release, with accuracy margins](images/c03_recovery_20261212/progress.png)

## Where the physics is already visible

The [50 Mpc/h planar cosmological test](../benchmarks/cosmology/planar/README.md)
evolves 4096 collisionless columns from redshift 49 to 0. Peak CIC density
rises from 1.24 to 113.93 times the mean, and the lattice folds. Doubling
particle and mesh resolution changes the long-wave modes by 2.732%.
[Watch the evolution](images/c1_planar_20261212/collapse.mp4) ·
[Compare resolutions](images/c1_planar_20261212/resolution.png).

The [coupled 2D experiment](../benchmarks/cosmology/planar-gas/README.md)
splits the same total mass into 84% dark matter and 16% gas. It evolves
the gas on actual Voronoi cells with Lloyd motion and conservative
insertion. Halving the logarithmic step cap changed the final long-wave
gas modes by 0.0301%. The PM spacing stays at 0.78125 Mpc/h even in
the densest region. [Movie](images/c1_gas_20261212/gas.mp4) ·
[Fixed count versus insertion](images/c1_gas_20261212/refinement.png).

In the [new 3D tests](../benchmarks/cosmology/coupled-box/RESULTS.md),
both components source the same gravitational field. With PM 64³ the
absolute difference between measured gas energy gain and face work fell
from 1.88 × 10⁻⁸ to 1.42 × 10⁻¹⁰ in box units as each population went
from 16³ to 32³. Gas growth error rose from 0.124% to 0.139%. These tests
span a = 0.25 to 0.3125 for one low-amplitude mode. They cannot establish
a convergence rate for nonlinear collapse.

In a [separate comparison](../benchmarks/cosmology/coupled-box/RESULTS.md#how-the-spline-scale-affects-the-result)
we fixed PM at 128³ and changed only the gravitational softening.
At 32³ per component, ε = 1/32 reduced the absolute errors to 0.032% for
gas and 0.040% for dark matter. Reducing ε again increased the gas
error to 0.164%. The eight workflows passed their controls. No default
has changed. [Softening plot](images/c2_coupled_20261213/softening.png)

![Gas and dark matter growth and work mismatch](images/c2_coupled_20261213/controls.png)

The [fixed 64³ + 64³ runs](../benchmarks/cosmology/coupled-box/RESULTS.md#fixed-grid-growth-at-64-cells-per-axis)
all passed the linear tests. The smallest measured errors on this grid
occurred at ε = 1/64, the length where 32³ gas did worse. The largest
measured process footprint was 9.05 GiB. No mesh was refined during
these runs.

![Fixed 64³ + 64³ growth and independent two-fluid errors](images/c2_coupled_20261213/scale64.png)

[First crossing at 8³ and 16³](../benchmarks/cosmology/coupled-box/RESULTS.md#first-crossing)
shows that the gas compresses as particle layers pass through one another.
At 16³ the peak energy defect reaches 1.13 times initial gas energy.
The alternative source closes the work difference but loses pressure.
The two-node comparison confirms the same trajectory, including the
error, on different layouts. The physical collapse gate stays open.
A [local energy breakdown](../benchmarks/cosmology/coupled-box/RESULTS.md#where-the-thermal-energy-went)
over 1,412 steps locates most of the early source loss at ε = 1/16
in the difference between the applied acceleration and a centred
gradient of the potential used to transfer mass.

[Pressure loss by plane](images/c2_coupled_20261213/kicks.png) · [Restart commands](CHECKPOINT_RESTART.md)

A [separate comparison](../benchmarks/cosmology/coupled-box/RESULTS.md#gas-reconstruction-on-the-same-layer-force)
replaced TreePM with a plane-symmetric layer force. Both methods
used the same potential to compute the impulse and the energy of
transported gas. At 16³ and 384 steps the peak error after accounting
for expansion was about 0.0052% of the initial gas energy. Yet Drift
ended with 78.1% of the thermal energy needed to preserve the initial
entropy at the measured densities. Limited linear ended with 75.0%.
The deficit persisted under time refinement.

![Compression and heat retention at 8³ and 16³ with the same gravity](images/c2_coupled_20261213/infall.png)

The [32³ comparison](../benchmarks/cosmology/coupled-box/RESULTS.md#spatial-comparison-at-fixed-softening)
reached the final epoch on both clocks with each reconstruction.
Peak gas density reached 8.65–8.68 times the mean. The particle
layers crossed and the gas heated in the centre. On the same spatial
volumes the 384-step density differences between 16³ and 32³ were
below 0.62%, yet the finer runs contained about three times the thermal
energy. Local K fell by up to 15%. A resolved shock requires convergence
of the energy and gas profiles as well as a credible density peak.

![Gas profiles and the particle fold in the plane-symmetric test](images/c2_coupled_20261213/spatial.png)

![Layer separation, gas density and entropy through first crossing](images/c2_coupled_20261213/sheet.png)

The [first adaptive joint 3D target](ROADMAP.md#c2--gas-and-magnetic-fields-in-an-expanding-box)
starts with 64³ dark-matter particles and 64³ gas cells. It requires
periodic TreePM, conservative adaptation and a separate coupled audit.

In the earlier synchronized cubic test at 64 × 4 × 4 the moving
regularized wave density error is 0.01003%.
The Sod density error is 2.11995%, with the strongest pressure change
0.125 initial cell widths ahead of the analytical shock. The control
without centering achieved 2.08826%. Centering improves mesh quality
but slightly worsens this shock error. These are planar tests with a
constant axial field, fixed connectivity and no gravity.

[Wave and shock movie](images/planar_motion_20261212/wave-and-shock.mp4) ·
[Cell centering](images/planar_motion_20261212/regularization.png) ·
[Blast slices](images/c03_recovery_20261212/blast.png) ·
[Vortex slices](images/c03_recovery_20261212/vortex.png)

![Wave and shock density against exact profiles](images/planar_motion_20261212/profiles.png)

[Measured Newton scaling](../benchmarks/cosmology/planar-gas/slurm/README.md)
favored eight MPI ranks with twelve threads each on this 64² problem.
Ten layouts reproduced all 73 frames and 982 accepted steps. The
96-rank run had max/mean scheduled work 1.027 but received about
13.6 times as much data in aggregate as 8 × 12. Reduce replicated
state exchanges before extrapolating to distributed 3D.

![Newton timing and rank traffic](images/c1_gas_20261212/scaling.png)

The [3D gravity pilot](../benchmarks/cosmology/treepm/README.md)
compared 262,144 collisionless particles and a 128³ PM grid on one
and 96 ranks. The relative total-force difference was 2.18 × 10⁻¹⁶.
Overlapping rank zero's PM calculation with remote short forces
reduced median time per repeated calculation by 24.2% and 23.6%
on two jobs. The first 96-rank job took 41.21 seconds including launch
and output, with an unexplained delay that did not repeat. The FFT
and particle storage still need distribution. The 576-particle
time integration and the 64³ single-epoch comparison are separate.

![Measured gravity, block clocks and PM scheduling](images/c1_gas_20261212/gravity.png)

The [nonlinear restart comparison](../benchmarks/cosmology/nonlinear-clock/RESULTS.md)
used all 262,144 dark-matter particles. Changing the FFT memory access
pattern preserved all six endpoints exactly. At fixed short-range
accuracy, two shared PM intervals were too few. Four just passed and
eight left margin. Those measurements apply to a = 0.59460–0.60601.

![Particle position and velocity errors and gravity timings](images/c1_clock_20261213/clocks.png)

## Implementation order and decisions

The immediate priority is M0–M5. Keep the two accepted references under
regression tests. Pause expansion of the cosmology, galaxy and disc
programmes while the following core work is in progress.

| Priority | Work | Evidence needed before advancing |
| --- | --- | --- |
| 1 · M2 with M4 gas clocks | Extend both deforming wave families, reproduce the evolving scalar, test field transport and repeat neighbour changes on irregular cells. | Full periods in each required frame, decreasing spatial errors and independent divergence, conservation and contact exposure checks. |
| 2 · M3 in parallel | Extend owner-local storage to geometry and common-time operations. Preserve local clocks and pending fluxes through neighbour changes. | Match serial endpoints and restart across layouts. Report per-rank memory and communication on both nodes. |
| 3 · M4 gravity and edits | Test joint gas and particle work on short moving trajectories while M2 continues. Then add local kicks, adaptive collapse, MRI and magnetic collapse with the required boundaries. | Positive states, converged energy, momentum and shock heating, reversible restart and less work at matched magnetic accuracy. |
| Throughout · M5 | Publish small automatic tests, retain failed cases and build the release archive as results arrive. | Repeat the complete matrix, revisit scaling after solver changes and check the eventual tag and notices. |

### Measurements and follow-ups

1. **Completed the C03 recovery on one release** ([#9](https://github.com/arm2arm/openmhd-rs-/issues/9),
   [#105](https://github.com/arm2arm/openmhd-rs-/issues/105)). Checked the
   12 fields, spectra, divergence, positivity, budgets, symmetry,
   stage history and checkpoint continuity. Preserve the 9 December failures
   and keep the opt-in profile distinct from the original method.
2. **Extend the measured clock comparisons**
   ([#14](https://github.com/arm2arm/openmhd-rs-/issues/14),
   [#104](https://github.com/arm2arm/openmhd-rs-/issues/104)).
   Keep the [moving tests](../benchmarks/m4/moving-bins/RESULTS.md)
   for four-level accounting, clock halving and cross-rank resume.
   Repeat the temporal study with fluid-selected trajectories. Extend
   the [reviewed synchronous interval](../benchmarks/m4/moving-bins/RESULTS.md#returning-to-individual-clocks-after-synchronous-review)
   between two mixed windows to a trajectory with a verified face birth
   and death.
   [The first cost measurement](../benchmarks/m4/drift-steps/README.md#measured-cost-at-comparable-accuracy)
   found full face solves at each projection. [Sharing stages across two bins](../benchmarks/m4/drift-steps/stages/RESULTS.md)
   reduced the cost of the old mixed clocks. The synchronized controls
   still won on accuracy and face count on both charts. Separate the induction
   defect and CFL work from the conservative rows needed by active faces.
   Preserve the common-time field and retest the same four errors.
3. **Move from shared-clock MPI pilots to distributed state**
   ([#10](https://github.com/arm2arm/openmhd-rs-/issues/10)).
   Keep one owner per face, a fixed per-ID summation order and reciprocal
   updates. The [local cell ledgers](../benchmarks/m4/moving-bins/owners/README.md)
   now migrate across ranks on smooth windows. Extend this to face
   counters and image keys. Repeat the two-node [#12](https://github.com/arm2arm/openmhd-rs-/issues/12)
   layout and restart tests with topology events. Time bins reduced forecast peak/mean load
   from 1.731 to 1.017 in the Peano–Hilbert test. Actual timestep
   throughput and communication must decide the default.
4. **Couple gravity and finish moving/adaptive validation**
   ([#15](https://github.com/arm2arm/openmhd-rs-/issues/15),
   [#13](https://github.com/arm2arm/openmhd-rs-/issues/13)).
   Extend the [fixed grid checks](../benchmarks/cosmology/coupled-box/RESULTS.md)
   to clustered forces. Extend the [short contact and PM test](../benchmarks/m4/topology-clocks/GRAVITY.md) to repeated events and fluid-selected motion.
   Compare gas acceleration and mass transport across persistent
   faces in smooth stationary and moving controls. Separate
   force, time, softening, particle and gas sampling errors. Keep the 100-cell movie archived and
   excluded. Follow the [gravity work test](../benchmarks/m4/adaptation/volume/work/README.md)
   and the [smooth periodic comparison](../benchmarks/m4/adaptation/volume/work/flux/README.md)
   with separate force and gas mesh refinement. Check swept mass,
   changing weights and entropy with fluid-selected motion. Test paired
   forces for both species on changing contacts. Compare
   transported corrections and retained sources against a force
   reference refined in time and space before adding expansion.
5. **Publish the scientific record** under [#16](https://github.com/arm2arm/openmhd-rs-/issues/16)
   after independent review. Keep numerical changes, validation archives
   and MPI scaling in separate reviewable changes. Archive closed and
   failed outcomes together.
6. **Deferred application work after the core solver.** Resolve the nonlinear timestep error in
   [C1](https://github.com/arm2arm/openmhd-rs-/issues/66). In parallel,
   test the shorter PM clock later in the nonlinear history. Use the
   [first crossing](../benchmarks/cosmology/coupled-box/RESULTS.md#first-crossing)
   to compare gas entropy and the shock with the collisionless sheet
   under spatial refinement. Then compare a matched 3D box,
   baryon fractions, spectra and halo masses. Cooling and star formation
   enter only after those non-radiative controls.

## How to shorten the cycle

Use Newton for fast independent screens and parallel REANA workflows
for registered cases. Run short rigid tests and restart controls before
large sweeps. Reuse an executable only with verified identities. The
[paired timings](C03_PERFORMANCE.md#combining-the-two-optimizations)
varied from 26.9% faster to 11.7% slower by case. Measure fixed-input
time per accepted interval, solves, projection cost, retries, peak
rank load and exchanged bytes. Optimize the largest measured cost
and require scientific parity again.

## When can we run cosmology with gas and dark matter?

Planning estimate made 12 December 2026. **Allow 6–12 months for an
initial validated 256³ + 256³ run**, subject to the capacity and
convergence checks below. Each side count refers separately to gas
cells and collisionless dark-matter particles. This assumes sustained
engineering time, concurrent independent tests on REANA and access to
two Newton nodes. It covers non-radiative gas in an expanding periodic
box with hierarchical time bins. Cooling, stars, feedback, precision
survey statistics and galaxy formation require additional work.

| Earliest target window | Deliverable | What would move the date |
| --- | --- | --- |
| February–March 2027, about 8–12 weeks | Target 64³ particles plus 64³ initial moving cells, with at least two active time bins. Validate uniform expansion, one growing density mode and planar collapse against a synchronized comparison. | Clock or force errors, failure of the gas/particle energy ledger, or inconsistent comoving variables. |
| Spring 2027, about 3–6 months | 128³ engineering box on two nodes. Check migration, restart across rank layouts, growth history, power and halo statistics. | Per-rank geometry replication, communication, force resolution and a slow late-time bin hierarchy. |
| June–December 2027, about 6–12 months | First validated 256³ box, contingent on measured two-node memory and throughput and matching reference runs. | Unresolved C1/C2 convergence, mesh event cost, a redesign of the gravity solver or a larger allocation. |
| 512³ and above | No reliable two-node date yet. Re-estimate after the 128³ scaling measurement. | At today's memory per gas cell, 512³ alone needs several times the total memory of both nodes. |

The 13 December fixed-grid results do not change these estimates.
The long nonlinear and distributed mixed-clock costs remain unmeasured.

The ranges are cumulative engineering estimates. They assume the first
month goes into integrating and measuring the local clocks and distributed
step, with the following one or two months spent on force convergence,
the shared gravity source, expansion and smaller comparisons. The
remaining months allow for local mesh storage, communication, restart,
verification, production-scale tuning and reruns. A failed physics gate
can extend any window. Smaller exploratory tests can run before a result
is suitable for science.

### Memory and wall time

On 12 December Slurm reported 48 cores and 360,000 MB on each of
`nnew001` and `nnew002`. My planning budget is **500 GiB combined**
after reserving headroom. It requires a partitioned solver with balanced
per-rank storage. A single-process calculation cannot pool that memory.
The current [product](../crates/moving-mesh/src/three_d/oracle/product.rs)
and [indexed](../crates/moving-mesh/src/three_d/oracle/indexed.rs)
geometry paths both cap the large-budget build at 64³ generators.

[Newton job 1672](../tests/reference/m2_c03_recovery/bdeda42e1f/newton-rigid64.json.gz)
reported a peak child-process RSS of 9,553,664 KiB, or 36.44 KiB per
cell. This uses the [Linux driver measurement](../benchmarks/m2/c03/recovery/run_case.py)
because Slurm accounting was unavailable. The 32-core 64³ rigid vortex
took 15,831 s for 6,145 accepted steps including segment restarts.
It contains neither particle gravity nor general mesh deformation.
No wall-time forecast for a full cosmological evolution follows from
this measurement.

![Gas memory sensitivity under constant per-cell storage, with only 64 cubed measured](images/m4_pilots_20261212/cosmology-memory.png)

Holding storage per gas cell constant gives 72.9 GiB at 128³,
583.1 GiB at 256³ and 4.56 TiB at 512³. The two-node budget allows at
most 31.25 KiB per gas cell **including** its share of dark matter,
force grids, halos and deferred updates at 256³, and 3.91 KiB at 512³.
Use measured total memory across ranks, peak per node, late-time steps
per hour, active fractions, pair kicks, exchanged bytes and checkpoint
I/O at 64³ and 128³ to revise this estimate. Solve the memory and
distribution problem before raising a generator limit. [Reproduce the
capacity figure](../benchmarks/cosmology/project_memory.py) from the
repository root with

```sh
python3 benchmarks/cosmology/project_memory.py memory.png --budget-gib 500
```
