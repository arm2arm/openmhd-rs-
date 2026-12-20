# Hybrid parallel validation

## Restart with individual clocks

In the [17 December comparison](../benchmarks/m3/restart/README.md),
the 8³ Lloyd shear resumed with 128 pending cells. On 96 ranks,
the median time spent restoring the state fell from 104.81 to
6.28 s. Including the remaining 14 updates, launch and output,
the median fell from 125.46 to 26.09 s. Moving back to eight ranks
with two workers per rank also improved both medians. All 12 timed
runs reproduced the serial diagnostics and final bytes. Distributed
replay increased received bytes. This is a restart comparison on a
small mesh. Scaling of the replicated accepted state remains open.

The [parent reconstruction comparison](../benchmarks/m3/restart/geometry/README.md)
keeps the collective reader for both runs. Sharing cell clips and
face solves reduced the 96-rank median time to rebuild the parent
from 2.328 to 1.187 s. The median time to resume and finish fell
from 25.813 to 24.628 s on 96 ranks and from 37.609 to 36.309 s
on eight. All six pairs reproduced the serial results. The 96-rank
run received 5.7% more data and used 0.6 MiB more peak memory per
rank. The geometry catalogue and static fits remain replicated.

The [face metric comparison](../benchmarks/m3/operator-faces/README.md)
keeps the distributed parent and changes how the operators read
the accepted mesh. On the 8³ trial each drift and reopening saved
422,344 bytes of duplicate face data per rank. Median time fell
from 36.357 to 36.258 s on eight ranks and rose from 24.455 to
24.503 s on 96 ranks. Both layouts reproduced the serial checkpoints,
with identical median traffic between modes. The median share of
face metrics read per rank was 90.4% on eight ranks and 38.6% on
96 ranks. The first-ring fit and the gas reconstruction still
use overlapping neighbourhoods.

## Magnetic reconstruction in irregular Lloyd windows

The [MPICH study](../benchmarks/m3/owner-slopes/README.md) compares
two paths in one build on REANA. At 8³ on eight ranks, limiting
the vector potential on the owner reduced the drift fits from
49,714 to 27,902. Three velocity refreshes reused 5,979 static
fits. Grouping the velocity-dependent work reduced sample
preparations by 75.4%. Total received data increased from
294.524 to 296.234 MiB across the eight ranks. Across four REANA pairs per layout, median advance time fell 25.0% on eight ranks and rose 3.4% on four ranks with two workers each. The order dependence prevents a general speedup claim.

Both layouts and the 4³ control reproduced the serial tick
histories and final bytes. Four ranks rejected damaged or missing
slopes, rolled back and retried. The experiment leaves distributed
accepted geometry, the full static restart, common-clock work and
inter-node scaling open.

## Filtering possible contacts during a moving window

The [exact swept-distance comparison](../benchmarks/m3/swept-cover/README.md)
keeps the existing proof ownership and uses a tighter periodic radius
before constructing the kinetic planes. Across three 8³ reopenings the tighter search reduced candidate visits from 158,382 to 52,860. Median proof time fell 52.9% at four ranks and 44.2% at eight ranks on REANA.
All six mixed-clock continuations matched the accepted serial files.
Median advance time fell 16.7% at four ranks and rose 86.0% at eight. On eight ranks the second run won every pair regardless of mode. The measurements do not establish an overall speedup.

## Building the path index from local trajectories

The [MPI comparison](../benchmarks/m3/trajectory-halo/README.md) starts the search
from owner-held positions and velocities. At 32³ on eight ranks the largest search index held 10,400 of 32,768 trajectories (31.74%).
Five spatial checks matched the complete search on every owned cell.
Both mixed-clock layouts at 8³ and the 4³ control reproduced the
serial trajectory and checkpoint after the two-rank restart.
The optional path adds setup traffic. The fluid solver still
retains a complete parent mesh. These measurements cover the
temporary search index only.

## Certifying timestep ceilings and reusing face assignments

The [two REANA comparisons](../benchmarks/m3/clock-caps/README.md)
started with 4³ and 8³ Lloyd checkpoints at tick 2. At 8³ on eight
ranks the timestep ceilings dominated all three reopenings. Agreement
on the current window and a two-word reduction replaced 104,832
bytes of incoming limit packets. Across the continuation, total recorded
receives fell from 297.5513 to 297.4473 MiB (0.035%). The counters
exclude protocol overhead and some collectives. One veto restored the exchange
in separate two- and four-rank controls. An invalid vote rejected the
step collectively and preserved the accepted checkpoint.

On 14 drifts the magnetic reconstruction reused 56,854 assignments
from the moment exchange at 8³ on eight ranks. The busiest rank kept
at most 508 assigned faces per drift. Each drift still computes
the global Peano–Hilbert cut once for the moment exchange. Reopenings
recompute it. Neither the work counts nor the packet census establish
a speedup. The [60-run timing comparison](paper/AI_NATIVE_METHODS_DRAFT.md#53-separating-magnetic-reconstruction-from-the-neighbour-search)
covers earlier versions of the magnetic reconstruction and trajectory search.

## What changed when we balanced the timing order?

The original four REANA pairs per layout showed a large order effect.
In a separate experiment every permutation of the three variants
ran once at each layout. Each mode occupied each position twice.
The median of the six paired changes for owner slopes alone was
−1.9% at 4 × 2 and +2.1% at 8 × 1. Adding the tighter search to
owner slopes reduced time by 45.1% and 47.5% respectively.
The trajectory halo was a separate two-mode comparison with a
median paired change of −1.0% and +0.9%. Each comparison used
one allocation per layout. See [the six rounds](paper/paired-times.svg)
for their spread.

## Indexing the motion rates a rank needs

In [six mixed-clock restarts](../benchmarks/m3/motion-indices/README.md)
the ranks retained the same motion rows and used the same flux producers
as the preceding build. The largest heap payload for lookup arrays at
8³ and eight ranks fell from 18,292 to 1,272 bytes over the 14 updates.
Each index can use at most four bytes per stored row. A complete
range has implicit indices. Both timestep settings produced the same
size maxima and the same final bytes as serial. The measurement
excludes geometry, rates, temporary arrays and allocation overhead.

## Moving face delivery and magnetic sample requests

[Moving face routes](../benchmarks/m3/peer-faces/README.md) assign each flux to a single producer and keep only local jobs and deliveries. The 8³ eight-rank case used at most 19,488 bytes per rank for the lists, including spare capacity. The old owner array and per-face headers alone required 129,952 bytes. On one worker, grouping magnetic requests with 96 synthetic receiver labels reduced median paired planning time by 84.62%. These measurements do not establish an end-to-end speedup. Global face scans, gas receiver lists and the full accepted mesh still consume resources on each rank.

The [8³ mixed-clock comparison](../benchmarks/m3/incident-clocks/README.md) reduced each of the two posting passes on eight ranks from 4,061 to at most 1,042 visits per rank and tick. The magnetic delivery lists peaked at 14,208 bytes per rank against a previous minimum of 16,384. The four-rank migration check rejected a one-tick error and preserved the pending checkpoint. The magnetic transfer rejected a change of row identity even with equal counts. The two comparisons retain the full schedule at setup and the gas receiver graph.

## Moving MHD on two nodes

In the [14 December Slurm campaign](../benchmarks/m4/moving-bins/owners/scaling/README.md),
all 36 MPI trials reproduced their serial wave reference, including
the ordered divergence diagnostics and final checkpoint. At 16³,
four ranks with eight workers took 12.36 s to advance versus 50.51 s
in serial. At fixed cells per core, weak efficiency was 14.5–36.2%.
The replicated mesh and rollback parent remain scaling limits.
The [time-zero study](../benchmarks/m4/moving-bins/owners/scaling/initial/README.md)
also found larger local divergence on 16³ than 8³ before any MPI
evolution. The measurement supports cross-layout reproducibility.
A physical convergence test needs longer runs and more resolutions.

![Measured strong scaling, rank layouts and weak scaling](../benchmarks/m4/moving-bins/owners/scaling/scaling.png)

The [15 December path proof experiment](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_PROOFS.md)
reduced traffic for that check by 92.82% and total traffic by 0.27% on
the 64-cell fixture. All serial comparisons and restart passed. The
full catalogue remains on each rank.

The [rank-local Lloyd experiment](../benchmarks/m4/moving-bins/owners/scaling/compact/LOCAL.md)
kept 16 of 64 prediction cells on each rank and reduced the largest
per-rank sum of resident face entries by 61.6%. Total traffic increased
1.96%. Both trajectories and the pending restart matched serial. The
temporary tessellation can now use exact peer certificates, with global
sites and moment summaries.

The [two-node geometry comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/SCALING.md)
matched the cell-centroid digest and face counts on every repeat at 8³
and 16³. At 16³ on eight ranks the median maximum-rank time fell from
5.612 to 3.816 s and maximum process memory from 208.0 to 175.6 MiB.
Four ranks measured 3.736 s. Single-rank runs were slower and used
more memory. These timings isolate one Lloyd rebuild. Full-solver
scaling with distributed accepted geometry remains open.

The [scheduling comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/PREFETCH.md)
found an imbalance within each collective even though all eight
ranks owned the same number of cells. Preparing up to 512 clips
per rank ahead of the ordered exchange reduced the paired median
from 6.582 to 3.330 s at 16³ with eight ranks. The other seven
layouts showed no gain. This option is confined to the geometry
example. The solver's exchange order and defaults are unchanged.

The [periodic site search](../benchmarks/m4/moving-bins/owners/scaling/compact/SITE_COVER.md)
starts with only the local generator coordinates and a global directory
of permanent IDs and owners. On eight ranks the irregular 16³ fixture
retained at most 42.19% of the coordinates per rank and the regular
64³ fixture retained at most 17.80%. On 8³ every site was needed by
the conservative search. The reference builder confirmed coverage of
all required vertex contacts. The solver still builds its existing
catalogue. The next comparison needs to clip the local cells directly
from these candidates.

The [owner-local geometry builder](../benchmarks/m4/moving-bins/owners/scaling/compact/SUPPORTED.md)
retains all vertex supports on each incident rank. Every owned cell and
incident face matched the complete supported geometry on 12 layouts,
including regular and irregular 16³ inputs. At 16³ on eight ranks the
irregular build reduced received bytes from 42,894,656 to 12,166,496.
On the eight-cell irregular input they increased by 17.32%. The builder
still requires the full site list, a replicated search structure and
ordered checks. Its measurements cover geometry construction alone.

The [sparse endpoint velocity comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/MOTION.md)
matched the reference for normal speeds, gradients, volume and moment
fluxes, volume rates and centroid velocities on all 12 layouts. The
largest total volume derivative was below 4.554e−18 in code units.

The [finite-time comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/SWEEPS.md)
matched the reference in 15 layouts including two-node runs through
32 ranks. On irregular 16³, 38,626 canonical keys spanned the two
endpoints, with 5,882 new and 6,450 disappearing faces. The maximum
relative Heun volume defect was 2.352e−15 or less. All producer
corrections matched the reference bits and all cell increments agreed.
This operator has a distributed graph solve and one writer per face.
The [individual timestep comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/DYADIC.md)
now uses the ledger on fixed-incidence windows. Both the [incident
supports](../benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_SUPPORT.md) and [magnetic
moments](../benchmarks/m4/moving-bins/owners/scaling/compact/MOMENTS.md) reproduced the
pending checkpoint across rank counts. The magnetic cut still
requires off-rank transpose columns. The irregular case needed
every surface moment. A second [comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_COLUMNS.md)
sends the raw projection coefficients from row to column owners instead.
It removes all transpose-only moments on mixed steps. The largest
mixed-tick payload fell by 41.65% on gas and 54.95% on the wave.
Counted receive traffic grew by 10.59% and 4.20% respectively. Both
pending and final files reproduced the control. Common closes keep
all moments. Transient contacts in a coupled distributed window and
the full replicated geometry remain separate work.

The [integrated Lloyd predictor](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_LLOYD.md)
uses the [restricted clipping search](../benchmarks/m4/moving-bins/owners/scaling/compact/NARROW_SITES.md)
on the gas trajectory. Each owner computes its own drifts and velocity
corrections. With four ranks on two nodes it matched the 16 serial ticks
and the pending restart. Eight coordinate searches and four velocity
publications increased counted traffic by 181,152 bytes on 64 cells.
The accepted geometry, parent state and final velocity map remain global.

The [ordered mean](../benchmarks/m4/moving-bins/owners/scaling/compact/FIELD_MEAN.md)
matched the serial trajectories on 17 REANA cases. At 16³ on eight
ranks, the largest field set fell by 36.4%. The application counter
omits agreement digests. Including them gives an estimated increase
of 242,816 received bytes across all ranks. The 12 two-node MPI runs
matched the serial checkpoint. Paired advance times changed by less
than 0.81% in either direction and peak process memory by less than
0.33%. This configuration gathers mixed-tick gas totals on one rank.

The [ordered gas reduction](../benchmarks/m4/moving-bins/owners/scaling/compact/GAS_FOLD.md)
split those totals and the auxiliary grid deposition into two ordered
passes. The 16³ eight-rank wave needed at most 512 reduction rows per
rank. All 17 REANA cases and all 12 MPI comparisons on two nodes matched
their own serial histories. The restart retained 32 pending cells.
On eight ranks the estimated total payload fell by 102,996 bytes
at 16³ and rose by 316,332 bytes at 8³. The timing pairs show no
repeatable speedup. Both median peak memory changes were below 0.02%.
The accepted geometry and synchronized state remain replicated.

The [owner-local rollback trial](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_ROLLBACK.md)
kept 768 of 4,096 backup rows on the busiest of eight ranks.
Each of 12 two-node runs reproduced the serial wave trajectory.
Median peak process memory fell by 1.04% on four ranks and 0.67%
on eight ranks. Slowest-rank time rose by 0.60–0.84% across the
six pairs. Writing every tick cost 7,449,696 extra application bytes
at eight ranks. Full images still appear during opening and recovery.

The [mixed-window input comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/WINDOW_INPUTS.md)
released redundant opening state, rate and closure arrays after
transferring their samples. With the same local rollback path, all
17 REANA cases and 12 paired MPI runs agreed in physics, work and
traffic. Median peak memory fell 1.04% on four ranks and 0.91% on
eight. Wall time rose 0.88% and 1.37% respectively. The opening
mesh epoch, accepted geometry and synchronized state remain global.

After the [first drift](../benchmarks/m4/moving-bins/owners/scaling/compact/OPENING_SUPPORT.md), the trial releases obsolete
operators while keeping the original mesh support, stencils,
cutoff rule and velocities. All 17 REANA cases and 12 two-node
MPI runs matched their controls. With local rollback on 16³ the
median peak memory fell 12.29% on four ranks and 12.64% on eight.
Wall time increased 1.57% and 3.21%.

[Ordered stencil identities](../benchmarks/m4/moving-bins/owners/scaling/compact/STENCIL_KEYS.md) replace stored opening
coefficients during drift. In the 16³ wave all 12 MPI trajectories
agreed with their native serial runs. Work and application traffic
matched. The median peak process memory fell 4.98% with four ranks
and 7.43% with eight. All three eight-rank pairs ran faster. One
four-rank pair ran slower.

The [initial generator path](../benchmarks/m4/moving-bins/owners/scaling/compact/WINDOW_GEOMETRY.md) replaces the full opening
tessellation after the first drift with local rollback. At 16³,
median peak process memory rose 0.38% on four ranks and fell 1.69%
on eight. At 4³, moving prior vertex records during a rejected
attempt and four committed changes added 438,120 bytes on three
ranks and 1,635,960 on eight. All native endpoints matched serial.
The active geometry and synchronized state remain global.

## Geometry between mixed ticks

[Retained sweeps](../benchmarks/m4/moving-bins/owners/scaling/compact/RETAINED_SWEEPS.md) replace the previous mesh and operators
with owned volumes and incident face measurements after mixed ticks.
All 12 two-node comparisons at 16³ reproduced the serial histories.
Median wall time fell 0.88% at four ranks and 2.58% at eight. The
median peak changed by less than 0.4% with owner-local rollback.
The irregular 4³ migration probe required extra bytes. Each drift
still constructs a full geometry.

## Local cell and face motion on mixed clocks

The [motion comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/MIXED_MOTION.md) restricts
the cell integrals to owners and imports the rows needed by the
magnetic derivative. The 16³ wave required 49,152 cell integrations
across ranks and 12 mixed ticks. The four-rank run received 2,664,960
additional bytes and took 2.21% longer. The eight-rank run received
4,469,760 additional bytes and took 0.71% less time. Both layouts
used eight CPUs over two nodes. All six pairs reproduced the serial
results. The accepted mesh and the synchronized parent still need
distributed storage and repeated scaling measurements.

## Search for accepted generator positions

[Distributed endpoint search](../benchmarks/m4/moving-bins/owners/scaling/compact/DRIFT_SITES.md)
uses the regularization predictor's site directory to clip irregular
moving cells. At 16³, every rank held 1,728 indexed generators and
the complete ordered output of 4,096 cells and 32,746 faces. The
number of sites in the search index fell 57.8% while total received
bytes increased 1.58%. These are single geometry comparisons. The
17 coupled controls include a small irregular trajectory and larger
Cartesian waves. Strong and weak scaling of a distributed accepted
mesh remain open.

## Polygon motion at a common timestep

[Synchronized polygon motion](../benchmarks/m4/moving-bins/owners/scaling/compact/SYNCHRONIZED_POLYGONS.md) restricts shape derivatives
to the incident faces of each rank's magnetic rows. The largest
count fell from 12,288 to 2,560 at 16³ on eight ranks. All 17 REANA
cases matched their previous histories and checkpoint payloads.
The accepted geometry, scalar rates and synchronized state still
span the domain.

## Pairing irregular endpoints on mixed ticks

[Paired moving endpoints](../benchmarks/m4/moving-bins/owners/scaling/compact/PAIRED_ENDPOINTS.md) restrict
exact clipping and polygon matching to owners and incident peers.
At 16³ the busiest rank reconstructed 977 cells. Ordered publication
still materializes 4,096 measured cell records and 32,746 faces
per rank. On the smaller 4³ gas run this path matched all 16 ticks
and the native physical payload. Compared with the previous solver,
received bytes increased by 53.2% and elapsed time by 1.4% in one
pair on a single node. Both the synchronized parent and the shared
metric catalogue still limit scaling.

## Local polygons on irregular mixed ticks

[Incident polygons](../benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_VERTICES.md) retain the full vertex and triangle arrays
only on ranks owning an incident cell. In two-node comparisons with
paired endpoints the peak on the 16³ mesh was 4,955 complete polygons
of 32,746 faces. Received traffic fell from 119.85 to 56.25 MB, still
above the 42.90 MB complete-coordinate comparison. The irregular 4³
gas evolution reproduced all 16 ticks and the native payload on
identical cores. Its traffic dropped by 19.0% with little change in
elapsed time. Every rank still receives the scalar and tensor metrics.

## Face moments for flux owners

[Routing face tensors](../benchmarks/m4/moving-bins/owners/scaling/compact/FLUX_MOMENTS.md) reduced the busiest rank's
tensor count to 8,440 of 32,746 on one 16³ drift. In that two-node
test, measured traffic fell from 56.25 to 46.61 MB against incident
polygons, still above the 42.90 MB complete-coordinate comparison.
All 16 ticks of the 4³ gas trajectory and the comparable native
payload matched. Gas traffic fell another 4.5%. The single timing
pair and peak resident memory showed little change. Surface and cell
records are still replicated, including at the synchronization point.

## First-ring storage on mixed clocks

[Reconstructing periodic stencils](../benchmarks/m4/moving-bins/owners/scaling/compact/FIRST_RING_KEYS.md) reduced the combined
sample ordinal, image and direct-index arrays from 3,712,576 to 714,736 bytes
on eight ranks at the first synchronization of the irregular 8³
gas shear. Both versions received 297,277,980 application bytes.
On four ranks with two workers each, median REANA wall times were
185.71 and 172.87 s. Each version was faster in three of six pairs.

On Slurm all 16 serial checkpoints matched eight ranks on one
and two nodes as well as 96 ranks on two nodes. The two builds
on REANA and Slurm reproduced the previously recorded differences.
The 512-cell test checks correctness. Scaling and peak memory
require larger cases.

## Continuous checks for fixed vertex supports

[Integer bounds on moving slack](../benchmarks/m4/moving-bins/owners/scaling/compact/KINETIC_SLACK.md) let the owner prove that
a plane stays clear of a vertex throughout a timestep. A plane
that could touch the vertex still takes the full polynomial path.
On the 8³ test with four MPI ranks and two Rayon workers each,
median proof time changed from 134.44 to 39.67 s and median wall time
from 198.79 to 64.41 s. Of six paired trials, 6 had a shorter proof
and 5 had a shorter wall time. This comparison covers a single
REANA allocation per pair. It leaves the global site catalogue,
motion inputs and scaling across nodes open.

## Selecting operator rows before fitting

[Sparse setup](../benchmarks/m4/moving-bins/owners/scaling/compact/SPARSE_SETUP.md)
allocates rows for local cells, their neighbours and the endpoints
of assigned fluxes. Wider fit rings use temporary rows checked
against the current surface metrics. At the first synchronized
step on 8³ with eight ranks, the setup lists and check counts
occupied 527,168 bytes, down from 1,474,560. All five pairs
matched the serial histories with unchanged application traffic.
The reduction measures these arrays at assembly. The timings
do not establish a speedup.

## Operator storage after fitting

[Transport adjacency](../benchmarks/m4/moving-bins/owners/scaling/compact/TRANSPORT_ADJACENCY.md)
released the temporary rings after assembling the quadratic fits
and the transpose on each rank. On the 8³ case with eight ranks
the allocated operator list storage fell from 1,474,560 to
510,784 bytes at the first synchronized step. The retained
lists matched on reopening. The five 16-tick pairs received the
same application bytes and matched the serial checkpoints. This
earlier option built all rows before releasing temporary ones.

## Retaining cell incidences on their owners

[Owner incidence storage](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_INCIDENCES.md)
reduced the allocated list entries at the first 8³ close on eight
ranks from 92,160 to 11,520. Each rank still stores
all scalar surface metrics and a second adjacency for operator
stencils. Application receives rose by 917,504 bytes
(0.31%) over 16 ticks. The five paired histories, pending restart,
rollback and independent periodic motion checks passed on REANA.
Use matched nodes for any wall-time or process-memory claim.

## Publishing the geometry of each drift

[Grouping measurements by MPI owner](../benchmarks/m4/moving-bins/owners/scaling/compact/RANK_DRIFT_METRICS.md) cut the received metric payload
by 40.71% on 8³ with eight ranks. Including message framing, the
16-tick trajectory received 17,702,608 fewer application bytes (5.64%).
All five pairs and a restart with 32 pending cells matched serial.
Separate 16³ geometry controls covered eight tiles. The next comparison
needs to measure geometry retained on each rank and the cost of the
synchronized state across multiple nodes.

## Computing the synchronized curl on its owners

[Synchronized face covariance routing](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_TENSORS.md)
kept 7,663 of 32,488 geometry tensors at each 8³ close on eight ranks.
Of those copies, 5,732 served the incident owners and 1,931 went to separate flux
producers. This saved 5,122,720 received bytes over 16 ticks. The five
paired MPICH runs, rollback checks and pending restart matched serial.
Control for rank placement before interpreting timing or memory changes.

[Five paired runs and a restart](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_CURL.md)
verified every tick and native checkpoint on REANA. At 8³ on eight ranks,
the synchronized curl stored 82.4% fewer face moments and built 13.3%
fewer quadratic fits. Received bytes rose by 3.13% over 16 ticks. On that
layout the new route took 171.449 s, up from 145.328 s in a single pair.
Repeat both runs on matched placements before drawing conclusions about
runtime. The geometry catalogue, cell motion and synchronized restart data
still have global dependencies.

## Sending magnetic samples to the ranks that use them

[Separate A and φ exchanges](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_INPUTS.md) matched the serial
checkpoint digest at every tick on three to eight MPI ranks. On 8³
with eight ranks each closure still needed 4,096 vector samples across
the ranks, alongside 3,756 scalar samples. The ranks computed 3,512
vector gradients and 512 scalar gradients. Measured receives fell by
216,384 bytes (0.070%) over 16 ticks. Window starts and intermediate
advances accounted for 84.4% of received bytes. Separate the costs
of geometry, projection and halo exchange in those phases. The geometry
catalogue and physical curl fits remain replicated. Measure peak memory
and elapsed time with matched placement across nodes.

## Computing synchronized magnetic fields on the cell owners

[Five MPICH comparisons](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_FIELD.md) reproduced the serial
history and restart files with three to eight MPI ranks. At 8³ with
eight ranks, the ranks together computed and kept 512 field rows
instead of 4,096. Temporary delivery still needed 3,495 rows across the
ranks at each close. The next opening needed 3,379. Total application
receives rose by 0.163%. Check timing and memory across nodes before
selecting this option for larger runs.

## Distributing the synchronized projection

[Five paired runs](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_MATRIX.md) matched all 16 ticks and the serial checkpoint
with 3, 4 and 8 ranks at 4³ and 4 and 8 ranks at 8³. The four-rank runs
retained one quarter of the forward and transpose entries across the
team. The eight-rank runs retained one eighth. The diagonal check added
33 measured receive bytes per remote peer per close. The prediction
report initially rejected the narrower site lists at 8³. Two reruns
verified the original solver results. Whole-process memory, elapsed time
and scaling across nodes still need matched measurements.

## Closing gas on the cell owners

[Four-rank gas comparisons](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_GAS_CLOSE.md) matched all 12 pairs across one
and two nodes. In each mixed close, each producer encoded its native
records once. The temporary gas union covered every cell at 4³ and
95.56% of the possible rank and cell combinations at 8³. Summed
receive counters increased by 84,816 and 150,448 bytes respectively
over 16 ticks. The geometry catalogue and magnetic field remain
replicated and the writer assembles the full rate and flux vectors.
The timings do not establish inter-node scaling.

## Magnetic rates on the restart writer

[The synchronized rate comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/WRITER_RATES.md) kept the full rate vectors
on one of four ranks. The other ranks used their local timestep bounds.
The four-rank run received 141,008 fewer bytes at 4³ and 1,214,416
fewer bytes at 8³ over 16 ticks. All 12 pairs across one and two nodes
matched their native checkpoints. The shared geometry, synchronized
gas state and single-writer assembly still limit scaling.

## Reusing static projection columns

[The compact comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/COMPACT_COLUMNS.md) reuses the accepted
matrix at mixed reopenings and omits repeated column keys on drift.
On the four-rank 4³ trajectory, received bytes fell from 19,665,516
to 18,737,580. This remains 1.37% above the owner-parent measurement.
All eight pairs matched the earlier physical checkpoint. Median time
on two nodes was 12.38 s with either route. The single-node median
increased 2.63%. At 8³ the compact path reduced measured receives by
12.11% to 163,058,572 bytes. Each placement repeated both run orders
and matched the earlier native state. The accepted state and geometry
still require global work.

## Reopening on the closing ranks

[The mixed opening comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/STENCIL_OPEN.md) uses local accepted
rows, gas and potential subscriptions, owner rates and one shared clock
bound per cell. All 17 REANA cases matched the earlier MPICH run. The
irregular Slurm checkpoints matched across one and two nodes at each
size. Total measured receives rose 6.39% at 4³ and 12.06% at 8³.
The 4³ comparison between installations retained the same 310 byte
differences as the earlier build. Keep the path optional.

## Accepted gas between Lloyd windows

[The owner storage comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_PARENT.md) keeps each accepted cell
on its closing rank, even when active ownership changes. The 4³
trajectory kept 64 records across four ranks. Reopening and explicit
checkpoints added 82,532 bytes relative to plane replay. Times on one
and two nodes differed by less than 1% between the two paths.
The path still needs transient global state and common face metrics.

## Deriving periodic face planes at the receiver

[Plane replay](../benchmarks/m4/moving-bins/owners/scaling/compact/PLANE_REPLAY.md) saves six binary64 words per remote face. The 4³
trajectory saved 1,237,248 bytes on planes and 94,420 bytes on
synchronized reviews. All 17 histories and all four native checkpoint
payloads matched. Four paired times per placement gave medians of
12.493 and 12.437 seconds on one node and 12.239 and 12.256 on two
nodes. The 6.75% communication reduction gives no clear runtime gain.
The synchronized cells, global face measurements and projection
remain replicated.

## Exact polygon ownership at the common clock

[Keeping incident polygons through the close](../benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_CLOSE.md) lowered the number
of exact copies on four ranks from 2,148 to 809. Peak memory changed little. All 537 face measurements and
the synchronized cells are still replicated. The 4³ gas run received
19,733,480 application bytes, up from 18,168,340 with the same flux
collector. Of the extra 1,565,140 bytes, 1,276,156 arrived on closes
and 288,984 arrived on subsequent openings. The medians of four
paired runs were 12.159 and 12.210 seconds on one node and 12.198
and 12.196 seconds on two nodes. All native checkpoints matched.
These measurements give no evidence of a speedup.

## Flux ownership when a Lloyd window closes

[One writer verifies the final fluxes](../benchmarks/m4/moving-bins/owners/scaling/compact/LLOYD_CLOSE.md)
on the optional irregular 4³ gas path. Over four synchronized
windows, measured application bytes fell from 18,514,408 to
18,168,340. The four-pair medians were 12.004 and 12.066 seconds
on one node, and 12.314 and 12.399 seconds on two nodes.
All eight pairs produced identical native files. Damage to one
recipient caused all four ranks to reject and restore the accepted
state in six tests. Rank zero still assembles the full ordered
witness, and every rank still stores the synchronized cells.

## Ordered cell checks on two nodes

[Checking cell summaries on one rank per group](../benchmarks/m4/moving-bins/owners/scaling/compact/CLIP_REVIEW.md)
reduced aggregate received bytes from 46.61 to 40.91 MB for one 16³
irregular drift. Complete-coordinate clipping used 42.90 MB and still
transferred fewer bytes at 4³ and 8³. In the 4³ gas experiment the new
exchange reduced traffic by 1.5%. The median of four two-node timings
rose from 12.008 to 12.044 seconds. The 17 MPICH comparisons and
the two-node gas check reproduced their reference payloads.

## Parallel work to complete M3

M3 has one open roadmap item covering several code paths. The current
solver distributes cell clipping, shared-face work and many field
operations. On the [irregular Lloyd fixture](../benchmarks/m4/moving-bins/owners/geometry/README.md)
the owner-incidence path keeps each full cell fan on its owner.
The sparse setup option builds only the required operator rows.
All ranks still reconstruct the ordered surface metrics and store
the periodic stencil identities. Setup storage grows with the
global count even at constant cells per rank.

| Work that can proceed alongside M2 | Remaining dependency | Evidence needed |
| --- | --- | --- |
| Measure the separate costs of site discovery, geometry reconstruction, ordered sums, synchronized state and rollback | Existing irregular and switching-wave fixtures | Record resident cells, support records, halo sizes, peak bytes, bytes received and time per phase for each rank. Separate setup, advance and output. |
| Use [distributed site discovery](../benchmarks/m4/moving-bins/owners/scaling/compact/PAIRED_SITES.md) in the accepted moving step. Build the next operator rows from owned cells, incident faces and stencil neighbours | Bound the search before dropping any site. Include periodic images, touching bisectors, zero-area contacts and vertex supports. | Compare every owned cell, orientation, paired face, moment and stencil with the complete [geometry oracle](../crates/moving-mesh/src/three_d/oracle/certified.rs). Test incomplete, stale and misrouted records. |
| Keep the synchronized parent and operators on their owners through window closure | [Local rollback](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_ROLLBACK.md) already stores the backup on the opening owners. Rebuild subscriptions for the next accepted cut. Preserve stable IDs, winding, pending registers, timestep bins and magnetic rows. | Reject a corrupt packet collectively before commit, recover the original parent and compare the retry with serial. Exercise an idle rank and migration. |
| Reduce remaining global gathers | The [owner predictor](../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/predict/synchronized.rs) restricts the gas during irregular closes. Common steps, generator velocities and native state recovery still require global data. The [single-writer route](../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/output.rs) already isolates native output. | Reproduce ordered totals, face exchanges, gauge and divergence, including restart on a different partition. Keep checkpoint output separate from the timed evolution. |
| Repeat matched strong and weak scaling across nodes | One integrated executable with the preceding changes | Compare serial, MPI and hybrid layouts on the same fixtures, then increase problem size at fixed cells per worker. Report max-rank memory and repeated timings alongside scientific agreement. |

M2 can continue its physical convergence runs on fixed source revisions
during this work. M4 can test refinement and gravity against the current
small serial references. Incorporate changes to the geometry or the
synchronization contract only after rerunning the corresponding serial
and distributed cases from the same source. Keep M3 open while any
rank still needs the full geometry or synchronized state to advance.

## Earlier single-node validation

The November 28 extension measures the same 21 families through eight MPI ranks and 16 Rayon threads, including larger meshes, waves and gravity inputs. [Single-node measurements](M3_SINGLE_NODE_EXTENSION.md).

The parallel solver reproduced the serial scientific output byte for byte in 21 problem families on REANA. The comparisons covered one, two and four MPI ranks, with one to four Rayon threads per rank. Both a vector-potential Alfvén wave and a collisionless gravity evolution also reproduced their uninterrupted endpoints after restarting a two-rank checkpoint on four ranks. [Registered inputs and layouts](../reana/m3/mpi_matrix.py) · [MPI and Rayon implementation](PARALLEL_HPC.md).

![Measured Rayon speedups and equal-CPU MPI configurations on REANA](images/m3_parallel/scaling.png)

Both panels show elapsed time for a complete executable invocation, including output and, for hybrid runs, MPI launch. Each point or bar represents a separate workflow. The left panel uses three repetitions per layout. In the right panel gravity and the regular mesh use three repetitions, while the wave and jittered mesh use one. Timings describe the shared Linux worker available to REANA. [Original REANA figure workflow and input hashes](images/m3_parallel/provenance.json) · [Rendering source](../reana/m3/plot_scaling.py) · [Original measurements](../tests/reference/m3_parallel/hybrid-measurements.json).

## Coverage and reproducibility

| Numerical path | Compared output |
| --- | --- |
| Rigid and jittered 3D Voronoi meshes, a face flip, periodic self-neighbours and Lloyd motion | Every exported vertex, volume, face orientation and incident owner at each epoch |
| Euler and Heun swept volumes on both jittered and flipping meshes | Signed face volumes and per-cell uniform transport against the measured volume change |
| 3D finite-volume operators | Shared-face curl and transpose, Gram diagonal, moving curl and transpose, and conservative ALE HLLD face flux |
| Point-sampled 3D magnetic operators | Linear, quadratic and curvature-corrected fields, four divergence diagnostics per field, and the forward, adjoint and Gram operators for the static point curl and its smooth-motion derivative |
| 2.5D ideal MHD | Full state and checkpoints for an Alfvén wave, boosted field loop, Brio–Wu and Orszag–Tang, plus an Alfvén wave on a prescribed deforming mesh |
| Planar evolution | Gas finite volume, constrained transport with and without admissibility limiting, passive-potential evolution and prescribed scalar advection |
| Collisionless KDK gravity | Particle endpoint, conserved quantities, full checkpoint and restart across a rank-layout change |

The largest absolute sum of the periodic 3D mass, momentum and energy rates was 5.82e-17 in code units. The normalized moving-curl adjoint residual was 4.34e-19. The largest relative error in transporting a uniform state through swept faces was 3.58e-16, and the largest constrained-transport divergence in the two planar runs was 1.05e-14. [Per-case diagnostics](../tests/reference/m3_parallel/hybrid-measurements.json).

The separately built point-sampled extension `e4034c9f2d51` passed seven layouts, including reversed input order. All twenty earlier problem families also ran on two ranks with that executable. Fifteen reproduced every scientific file byte for byte. In five 2.5D MHD families, the complete saved state and all CSV files matched. The original whole-file comparison stopped on the Alfvén checkpoint because each checkpoint embeds its executable SHA-256 and seals that identity together with the state. Ten separate REANA comparisons verified both executables and the saved state, and tested rejection of changed state, source, executable, checksum and length. The largest normalized periodic divergence budget across the nine point-field face diagnostics was 7.91e-17. The static and moving point-curl adjoint residuals were 1.73e-18 and 0.00e+00. [Checkpoint comparison](../reana/m3/checkpoint_identity.py) · [Original workflow pairs](../tests/reference/m3_parallel/summary.json).

The workspace build discovered **510 ordinary Rust tests**. Each passed in its own REANA workflow. An additional example-only build discovered 9 tests in scientific example executables. Those also passed individually. The default catalog also marked 10 release-scale mesh tests as ignored. We selected each explicitly on the same compiled executable. All ten passed, including the 512-cell periodic mesh through multiple box crossings. Separate kernel controls exercised stable ownership, input order, geometry and gravity across 1, 2, 4, 8 and 16 threads. The MPI and workspace builds passed formatting, strict Clippy and release compilation. [Workspace inventory and build identities](../tests/reference/m3_parallel/summary.json) · [Earlier preflight diagnostics](../tests/reference/m3_parallel/build-history.json).

## Rayon strong scaling

Elapsed seconds below are medians of three runs. The direct-gravity cases used two equal-mass populations and the same ordered pair accumulation at every thread count. [Timings, exact arguments, CPU time and resident memory](../tests/reference/m3_parallel/rayon-measurements.json).

| Threads | 64-cell Voronoi mesh | 256 particles, 16 KDK steps | 2,048 particles, 4 KDK steps |
| ---: | ---: | ---: | ---: |
| 1 | 1.072 | 0.240 | 3.216 |
| 2 | 0.683 | 0.255 | 3.670 |
| 4 | 0.382 | 0.267 | 3.666 |
| 8 | 0.205 | 0.290 | 3.903 |
| 16 | 0.174 | 0.299 | 3.914 |

The 64-cell mesh ran 6.16 times faster at 16 threads. Direct gravity was fastest at 0.240 s on 1 thread for 256 particles and 3.216 s on 1 thread for 2,048 particles. Each pair is evaluated once, and the compensated force accumulation retains its original order.

## MPI strong scaling

Each column gives ranks × threads per rank and elapsed seconds. The input stays fixed along each row. MPI 1 × 1 uses the same communication path as the other columns. A separately executed serial numerical path supplied the scientific reference. All ranks reported their own work and exchange counts. [Rank work, halo bytes, timings and workflow IDs](../tests/reference/m3_parallel/hybrid-measurements.json).

| Case | 1 × 1 | 1 × 4 | 2 × 1 | 2 × 2 | 4 × 1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rigid 3D mesh | 3.041 | 1.476 | 1.989 | 1.588 | 1.689 |
| Jittered 3D mesh | 7.861 | 3.300 | 5.051 | 3.564 | 3.301 |
| 3D face flip | 0.349 | 0.353 | 0.333 | 0.326 | 0.381 |
| Periodic self-neighbours | 0.306 | 0.384 | 0.331 | 0.345 | 0.323 |
| Lloyd mesh regularisation | 27.913 | 10.474 | 16.564 | 11.012 | 10.325 |
| Swept volumes at a face flip | 0.389 | 0.382 | 0.524 | 0.415 | 0.363 |
| Jittered 3D swept volumes | 7.944 | 3.243 | 5.354 | 3.418 | 3.274 |
| Moving 3D curl and adjoint | 5.038 | 2.543 | 3.386 | 2.551 | 2.754 |
| 3D curl and HLLD flux | 18.145 | 6.896 | 12.597 | 7.735 | 7.545 |
| Direct gravity, 256 particles | 0.557 | 0.486 | 0.535 | 0.466 | 0.517 |
| 2.5D Alfvén wave | 0.410 | 0.441 | 0.413 | 0.416 | 0.439 |
| Boosted field loop | 0.466 | 0.560 | 0.589 | 0.482 | 0.477 |
| Brio–Wu shock tube | 0.381 | 0.408 | 0.451 | 0.402 | 0.458 |
| Orszag–Tang vortex | 0.449 | 0.503 | 0.469 | 0.536 | 0.512 |
| Deforming 2.5D Alfvén wave | 0.401 | 0.498 | 0.515 | 0.735 | 0.461 |
| Planar finite-volume gas | 0.350 | 0.304 | 0.355 | 0.325 | 0.349 |
| Planar constrained transport | 0.407 | 0.336 | 0.467 | 0.360 | 0.336 |
| Admissibility-limited constrained transport | 0.353 | 0.352 | 0.404 | 0.388 | 0.372 |
| Passive-potential evolution | 0.331 | 0.309 | 0.348 | 0.327 | 0.352 |
| Prescribed scalar advection | 0.361 | 0.327 | 0.427 | 0.310 | 0.323 |
| Point and shared-face 3D operators (extended build) | 4.998 | 2.663 | 3.449 | 2.711 | 2.576 |

## MPI weak scaling

![Elapsed time for growing mesh, Alfvén-wave and gravity problems on one, two and four MPI ranks](images/m3_parallel/weak-scaling.png)

The dashed line in each panel shows its single-rank time. Labels below the ranks give the total problem size.

The mesh and wave problems retain the same cell count per rank. For direct gravity, the particle count was chosen to keep unordered force pairs per rank within 1.5% of the single-rank value. These medians use three repetitions and one thread per rank. [Weak-scaling definitions](../reana/m3/mpi_matrix.py) · [REANA reductions](../tests/reference/m3_parallel/hybrid-measurements.json).

| Case | Ranks | Global problem size | Elapsed seconds | Halo bytes received, summed over ranks |
| --- | ---: | ---: | ---: | ---: |
| 3D mesh | 1 | 27 cells | 1.182 | 0 |
| 3D mesh | 2 | 54 cells | 1.963 | 130,600 |
| 3D mesh | 4 | 108 cells | 4.434 | 783,546 |
| Alfvén wave | 1 | 64 cells | 0.251 | 0 |
| Alfvén wave | 2 | 128 cells | 0.253 | 1,163,472 |
| Alfvén wave | 4 | 256 cells | 0.275 | 9,254,496 |
| Direct gravity | 1 | 128 particles | 0.234 | 0 |
| Direct gravity | 2 | 181 particles | 0.274 | 9,542,286 |
| Direct gravity | 4 | 255 particles | 0.382 | 56,891,352 |

## Evidence and scope

The published packet contains 956 successful workflow receipts including 297 MPI runs and 44 independent comparisons across the retained source revisions. The 20 integrated MPI families used source `26750efba146`. All workspace crates and regression definitions have identical Git object IDs in that build and the workspace build `229e10da522d`. The replay also matched 162 source, manifest and fixture hashes between both test builds and both MPI builds. The intervening Rust change corrected an import in the standalone MPI executable. An earlier two-rank run exposed an unbounded input-weight iterator during planar initialization. The repaired constructor supplies one weight per generator and has a dedicated public-entry-point regression. [Original pilot outcomes](../tests/reference/m3_parallel/superseded-pilots.json). The offline replay joined each original workflow, catalog, compiled binary digest and scientific output, and rechecked the comparisons. [Manifest](../tests/reference/m3_parallel/manifest.json) · [Independent REANA replay](../tests/reference/m3_parallel_replay.json) · [Verifier](../reana/m3/verify_evidence.py).

To replay the published comparisons from a checkout, run the verifier against the evidence directory. It reads the recorded scientific output and the original REANA receipts.

```bash
python3 reana/m3/verify_evidence.py tests/reference/m3_parallel
```

The REANA jobs requested one CPU per rank thread. The worker exposed 24 CPUs through affinity and reported `max 100000` for the cgroup quota. The measurements cover real MPICH processes on one node. Each rank holds a full geometry and halo, and the small swept-volume correction solve retains its serial Cholesky order. Sparse halo exchange, cross-node scaling, parallel HDF5 and coupled deforming 3D MHD evolution remain separate milestones. [Roadmap](ROADMAP.md).
