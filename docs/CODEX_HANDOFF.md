# Handoff from ChatGPT conversation to Codex

*Prepared November 3, 2026. This is a curated, faithful project-context summary of the ChatGPT discussion, **not** a verbatim export of the ChatGPT conversation or a transferable Codex chat session.*

## MPI cosmology with a magnetic field and stellar sources, 31 December 2026 UTC

The [coupling tests](../benchmarks/cosmology/formation-history/magnetic/README.md)
extend the gas-only work below. The MPI stellar driver can now carry
a field at fixed gas count. Its [C3part04 checkpoint](galaxy/COSMIC_MPI.md#magnetic-field-with-live-sources)
stores the field in the same file. Repeat the seed, clock and source
controls when restarting. Gas-only companions retain their earlier
formats. Keep manufactured feedback, synthetic radiation and physical
validation separate. The carried field is independent of the
`mhd-vector-pot` solver. Use REANA for all builds, tests and analyses.

## Magnetic box and dark gravity clocks, 30 December 2026 UTC

The [serial driver checks](../benchmarks/cosmology/gas-box/magnetic/clocks/README.md)
cover a shared step, a short multirate dark pair and a uniform-field
restart. Preserve each magnetic gas file with its `.field` companion.
The [29 controls](../benchmarks/cosmology/gas-box/magnetic/clocks/evidence/receipts.json)
include regression tests for the separate serial and MPI source drivers.
At that stage the MPI and stellar paths could not carry this field. The three
[matched-box failures](../benchmarks/cosmology/gas-box/magnetic/README.md)
remain open.

## Thermal histories and the expanding shock, 30 December 2026 UTC

The [serial and MPI source](galaxy/COSMIC_STARS.md) has explicit
radiation histories and table-bound restarts. Begin with the
[public UV matrix](../benchmarks/cosmology/ultraviolet/README.md) and
[table controls](../benchmarks/cosmology/cooling-tables/coupled/README.md).
Keep the synthetic controls separate from the private FG20 model. Recheck
the stellar draw schedule against common physical times before interpreting
a change in SFR. Preserve the nine pressure misses. The expanding
[gas shock](../benchmarks/cosmology/gas-box/shock/planes/subcell/RESULTS.md)
still requires isolated tests that sample the entire layer crossing.
Run builds, tests, evolutions, plots and reductions on REANA.

## Distributed trajectory index, 17 December 2026 UTC

The [trajectory halo](../benchmarks/m3/trajectory-halo/README.md) at
`7ddb26ba78` uses only owner trajectories and a shared ID directory
as its initial site data. At 32³ on eight ranks the largest search index held 10,400 of 32,768 trajectories (31.74%).
The five spatial and six coupled comparisons passed on REANA.
Use `--path-halo` in place of `--tight-path` to exercise this route.
It adds exchanges and leaves the full geometry and velocity map
upstream. The next step is to remove this upstream dependency.
Keep the full index as an oracle and repeat the coupled comparison
on two nodes with 96 ranks, empty ranks and rotated readers.
M3 remains at 15 of 16.

## Periodic path proofs, 17 December 2026 UTC

The [swept-cover study](../benchmarks/m3/swept-cover/README.md)
uses solver `f01c45d557`. Across three 8³ reopenings the tighter search reduced candidate visits from 158,382 to 52,860. Median proof time fell 52.9% at four ranks and 44.2% at eight ranks on REANA.
The tighter exclusion remains opt-in. The distributed comparison
above measures the same proof with rank-local input trajectories.

## Moving checkpoints on a new partition, 17 December 2026 UTC

The [MPI restart](../benchmarks/m3/restart/README.md) experiment uses solver `2244a9b5d9`.
One rank reads and checks the file. The new owners replay the pending
ticks and return their rows for an exact comparison. At 96 ranks on
two nodes, median restart time fell from 104.81 to 6.28 s. The
full resumed run fell from 125.46 to 26.09 s. Application traffic
increased. The old reader is still the default.

The [next comparison](../benchmarks/m3/restart/geometry/README.md)
uses solver `d689bffc34` and distributes both parent clipping and
accepted face solves. Run `--audit-restart` with the collective
reader before benchmarking `--owner-restart` on a new layout.
The audits matched the serial geometry and magnetic rows at 4³
and 8³. The complete catalogue and static fits remain on every
rank. M3 stays at 15 of 16.

The [operator measurements](../benchmarks/m3/operator-faces/README.md)
use solver `aaa5acdf40`. With the same owner-clipped restart,
`--shared-operator-faces` reuses the accepted face data on drift
and reopening. Use `--audit-operator-faces` to count the distinct
metric reads after validation. On 96 ranks the median was 1,568
of 4,061 faces at 8³.

The [owner-limiter comparison](../benchmarks/m3/owner-slopes/README.md)
uses solver `5346de5f92` and `--owner-slopes` in place of
`--shared-operator-faces`. On the 8³ restart with eight MPICH ranks,
the 14 drifts needed 27,902 quadratic fits instead of 49,714. The
three openings reused 5,979 fits. The sample motion terms are
shared only within one group of at most 128 incident faces at a
single velocity. Across four REANA pairs per layout, median advance time fell 25.0% on eight ranks and rose 3.4% on four ranks with two workers each. The order dependence prevents a general speedup claim. Keep the mode opt-in. Repeat on two
Slurm nodes with rotated readers and 96 ranks, checking idle ranks,
migration, rollback and payloads against the serial files.
The remaining M3 work includes the replicated accepted geometry,
static restart operators and common-clock stages. Keep the dense
operator and the independent serial audit as controls.

## W92 physical wave history, 16 December 2026 UTC

The [six 8³ trajectories](../tests/reference/m2c_oblique_wave/b01-errors-w92-20261216/README.md)
now have 552 physical endpoint reviews. All 528 earlier measurements
matched. At W92 the standing and travelling magnetic errors were
68.84% and 68.71% of the perturbation amplitude. The plotter checks
the registered gauge windows and the complete physical archive before
rendering. Recheck axis limits as the series grows. Continue the
separate scalar and position histories from their own last endpoints.

## W88 physical wave history, 16 December 2026 UTC

The [six 8³ trajectories](../tests/reference/m2c_oblique_wave/b01-errors-w88-20261216/README.md)
now have 528 physical endpoint reviews. All 504 earlier measurements
matched. At W88 the standing and travelling magnetic errors were
68.84% and 68.64% of the perturbation amplitude. Preserve the
initial spatial error when interpreting transport and keep the
full-period and convergence checks open.

## W84 physical wave history, 16 December 2026 UTC

The [six 8³ histories](../tests/reference/m2c_oblique_wave/b01-errors-w84-20261216/README.md)
reproduce W52 and now include 504 physical endpoint reviews. Compare
initial projection and transport separately. Keep the 0.1 wave
amplitude in the error denominator. Neither the boost comparison
nor the partial coarse run establishes the full-period C02 order.

## W40 induction audit, 15 December 2026 UTC

The independent [screen](../tests/reference/m2c_oblique_wave/b01-screen-w40-20261215/README.md) and
[flux](../tests/reference/m2c_oblique_wave/b01-flux-w40-20261215/README.md) reports cover the same six
trajectories as the earlier potential replay. Run
`python3 -B benchmarks/m2/alfven/cleaning/moving_archive.py` for the
joint portable check. It includes the donor and screened histories.
For raw streams keep the native, predictor, gauge and screen records
together. The per-cell check verifies the same registered inputs.
The smooth solver check stops on a non-straddling or degenerate fan.
The [geometric derivative](../tests/reference/m2c_oblique_wave/b01-moving-w40-20261215/README.md) passed for
all six W40 streams. Keep the distinction between an instantaneous
derivative and a finite change of topology. The latter still needs
the coupled controls and the full wave needs the remaining windows.

The [direct solve](../tests/reference/m2c_oblique_wave/b01-direct-w40-20261215/README.md) now checks the
combined predictor and corrector in W40 using the original gas and mesh.
Run `python3 -B benchmarks/m2/alfven/cleaning/direct_archive.py` for the
combined archive review. Keep the per-interval reset separate from
accumulated phase, divergence and amplitude errors.

## Independent moving-wave and contact checks, updated 20 December 2026 UTC

The [six-frame wave replay](../tests/reference/m2c_oblique_wave/b01-gauge-w96-20261220/README.md)
checked all 295,972 stages and all 576 constant-gauge checkpoint offsets.
Use `--after 96` for the next gauge increment. Preserve the immediate parent,
review and boost links for both waves. The last clock is capped at
T = 1/√14. Only a complete joined replay can establish gauge coverage.
Review the nonconstant scalar, field transport and accuracy separately.

The [scalar replay through window 96](../tests/reference/m2c_oblique_wave/b01-cleaning-w96-20261220/README.md)
links the six window 36 endpoints to 360 later runs over 92,438 intervals.
Use the [continuation checker](../benchmarks/m2/alfven/cleaning/CONTINUATION.md#batch-verification-in-ci)
to verify the four-window batches in order. Continue from the exact
recorder and physical parents at W96. Retain the W94 restart links and
both fit decisions.
The [early replay](../tests/reference/m2c_oblique_wave/b01-early-w35-20261215/README.md)
matched the parents of W36. It leaves the opening sensitivity issue unresolved.

The [auxiliary frame](../tests/reference/m2c_oblique_wave/b01-origins-w96-20261220/README.md)
matched the original 360 endpoints over W37–96. All 24 new endpoints
distinguished both velocity controls. Preserve both
wrapped positions and signed windings. Continue once the next scalar
histories pass review. The observed window boundaries alone cannot
certify intermediate origins.

The [P28 census](../benchmarks/m2/events/COUPLED.md#independent-p28-census-and-exposure)
closes the independent exposure check for this one 69-cell path. Keep
the three refinement histories and the original decision. Larger
irregular meshes with repeated changes need new independent witnesses.

## Mixed-clock measurements at 16³, 15 December 2026 UTC

Use 4 MPI ranks × 4 Rayon workers as the 16-core comparison for
the [switching wave](../benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_SCALING.md).
All 24 runs reproduced the serial checkpoint and divergence histories.
The median advance fell from 15.169 to 14.801 seconds on this layout.
Total received bytes were identical in each pair and increased with
rank count. Prioritize a smaller remote metric representation for
the accepted drift and preserve the common parent for rollback.
Repeat with the allocation checks in place. Slurm can share cores
between independent jobs even when each rank has the requested CPU mask.

## Mixed-clock polygon derivatives, 15 December 2026 UTC

The opt-in [incident support path](../benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_SUPPORT.md)
at `b67b59d9ca` passed two 16-tick serial comparisons and the pending
two-to-four rank restart. Use the corrected runner at `3e522f8209`.
The four common closes still rebuild a complete support catalogue.
Keep the defaults. The payload stayed unchanged on both problems.
The [magnetic surface moments](../benchmarks/m4/moving-bins/owners/scaling/compact/MOMENTS.md)
at `6849bed388` include remote transpose contributions. On 8³ the
largest rank retained 22,020 of 24,576 tensors over 16 ticks. Ordinals
increased the single-tick peak. The small gas problem needed every
moment. Preserve the dense comparison, independent route and pending
restart checks. Use `--one-pair` on a shared eight-core allocation.
The [owner-column exchange](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_COLUMNS.md)
at `086abcb011` passed both serial comparisons and the pending restart.
Append `--owner-columns` after `--incident-supports`. Use the runner at
`17a5bc3a74`. Every remote-only tensor was eliminated, at a cost of
10.59% more counted receive traffic for gas and 4.20% for the wave.
Keep this path opt-in. Address the full geometry, global site directory,
common state and rollback image before repeating the scaling study.

## Paired periodic clips and moving endpoints, 15 December 2026 UTC

The [distributed clipper](../benchmarks/m4/moving-bins/owners/scaling/compact/PAIRED_SITES.md)
builds owned cells and paired incident polygons directly from local
coordinates. Use `build_distributed_supported_periodic` with a fresh
epoch for each geometry. The ID and owner directory and ordered
summaries remain global. Preserve the 2R clip bound and the 4R import
bound until the opposite clip can be replayed with fewer sites.
The optional `distributed-sweeps` test reconstructs both endpoints.
The 16³ moved fixture needed every coordinate on the busiest rank.
Keep M3 open for the coupled updates, rollback, migration and scaling.
Repeat checks within each build. The two platforms produced different
floating-point fingerprints on identical inventories.

## Mixed-tick field mean, 15 December 2026 UTC

The opt-in [ordered mean](../benchmarks/m4/moving-bins/owners/scaling/compact/FIELD_MEAN.md)
uses the same serial additions. It moves only the running volume and
weighted field between consecutive intervals. Preserve the native
checkpoint and three independent divergence comparisons. Include the
additional agreement digests when reporting traffic. The field-row peak
fell for 16³, while the estimated total payload rose. The two-node
pairs reproduced the reference and showed no clear timing benefit.
Keep this route with its rotating gas collector as the control.

## Owner-local rollback, 15 December 2026 UTC

Add [`--owner-rollback`](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_ROLLBACK.md)
after `--split-gas` to hold sealed opening blocks on the original
owners across mixed ticks. The default retains direct access to
the parent. The optional form supports collective rejection and
single-writer output. Forced rejection, a two-to-four rank restart,
and 12 two-node comparisons reproduced the expected states. The
slowest rank took longer in all six timing pairs. Keep the default.
Reducing persistent work arrays and the full accepted mesh remains
necessary before measuring memory scaling.

## Mixed-window inputs, 15 December 2026 UTC

The [mixed-window comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/WINDOW_INPUTS.md)
releases redundant fluid and rate arrays after sampling. Keep the
opening positions and stencils for the path checks. At the close,
construct the new synchronized state from the accepted endpoint.
All 17 REANA cases and 12 two-node comparisons matched their serial
controls. Work and application traffic did not change. Measure the
lifetime of the remaining opening operators separately. All six
pairs showed a small memory saving and a longer wall time.

## Opening mesh support, 15 December 2026 UTC

The [two-node study](../benchmarks/m4/moving-bins/owners/scaling/compact/OPENING_SUPPORT.md) checks the lifetime of the initial
operators. Retain the trajectory inputs and recompute the new metric
on drift. All six 16³ pairs used less memory and took longer. Work
and application receive bytes agreed. The control and trial each
passed 213 release tests for the vector-potential crate. Job 5006
passed 187 archive checks. Next isolate the storage of the initial
stencil fits. The full accepted mesh still resides on each rank.

## Ordered stencil identities, 15 December 2026 UTC

The [moving fit](../benchmarks/m4/moving-bins/owners/scaling/compact/STENCIL_KEYS.md) checks each center ID, ordered owner,
periodic image and ring against the initial sample choices. Refit
coefficients on the new geometry. All 17 REANA cases matched. Job
5015 passed 194 archive checks on nnewl2. Median peak memory with
local rollback fell 4.98% and 7.43% on four and eight ranks. A
resident parent can still hold the complete original coefficients.
The next target is the lifetime of the initial mesh support.

## Generator paths and changes of ownership, 15 December 2026 UTC

The [moving-geometry comparison](../benchmarks/m4/moving-bins/owners/scaling/compact/WINDOW_GEOMETRY.md) releases the original
tessellation with local rollback. The current incident owners check
adjacent vertex supports and transfer missing records on cut changes.
Job 5025 passed 206 checks including the per-rank cost of rejection
and retry. The 16³ wave kept traffic constant. The 4³ irregular test
added 3.20% and 4.36% to application receive totals on three and
eight ranks. Preserve the rejection and pending restart controls
when reducing the replicated live mesh.

## Retained sweep measurements, 15 December 2026 UTC

[The two-node review](../benchmarks/m4/moving-bins/owners/scaling/compact/RETAINED_SWEEPS.md) covers 17 REANA histories, a pending
restart and a rejected migration. Jobs 5090–5096 and 5108 validated
the 16³ wave and the irregular 4³ ownership changes. Both MPI
layouts reproduced their native serial files. The old mesh can be
released between mixed ticks. The accepted geometry, synchronized
state, global schedule and site discovery still require work.

## Synchronized owner records, 16 December 2026 UTC

[Closing owners](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_PARENT.md) retain the native gas rows through
synchronization. Job 5478 passed 388 tests. Job 5479 checked rollback
and retry after 20 cells migrated. Across jobs 5484 and 5485 all eight
timing pairs matched. The first offline comparison missed the extra
writer check after migration. Job 5537 verified the corrected accounting
across 384 tests. All 17 REANA cases matched.

## Recovering stencils from direct neighbours, 17 December 2026 UTC

[Solver `ec8e522699`](../benchmarks/m4/moving-bins/owners/scaling/compact/FIRST_RING_KEYS.md) adds the opt-in
`--first-ring-keys` option to the mixed-clock Lloyd comparison.
The first attempt reused a full table after serial checkpoint
replay. A pending two-to-four rank restart now verifies the
complete table and converts it before the first distributed step.
REANA passed all 15 cases, including fault recovery. Slurm reproduced
all 16 serial ticks on one and two nodes with eight ranks and on
two nodes with 96 ranks. The known cross-platform differences
are unchanged. Continue M3 by distributing the remaining graph,
site and surface data and the synchronized state. Keep the existing
reference for the comparison.

## Fixed vertex support checks, 17 December 2026 UTC

[Solver `3f86fcc1ed`](../benchmarks/m4/moving-bins/owners/scaling/compact/KINETIC_SLACK.md) uses a sufficient integer bound on the
oriented slack for the entire moving interval. Inconclusive cases
still expand the exact polynomial. Every accelerated decision in
the mesh unit tests is checked with that polynomial. All 15 MPI
and serial cases reproduced the previous histories on REANA.
In six balanced 8³ pairs with four ranks and two workers, median
proof time changed from 134.44 to 39.67 s and wall time from
198.79 to 64.41 s. The proof still uses the global generator and velocity
catalogue. M3 remains at 15 of 16.

## Sparse operator setup, 17 December 2026 UTC

[Solver `edd7953e54`](../benchmarks/m4/moving-bins/owners/scaling/compact/SPARSE_SETUP.md) accepts `--sparse-setup` in place of
`--transport-adjacency`. It selects the transport rows before
fitting and resolves other periodic neighbours from the accepted
identities. Check `FITSETUP` and `OPENSETUP` against `ADJACENCY`
and `OPENADJ`. The five paired histories, pending restart and fault
recovery matched on REANA. Setup list storage, including the side
counts, fell 64.2% at the first 8³ synchronization on eight ranks.
Ordered metrics, the stencil catalogue and generator velocities
still have global dependencies. Next reduce replicated data and
measure multi-node scaling. M3 remains at 15 of 16.

## Operator transport adjacency, 16 December 2026 UTC

[Solver `2d8394505b`](../benchmarks/m4/moving-bins/owners/scaling/compact/TRANSPORT_ADJACENCY.md) adds `--transport-adjacency` after
`--owner-incidences`. The restricted step keeps one ring for local
magnetic donors and the endpoints of assigned Riemann solves. Check
`ADJACENCY` and `OPENADJ` for unexpected recovery of the dropped
rows. All five paired MPI histories matched the earlier solver and
serial on REANA. Traffic was unchanged. Each rank still builds the
complete adjacency during fit and transpose setup. Reduce this
temporary storage and the ordered metric catalogue before the
multi-node scaling campaign. M3 remains at 15 of 16.

## Owner cell incidences, 16 December 2026 UTC

[Solver `a60865c21d`](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_INCIDENCES.md) keeps the cell-to-face lists of
irregular Lloyd drifts on the current cell owners. Add
`--owner-incidences` after `--rank-drift-metrics`.
Use `checked_incidences()` before integrating a cell.
The four geometry checks compare the complete scalar motion on
required faces, including those assigned to a third rank.
All five paired MPI histories and the pending restart matched
serial. On eight ranks, 8³ saved 87.5% of the incidence allocation
and received 0.31% more bytes. The separate operator adjacency,
ordered surface metrics and generator velocities remain replicated.
Keep the full common-step fallback and the inter-node gate open.

## Grouped geometry publication, 16 December 2026 UTC

[Source `1e9ebbd6a5`](../benchmarks/m4/moving-bins/owners/scaling/compact/RANK_DRIFT_METRICS.md) passed 15 MPI and serial workflows and four independent geometry controls on REANA.
Add `--rank-drift-metrics` after `--owner-close-tensors` for irregular
mixed Lloyd steps. The new grouping preserves the cell order, clipping
statistics and periodic face measurements. A stretched box exercised
the explicit distance fallback. Keep the two-to-four rank pending restart,
missing block, finite corruption, idle rank and eight-tile controls.
The next step is to remove remote surface dependencies in the accepted
mesh and measure peak memory and time across nodes. Keep M3 open.

## Synchronized face covariances, 16 December 2026 UTC

[The restricted geometry](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_TENSORS.md) on source `ddccbb3f8a` passed all five paired REANA comparisons and a two-to-four rank restart.
Use `--owner-close-tensors` after `--owner-close-curl` on irregular
mixed Lloyd steps. Keep the closing cut for the next velocity refresh.
A transition to a common clock reconstructs the full geometry once
using the selected velocity and verifies the magnetic field bits.
The four-rank run rejected a missing packet and a resealed finite
change, restored the previous parent and matched serial on retry.
Face areas, centroids and synchronized output still need distribution.
Keep M3 open until the inter-node time and memory checks pass.

## Synchronized owner curl, 16 December 2026 UTC

[The owner curl](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_CURL.md)
uses `--owner-close-curl` after the separate magnetic inputs. On
`36a960b9a0`, 1,050 workspace tests and three MPI library tests passed.
Ten release-scale tests were skipped. The 15 REANA cases and seven replay
checks passed, including rejection of altered transpose coefficients,
motion values and raw rates. The first implementation incorrectly applied
a full curl on the writer. Keep the final subtraction on the owners. At 8³
on eight ranks, the synchronized curl stored 82.4% fewer face moments and
built 13.3% fewer quadratic fits. Received bytes rose by 3.13% over 16
ticks. Measure the geometry catalogue and temporary storage separately.
Keep M3 open.

## Magnetic input exchange, 16 December 2026 UTC

[The separate input exchanges](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_INPUTS.md) extend the owner-held
field route on irregular mixed steps. All 15 REANA cases passed on
`6628df3b93`. Keep the separate channel checks and the comparison
with the preceding build. At 8³ on eight ranks the vector stencil still
reached the entire mesh. Profile traffic during window starts
and intermediate steps before changing the vector stencil. Track the
geometry catalogue and physical curl fits separately and repeat
matched timings on two nodes.

## Owner-held magnetic rows, 16 December 2026 UTC

[The synchronized field option](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_FIELD.md) requires the
owner projection. All 15 REANA cases passed on `8667ab07f4`. The
writer temporarily collects the field to check the mean and build the
native witness. Use collective `collect_closed_field()` when diagnostics
need the whole field after the close. Preserve the two damaged-value
checks, pending restart and agreement on the producer hashes. Next
measure the global vector potential, cleaning scalar, curl operator and
geometry separately. Repeat the comparisons on two nodes.

## Synchronized projection on MPI owners, 16 December 2026 UTC

[The restricted projection](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_CLOSE_MATRIX.md) uses the same full curl and stores
only the forward rows and adjoint entries of the closing owner. Keep
the global diagonal check, exact coefficient fingerprints, rollback and
the 2 → 4 rank restart test. Prediction peaks can be below the box size
when the coordinate search excludes distant generators. Check the two
rebuilds against the closing cut. The 15 REANA cases cover correctness
and storage. Measure the complete geometry and magnetic inputs that
remain on each rank and repeat across nodes before closing M3.

## Owner gas at synchronization, 16 December 2026 UTC

[The four-rank experiment](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_GAS_CLOSE.md) sends each gas row to its stencil
and to the rank reviewing the corresponding interval. Retain the
receipt check, exact producer order and disjoint native blocks.
Job 5647 exercised 20 migrations and checked rejection and retry.
Jobs 5650 to 5653 matched checkpoints and physical histories in
both orders on one and two nodes. At 8³ the stencils alone consumed
1,940 of 2,048 possible row copies. Changing the assignment of the
review intervals alone would save at most 17 more. Measure which
stencil extensions and global geometry inputs dominate the next
larger case before optimizing the interval assignment. Keep M3 open.

## Magnetic rates at synchronization, 16 December 2026 UTC

[The writer-only rate experiment](../benchmarks/m4/moving-bins/owners/scaling/compact/WRITER_RATES.md) keeps the cell CFL limits
on their owners and sends synchronized rate blocks to the restart
writer on irregular mixed Lloyd closes. Keep the closing cut, ordered
summary hashes, exact timestep extrema and collective rejection.
Use the ordinary witness only after the writer has both rates and
fluxes. Job 5602 checked rejection and rollback after migration.
Jobs 5606, 5607, 5613 and 5614 compared the same executable with
and without the option. The next scaling step is to remove the
temporary dense gas or geometry inputs. Keep M3 open.

## Reusing projection columns, 16 December 2026 UTC

[The compact column path](../benchmarks/m4/moving-bins/owners/scaling/compact/COMPACT_COLUMNS.md) keeps the closing
cut's static rows until the next successful mixed tick. Preserve the
ordered column digest and the epoch identity check. Job 5573 stopped
because the traffic comparison missed the size words in the direct
exchange. Job 5574 rechecked the first pair and ran four fresh pairs.
Job 5575 reproduced the result across two nodes. Jobs 5576 and 5578
compared the same routes at 8³. The compact route saved 22,474,032
bytes per trajectory on both placements. Keep the path optional.
Distribute the synchronized state and geometry before claiming scaling.

## Owner-local Lloyd reopening, 16 December 2026 UTC

[The optional opening path](../benchmarks/m4/moving-bins/owners/scaling/compact/STENCIL_OPEN.md) replaces the explicit
all-rank gas exchange on eligible mixed reopenings. Preserve the two
cuts, native rollback and collective retry checks. The 8³
gas case still receives every magnetic input on all ranks. Reduce the
required rows and avoid global closure assembly before scaling up.
Retest the 17 MPICH cases and both Slurm placements. Track the existing
cross-platform difference separately. The 310 differing payload
bytes in job 5557 also occur in the prior builds.

## Periodic face reconstruction, 16 December 2026 UTC

[Replay planes](../benchmarks/m4/moving-bins/owners/scaling/compact/PLANE_REPLAY.md) recovers the normal and periodic chart translation
from the drifted positions and runs distributed summary checks at the
common clock. Job 5411 passed 386 unit tests. Job 5414 changed 20 owners
and verified eight fault recoveries. Jobs 5413 and 5458 measured 6.75%
less traffic than incident closure with all physical histories and files
preserved. Job 5460 passed 373 offline tests. The 17 REANA cases matched.
Next distribute the synchronized cell state and face measurements.
Keep the full-state path as a cross-check and verify scaling again.

## Incident polygons across Lloyd windows, 16 December 2026 UTC

[The incident close](../benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_CLOSE.md) keeps the old cut until its owners publish
the new opening rates, then transfers exact supports and swept-volume
history. Job 5393 passed 385 unit tests. Job 5394 changed 20 owners
and verified eight injected faults on four ranks. All 17 REANA cases
and the native files matched. Jobs 5396 and 5398 measured 62.3% fewer
exact polygon copies and 8.61% more received bytes on the 4³ gas run.
Job 5399 passed 356 offline tests. Keep M3 open. Next, reduce the
synchronized exchanges and partition the remaining cell state and
face measurements. Retain the single-writer witness and serial oracle.

## Lloyd window closure, 16 December 2026 UTC

[Optional single-writer flux collection](../benchmarks/m4/moving-bins/owners/scaling/compact/LLOYD_CLOSE.md)
preserves the native checkpoint and uses the next window's fresh
velocities. Use `closed_field()` for diagnostics after a compact
close. Prescribed motion keeps its usual path. Slurm job 5376
passed 384 tests, job 5377 passed six one-recipient faults on
four ranks and job 5380 passed 342 offline tests. All 17 REANA
cases matched. Four pairs on each placement measured 1.87%
less application traffic for the 4³ gas test. Next, measure and
partition the synchronized cell state while preserving the ordered
witness and the independent geometry oracle. Keep M3 open.

## Ordered cell checks, 16 December 2026 UTC

[Distributed clipping checks](../benchmarks/m4/moving-bins/owners/scaling/compact/CLIP_REVIEW.md)
route summaries to the largest owner of each group of up to 512 cells.
Carry both volume accumulator words in the original order. Check direct
receipts before accepting a retry. Job 5273 passed 382 Rust tests,
the 17 REANA cases matched their reference and job 5282 passed 330
offline tests. The 16³ drift saved 12.2% in measured traffic. Four
pairs per placement showed no speedup on 4³ gas. Next, separate
incident surface data from the global catalogue and measure the
synchronized parent assembly. Preserve the complete oracle for comparison.

## Face tensor routing, 16 December 2026 UTC

[Moving moments](../benchmarks/m4/moving-bins/owners/scaling/compact/FLUX_MOMENTS.md) sends the surface tensor to
a third rank only when it owns the flux job. Use `face.covariance()?`
in place of direct field access. An unrequested tensor is unavailable
on a nonincident rank. Keep the complete builders for dense consumers.
Job 5252 passed 380 Rust tests. Two-node jobs 5253–5255 compared
4³, 8³ and 16³ geometry. Job 5256 checked mixed gas ticks on 4³.
All 17 REANA cases matched the earlier histories, including four
distinct native payloads. Job 5257 passed 306 offline checks.
Next distribute remaining surface and cell measurements, remove
the parent gather and measure repeated scaling across nodes.

## Incident polygons, 16 December 2026 UTC

[Incident polygons](../benchmarks/m4/moving-bins/owners/scaling/compact/INCIDENT_VERTICES.md) retain vertex coordinates and local fans
on the ranks that own either side of an irregular moving face.
Keep the full paired builder for consumers that need every polygon.
Job 5236 passed 379 Rust tests. Two-node jobs 5233–5235 and 5237–5239
checked matched geometry, including an idle rank. Job 5250 compared
the mixed gas path on the same cores. All 17 REANA histories and four
native payloads agreed across builds. Job 5251 passed 287 offline
tests. The global metric catalogue, synchronized parent and repeated
scaling series still block M3. The 16³ geometry check covers one
drift, while the coupled irregular case uses 4³ cells.

## Paired endpoint geometry, 16 December 2026 UTC

[Paired moving endpoints](../benchmarks/m4/moving-bins/owners/scaling/compact/PAIRED_ENDPOINTS.md) reproduce
the 17 REANA histories and all four distinct native payloads from
the previous solver. Job 5226 passed 376 Rust tests, jobs 5227–5229
compared sheared periodic cells and job 5230 replayed 16 gas ticks.
Job 5231 passed 266 offline checks. The new route restricts exact
clipping to owners and incident peers. On the 16³ sample, globally
published metrics accounted for 88.9% of measured receive traffic.
Move the stencil and sweep consumers to local metric rows before
repeating the inter-node scaling series. Preserve the synchronized
fallback and the complete geometry reference.

## Mixed-clock motion, 15 December 2026 UTC

The [owner motion test](../benchmarks/m4/moving-bins/owners/scaling/compact/MIXED_MOTION.md)
replayed the 17 REANA histories, including migration rollback and
a cross-rank restart. Job 5139 passed 374 Rust tests. Jobs 5141,
5158 and 5159 checked the serial controls and six two-node pairs.
The product path bypasses the clipping kernel. Use field and
derivative rows to count owner integrals on this mesh. Keep
the synchronized path separate from the 12 mixed ticks. The
next target is the accepted geometry used by local producers,
magnetic stencils and sweep checks.

## Periodic drift search, 15 December 2026 UTC

The opt-in topological owner Lloyd path now uses
[distributed search for irregular endpoints](../benchmarks/m4/moving-bins/owners/scaling/compact/DRIFT_SITES.md).
All 17 REANA cases matched the previous physical histories and
native payloads. Release job 5116 passed 372 Rust tests. Slurm
jobs 5119–5121 checked full and incident supports and an idle rank.
The two-node 16³ index held 1,728 sites per rank. Certificate replay
still produces the complete ordered geometry on every rank.
The next step is to remove this dependency for a mixed tick while
preserving the screen, fluxes, migration and restart checks.

## Synchronized polygon motion, 15 December 2026 UTC

[The polygon review](../benchmarks/m4/moving-bins/owners/scaling/compact/SYNCHRONIZED_POLYGONS.md) covers 17 REANA cases and the nnewl2
release build in job 5097. All 227 archive checks passed in job 5112.
The largest rank at 16³ with eight ranks retained 2,560 of 12,288
polygon derivatives at each close. The full vertex supports and
scalar rates remain available at synchronization. The next steps
are to distribute site discovery, accepted geometry and synchronized
input state before the final strong and weak scaling comparison.

## Mixed-tick gas reduction, 15 December 2026 UTC

The opt-in [gas reduction](../benchmarks/m4/moving-bins/owners/scaling/compact/GAS_FOLD.md) adds
`--split-gas` after `--split-mean`. Preserve the distinction between the posted
conserved quantities and the predicted velocity. The two ordered passes
bound the reduction rows and retain the serial order of additions.
All 12 two-node runs reproduced the serial file. Keep the existing
settings as the performance baseline. Test the synchronized parent,
accepted mesh and rollback separately before claiming distributed memory
scaling. The new comparison covers fixed incidence inside mixed windows.

## Lloyd prediction in the distributed MHD window, 15 December 2026 UTC

The opt-in [owner correction](../benchmarks/m4/moving-bins/owners/scaling/compact/OWNER_LLOYD.md)
uses the restricted site search and compact clips on irregular fluid
windows. Check the original failed job 4816 alongside the corrected
paired gas run. Both platforms reproduced the serial state and the
pending restart. The tiny gas case keeps all 64 coordinates on each
rank. Include the site directory, retry vote and final velocity traffic.
Prescribed waves retain their motion. Use the existing owner columns as
the control. Keep the M3 checkbox open for the accepted mesh, global
reductions, rollback and a larger two-node comparison.

## Restricted clipping halo, 15 December 2026 UTC

The [2R trial](../benchmarks/m4/moving-bins/owners/scaling/compact/NARROW_SITES.md)
uses the same 2R clip bound as the 4R import control. The owner sends
a checked active-plane list. Require a collective retry with 4R on
missing remote supports and fail on invalid identity or checksum.
Repeat on a different cut and after each movement. The irregular 16³
endpoint still needs every site on one rank. Keep the two unbalanced
retry cases and both within-build sweep comparisons. The coupled
physical solver, shared parent and scaling checks remain separate.

## Periodic site discovery, 15 December 2026 UTC

The [candidate search](../benchmarks/m4/moving-bins/owners/scaling/compact/SITE_COVER.md)
at `57d6f208fd` passed 12 layouts including a 64³ regular product and
16³ irregular cloud. The eight-rank 8³ case still imports every site.
The call takes global IDs and ownership, local positions and windings,
and a shared epoch. Continue by comparing clipped cells, paired faces,
moments and vertex supports in global ID order. Keep the original
clipping and ownership controls. Static discovery does not certify
a moving trajectory or the samples used by a reconstruction.

## Mixed-clock volume sweeps, 15 December 2026 UTC

The opt-in [distributed volume solve](../benchmarks/m4/moving-bins/owners/scaling/compact/DYADIC.md)
at `5eab34d728` matched serial for 16 ticks on each of two fixtures
and a pending restart from two ranks to four. It uses the original
incidence guard at every drift and retains the native checkpoint format.
Keep the defaults. Measure the accepted epoch and synchronized state
separately before replacing the remaining replicated stages. Require
the same every-tick comparison, pending restart and three independent
wave divergence diagnostics. M3 remains open.

## Row and transpose exchanges, 14 December 2026 UTC

The opt-in [projection exchange](../benchmarks/m4/moving-bins/owners/scaling/peers/README.md)
at `bc7ecaaf8d` passed the two-node fault and restart
checks. Slurm 2850 verified 33 images and 205 rank reports. At 16
ranks local lists saved 189 ms in setup and 153 ms in median
advance. Repeated payload stayed at 3.913 GiB. Four ranks of four
workers were fastest on the 16³ fixture. Keep the default. Measure
replicated geometry and ordered scalar reductions separately in
the next comparison. Global ownership, geometry, synchronization
and rollback storage remain open in M3.

## Predicted potential and gauge on mixed ticks, 14 December 2026 UTC

The opt-in [potential halo](../benchmarks/m4/moving-bins/owners/scaling/potential/README.md)
at `68c99279c2` matched serial on MPICH and two-node Open MPI, including
the irregular Lloyd restart from two ranks to four. Slurm job 2745
reread 33 native files. The 16-rank peak fell to 2,826 of 4,096
predicted field rows. No layout improved median advance time. Keep
the existing default. For the next performance trial, measure the
cost of rebuilding subscriptions and the repeated projection traffic
separately. The mesh, synchronized operators and rollback state remain global.

## Synchronized derivative rows, 14 December 2026 UTC

The [two-node replay](../benchmarks/m4/moving-bins/owners/scaling/synchronized/README.md) at
`a3dd25d1e5` matched serial for 16³ and 8³ switching waves and
the irregular two-to-four rank restart. Job 2894 verified 33 native
images and 205 rank reports. The `--potential --sync-rows` option
moves the first subtraction in the induction defect to the cell
owner. It saves 0.62 s on the 16-rank median, adds 24.375 MiB in
validation fields and costs 0.53 s in the single irregular comparison.
Four ranks of four workers had the shortest 16³ median. Keep the
default and profile the remaining full field reconstruction, projection
and replicated rollback state before the next change.

## Linear reconstruction on intermediate moving ticks, 14 December 2026 UTC

[Local linear fits](../benchmarks/m4/moving-bins/owners/scaling/linear/README.md) at `7d8078f824`
kept all 16³ serial wave ticks, synchronized divergence records and
native endpoints unchanged. The irregular 64-cell Lloyd run also
matched after restarting from two ranks onto four. Job 2421 reread
all 33 native files, reproduced the archived traces and passed ten
tests. Two ranks of eight had the fastest median advance at 14.94 s
on 16 cores. On 16 single-worker ranks the median fell from 26.40 to
24.55 s. The irregular pair was 0.04 s slower with local linear fits.

Keep `--linear` opt-in. The Peano–Hilbert cuts and bytes exchanged
were unchanged. M3 still needs distributed geometry, synchronization
and rollback storage. Repeat the two-node matrix after those changes.

## Rank-local fits on intermediate ticks, 14 December 2026 UTC

The [paired two-node campaign](../benchmarks/m4/moving-bins/owners/scaling/fits/README.md)
at `0b1a472c02` matched serial for both waves, irregular Lloyd
motion and a pending restart from two to four ranks. At a fixed 16
cores, two ranks of eight had the best 16³ median (14.95 s).
The largest reduction was 23.4% on 16 ranks. The small irregular
mesh needed all fits in both modes. Job 2347 reproduced the traces
and reductions from 33 native files and passed 64 archive checks.

Keep `--fits` opt-in. The synchronized operator, linear fits, mesh
catalogue and rollback data remain replicated. Measure memory and
runtime again after distributing them. Keep the M2 wave, topology
and M4 coupled gravity gates separate from this M3 result.

## Deforming Alfvén waves through window 40, 14 December 2026 UTC

The [incremental replay](../tests/reference/m2c_oblique_wave/b01-gauge-w40-20261214/README.md)
checked 12,332 new Heun stages and all 240 checkpoint offsets from time
zero. The two waves in three frames reached 31.25% of a period.
The peak normalized mean drift on windows 37–40 was 5.2599e-15.
Retain two independent reviews at every window. Use the extraction
option `--after 40` for the next increment and verify the combined
archive. The full period and long nonconstant gauge remain open.

## Deforming Alfvén waves through window 36, 14 December 2026 UTC

The [six-frame continuation](../tests/reference/m2c_oblique_wave/b01-gauge-w36-20261214/README.md)
replayed the native outputs for windows 33–36 and joined them to
the quarter-period archive. All 216 checkpoints matched the constant
gauge. The 12,328 added Heun stages had normalized magnetic-mean drift
below 5.48e-15. Both boost pairs passed in each wave and window.
Preserve the two independent three-frame reviews before releasing
each next window. Use the same comparison and replay on later windows.
Neither a full wave period nor the long nonconstant gauge check is
complete. Keep the M2 item open.

## Two-node scaling and initial divergence, 14 December 2026 UTC

The [Slurm campaign](../benchmarks/m4/moving-bins/owners/scaling/README.md)
at `92d54e5f1a` compared 12 MPI layouts with two serial controls.
All 36 trials matched every serial tick, the four synchronized
divergence traces and the final bytes. Job 2330 regenerated the same
plot and measurements from the original outputs. The fastest 16³
advance took 12.36 s on four ranks of eight workers. Weak efficiency
was only 14.5–36.2%. Keep M3 open for replicated geometry, static fits
and rollback state. Repeat the matrix after those changes.

[Four REANA initial grids](../benchmarks/m4/moving-bins/owners/scaling/initial/README.md)
show that the higher local divergence at 16³ than at 8³ precedes
the first drift. The [moving-cell comparison](../benchmarks/m4/moving-bins/owners/scaling/evolved/README.md)
now measures all four grids through t = 1/512. The 32³ four-window
run originally stopped on tick five. A single rounding of the exact
periodic product volumes fixed the stop at the existing tolerance.
Job 2420 repeated all 18 completed runs from their native arrays and
verified the frame and step comparisons. The discrepancy from the
analytic limited divergence decreases with refinement. The measured
divergence itself rises on the first refinement. Keep the full
deforming wave and irregular topology gates open.

## MPI window opening, 14 December 2026 UTC

The [two-node opening comparison](../benchmarks/m4/moving-bins/owners/geometry/opening/README.md)
reused the accepted support when updating velocities and assigned
predictive tessellations and continuous trajectory checks to ranks.
Four ranks finished the irregular case in 41.12 s, down from 98.85 s
with owner clipping alone. Advance payload grew by 23.6%. All 16 ticks
and the native endpoint matched serial, including the 2 → 4 rank
restart. The temporary uniform cut at opening preserves the weighted
cell decisions. Keep the two assignments separate in measurements.
The opt-in driver still stores the full support and rollback parent on
each rank. Record independent divergence and per-rank communication,
I/O and compute costs before drawing scaling conclusions.

## MPI clipping on the moving mesh, 14 December 2026 UTC

The [owner clipping test](../benchmarks/m4/moving-bins/owners/geometry/README.md) preceded
the opening comparison. The four-rank run matched serial through
16 ticks and a 2 → 4 rank restart. The 15% commit policy retained
all owners in the irregular gas, with 24 commits per rank per window
but 12 to 24 clips per rank per tick. The switching wave reassigned
320 cells only at tick 9. Keep the forecast and clip counts separate.
Geometry and operator time fell from 41.52 to 17.06 s on the irregular
fixture. Opening the four windows took 74.79 s of the 91.98 s advance.
The opening comparison above separates these costs. Preserve the
native checkpoint and one-rank failure checks as the remaining
replicated stages move to the owners.

## MPI moving windows, 14 December 2026 UTC

The [retained owner comparison](../benchmarks/m4/moving-bins/owners/balance/README.md)
checks cell load at synchronization. The 15% trigger in the example
charges scheduled commits. Face work is assigned at each sweep.
The [routed stage and single checkpoint writer](../benchmarks/m4/moving-bins/owners/halo/README.md)
keep the same policy. On 48 ranks a wave with a change of fast cells
used 126.3 MiB of nonlocal payload including the checkpoint checks,
down from 276.8 MiB. Runtime and peak memory did not improve.
The [moving gas predictor](../benchmarks/m4/moving-bins/owners/stencil/README.md)
limits intermediate predictions to the actual gas stencil. It cut total
traffic to 99.0 MiB on the same wave with the same four owner decisions.
It passed all 128 serial ticks, changed-rank pending restarts, forced
migration and one-rank failures. Keep it opt-in. Runtime and peak
memory increased in that comparison. The [partitioned correction](../benchmarks/m4/moving-bins/owners/projection/README.md)
now moves iterative mixed-midpoint rates and search vectors to their
cell owners. It preserves all 128 ticks. Keep the common solve on the
small fixtures. On 48 ranks repeated sparse actions raised advance
traffic from 92.53 to 724.42 MiB. In the [16³ two-node trials](../benchmarks/m4/moving-bins/owners/projection/relay/README.md),
all 18 runs reproduced serial and the distributed solve reduced
median MPI wall time. The 16-rank direct case took 56.43 s against
69.04 s with the common correction. Forwarding vector rows once per
remote shared-memory domain cut their inter-node payload by 48.0%
and took 56.44 s. Keep it optional.

The [next 16³ wave](../benchmarks/m4/moving-bins/owners/projection/metric/README.md)
used four ranks of four workers on two nodes. Running geometry and
the opening phase on the rank team cut wall time from 56.94 to
26.45 s. Restricting the quadratic moving derivative and magnetic
prediction to owners lowered it to 25.70 s. All 18 MPI traces
matched the 55.00 s serial reference, including its endpoint bytes.
The switch in window three was the only repartition. The two
smaller gas cases retained their original cuts. Keep the four-rank
layout for matched repeats. Peak memory still reached 617 MiB per
rank. Distribute the geometry catalogue and static fits next.
Profile opening checks separately on the irregular Lloyd mesh.
Retain pending restart, rollback, mean-field and serial comparisons
as the remaining common state and ordered reductions move to owners.

The [distributed matrix and gas-fit comparison](../benchmarks/m4/moving-bins/owners/projection/assembly/README.md)
at `741ad71e35` passed the 16 paired MPI trials with identical serial
checkpoints and the same repartition in window three. With four
ranks of four workers, constructing the intermediate curl on owned
rows and transpose columns and fitting just the assigned gas traces
cut median time from 25.68 to 23.33 s. Peak per-rank memory fell from
659 to 601 MiB. Keep `assembly` opt-in. The common geometry and
operators still consumed 9.99 s of the 16.84 s advance. Preserve the
global diagonal check, sparse subscriptions and bitwise row ordering
when distributing the remaining work.

The [Peano–Hilbert work comparison](../benchmarks/m4/moving-bins/owners/projection/assembly/work/README.md)
at `d7c327fa87` retained the 15% threshold and checked at each of
four synchronized window openings. Charging intermediate magnetic
predictions avoided the switch of owners in window three. With four
ranks of four workers on the 16³ wave, median wall time went from
23.38 to 22.12 s. Advance traffic rose by 2.82% and the 8³ controls
were slower. The `work` option matched serial throughout, including
a pending four-to-eight rank restart. Preserve the existing defaults
while checking larger irregular fixtures and the geometry catalogue.

## Holding slow forces, 17 December 2026 UTC

[Driver `84f1df0108`](../benchmarks/m4/gravity-clocks/held/README.md) adds the opt-in `-held` variant to
the three-level gravity comparison. A 128-stage comparison at fixed
gas cadence isolated the timestep effect before contact. Through
contact, successive gas momentum differences fell by a factor of
4.10 on refinement, compared with 1.63 for the original schedule.
Both use 13 PM solves per block. Total energy drift remains near
+4.66e−4. Keep both controls. Compare spatial force and work errors
on the same histories before drawing conclusions about collapse.
Test owner migration across complete blocks before allowing a change
of ownership inside a block.

## Reciprocal gravity clocks, 17 December 2026 UTC

[Driver `99af73827b`](../benchmarks/m4/gravity-clocks/README.md) assigns gravity bins by persistent ID for
three matched tests. It uses unsplit 8³ volume-CIC gravity at a = 1.
The five force boundaries per block need thirteen masked solves in
the mixed runs and five ordinary solves in the fine controls.
Slurm reproduced 18 runs on the opposite node and recovered the
earlier 195 shared-clock endpoint and particle records. In the
contact test the mixed gas momentum difference fell by only a
factor of 1.63 on refinement. The particle velocity difference
fell by a factor of 3.99. Retain the uniform fine comparison and
isolate the response of the gas to the intermittent force before
assessing a speedup or a larger collapse. The gravity block uses
serial face ownership with Rayon workers.

## Reciprocal particle work, 14 December 2026 UTC

The [pair decomposition](../benchmarks/m4/adaptation/volume/work/PAIR_RESULTS.md)
at `02dcb5ae18` passed on both archived platforms. On the volume path,
the absolute particle residual fell by 29.6% in the reciprocal comparison
and changed sign. A pair with fixed separation changed deposited energy
under common translation. The [phase average](../benchmarks/m4/adaptation/volume/work/PAIR_RESULTS.md#what-happens-if-we-average-over-the-grid-position)
at `bb205c996f` reduced the particle-pair defect on the same volume
path to 1.20 × 10⁻¹¹ or less, but substantially changed accelerations.
The [frozen force audit](../benchmarks/m4/adaptation/volume/work/force/README.md)
favoured fully opened TSC TreePM for force accuracy. The
[live gas and particle comparison](../benchmarks/m4/adaptation/volume/work/force/live/README.md)
at `9119760381` passed 12 trajectories over a 27-cell moving gas
contact with 64 particles. At H/4 the 64³ TSC force mesh gave RMS
particle position error 4.02e-9 relative to direct periodic gravity
at the same timestep. Quartering the timestep with direct particle
forces reduced the pair work defect 14-fold. The full energy change
fell just 0.79%, to 3.95e-5. Keep the example opt-in. The [energy replay](../benchmarks/m4/adaptation/volume/work/force/live/budget/README.md)
at `69a4a39255` accounts for the change in all twelve cases to
roundoff. At direct H/4 the gas kick work from particles (+1.22439e-4)
and the gas mass and shape contributions to their interaction energy
(−8.40397e-5 and −1.18973e-6) leave +3.72093e-5.

## Gas-selected plane motion with live gravity, 14 December 2026 UTC

The [plane wave comparison](../benchmarks/m4/adaptation/volume/work/flux/refine/fluid/README.md)
at `643fc64d52` reproduced 12 fluid and 12 drift trajectories,
including all restarts. Two preflight builds stopped. Keep the
[separate face counts](../benchmarks/m4/adaptation/volume/work/flux/refine/fluid/PLAN.md)
and never edit a single generator under the plane constraint.
An adaptive checkpoint may wrap that motion only on an unedited
product grid. Jobs 2822 and 2823 verified the raw archives and
replayed all 72 intervals. With the MPI changes in #163, the
combined source passed 949 workspace tests with ten ignored.

At 8³ gas cells and H/2, the absolute gas work discrepancy changed
by 1.1–2.1% between the two motions. At 16³ force nodes, increasing
the particle count from 8³ to 16³ changed the sign in both arms.
Keep the spectral reference. Separate the frequency of Lloyd
corrections from the force timestep before using a wider cloud.
This leaves the combined gas, particle and collapse gate open.

## Mixed gas clocks and two force grids, 14 December 2026 UTC

The [independent refinement](../benchmarks/m4/adaptation/volume/work/flux/refine/README.md)
holds 512 particles fixed. The original 8³ gas runs took five
ticks. Preserve all 12 rejections. Never pool them with the second
series. The [clock amendment](../benchmarks/m4/adaptation/volume/work/flux/refine/CLOCKS.md)
specifies two mixed gas windows per gravity interval. The release
at `a24a57ec4e` passed the 52 release tests and independent controls.
The [completed replay](../benchmarks/m4/adaptation/volume/work/flux/refine/REPRODUCE.md#recovery-on-slurm)
verified all 48 trajectories and 144 intervals. The particle release
at `71de638e05` also passed 48 trajectories, including the 24 common
512-particle controls. Keep the original cross-build rejections and
the later exact same-build restart checks. Keep the spectral reference.
The subsequent plane study above uses generators moving with the gas.

## Reciprocal forces on a periodic density wave, 14 December 2026 UTC

The opt-in [smooth control](../benchmarks/m4/adaptation/volume/work/flux/README.md) at
`90b15e9ce7` keeps the kinetic work of both kicks. It compares the
spectral reference with constant and linear face interpolation.
All 12 trajectories matched their restarts. Two gas bins give four
scheduler ticks, 128 mixed-clock commits and 320 total transfers per
gravity interval. The six first-level records were replayed unchanged
after correcting the expected tick count. Retain the 1e−10 checks.

Neither alternative qualifies. Constant interpolation has 50% initial
gas force error and leaves a +1.230e−5 gas work residual at H/2 with
translating generators. The sweep and changing weights account for
96.2% of it. Linear interpolation leaves +3.018e−5, mostly a mismatch
with the actual face flux. Keep the spectral reference. Direct slab
integration reproduced the change in weights at every interval.
The [initial rate matrix](../tests/reference/m4_face_work/90b15e9ce7/sweep.json)
shows a sign reversal when only the force spacing changes. Compare
8³ gas with both 8³ and 16³ force grids on live trajectories, holding
particle sampling fixed within the pair. Then test flow-driven motion.
Gravity kicks are still synchronized. This control does not validate
collapse.

## Work through a moving contact, 14 December 2026 UTC

The opt-in [event transfers](../benchmarks/m4/adaptation/volume/work/force/live/transfer/README.md)
at `d72920bcbf` recover both kicks and all five gas integrals. The
12 nnewl2 runs matched the same-build controls including restart.
Exact clipping gave 81 persistent face keys, 12 lost, 12 new and
eight returning. The changing keys contributed just +3.303e-10
to the gas mass term at direct H/4. The uniform gas sweep cancels
the corresponding changing weights. Most of the residual persists
over smooth intervals.

Keep the kick work unchanged. A shared face potential at fixed
impulses reduced the residual to +5.184e-7 in a direct H/4 endpoint
replay but lowered the periodic mean entropy in 52 of 56 intervals
over all cases. REANA verified the expanded 13-test suite. Compare
the gas momentum force and the mass-flux work for smooth flows
with stationary and moving generators. Check entropy transport and
joint momentum before testing repeated contacts. Local gravity
clocks, expansion and M4 remain open.

## Work on accepted face transfers, 13 December 2026 UTC

The [optional gravity work audit](../benchmarks/m4/adaptation/volume/work/README.md)
at `8d3cca55dc` reproduced the gas integrals and volume at roundoff
across mixed and equal clocks. Keep the original energy and momentum
updates. Both diagnostic gas allocations increased the worst local
drop in P/ρ^γ. Compare entropy flux on stationary, fluid-driven and
regularized moving meshes before attributing this to heating or cooling.

For the volume-based changing-contact control, the difference between
the applied spectral force and the gradient along the particle drift
accounts for +4.27e−4 of work. Replacing only the particle force would
change one component of the net impulse by up to 9.77e−5 per interval.
Compare forces that retain reciprocity. M4 and C2 remain open.

## Translating gravity grid, 13 December 2026 UTC

The [two-species grid test](../benchmarks/m4/adaptation/volume/grid/README.md)
at `2dee1ae974` passed both signs of the prescribed boost at three
PM resolutions. The optional grid follows the reference velocity at
both kicks and every edit. Midpoint restarts matched exactly. Keep
the stationary controls and the existing defaults.

At rest the gas dominates the 64-cell adaptive energy residual,
including without edits. The particle residual dominates the separate
27-cell changing-contact test using volume assignment. Both replays
use deposited energy with only the particle diagonal removed. Compare
face transfers and moving volume weights with kick momentum on the
first path. Check self energy and work on the second. Preserve
reciprocity and local heating checks. No change to acceptance.

## Moving gravity correction, 13 December 2026 UTC

The [transport runs and phase replay](../benchmarks/m4/adaptation/volume/transport/README.md)
at `46fb6a0b41` keep the correction from the last successful edit
and evaluate it using current gas masses and unwrapped centroid
motion. This is an optional approximation on a stationary PM grid.
Both builds reproduced restart traces. Whole-grid shifts passed,
but the 8³ fractional boosts exposed a change of about 9e−5 in a
particle acceleration component. Independently sampling gas volumes
and particles at a common grid offset removed the effect on saved
states. The short unboosted 8³ run still had ΔE = −5.78e−8.

Next test a prescribed translating PM grid at both kicks and at
each edit. Include grid motion since the fit in the displacement
and bind the frame at restart. Keep the laboratory controls.
Check the work discrepancy, local heating and the changing-contact
case independently. No production default or gate changed.

## Adaptive PM remap, 13 December 2026 UTC

The [remap comparison](../benchmarks/m4/adaptation/volume/remap/README.md)
at `a555f1fc6c` ran two active gravity assignments on the same initial
state. The sparse constrained assignment preserves gas node mass
through an edit. Its grid-fixed factors are experimental. A one-node
displacement exposed sensitivity to relative motion. Keep both
retained sites and uncorrected volume integration as controls.
Test transporting the correction under translations, shear and mass
exchange before longer runs. Resolve the residual work budget and
the separate changing-contact drift. No production default changed.

## Volume-integrated gravity, 13 December 2026 UTC

Use the [adaptive example and replay commands](../benchmarks/m4/adaptation/volume/README.md)
for the optional periodic 3D calculation. Rebuild `ParticleMesh::volume_cic`
whenever the geometry epoch changes. Preserve the centroid and
retained-site controls. Compare the same energy definition on both
[contact trajectories](../benchmarks/m4/adaptation/volume/CONTACT.md)
and keep the early wrapper errors in the record. The original
[time and grid study](../tests/reference/m4_contact_gravity/6f7901a721/force-clock/README.md)
applies to the centroid force only.

Next measure retained-site forces against the volume integral on
their own gas and particle states. Track a sample's contribution
through insertion, motion and removal. Measure peak storage and
separate gas work, particle work and instantaneous mixing. The
overlap replay preserves donor densities only at the edit itself.
Neither long-term energy conservation nor adaptive cosmological
collapse has passed.

## Changing contacts under gravity, 13 December 2026 UTC

Use `advance_kdk_resolving_events` on a synchronized `MovingSteps3` or
`AdaptiveSteps3`. The two kicks bracket a private hydro trial. A
`MovingAdvance3` entry records a normal tick or a reviewed contact.
Keep external particles and recorded histories private until the
closing kick succeeds. A failed trial preserves the gas parent, while
the caller must discard its own trial data. Never edit cell owners
inside a kick pair. The existing MPI entry point requires fixed support.

The [periodic PM comparison](../benchmarks/m4/topology-clocks/GRAVITY.md)
uses live particles and a prescribed gas trajectory with a verified
change in neighbors. Keep both definitions of the mesh potential in the
work audit. They give a different sign for the particle residual.
Vary force resolution separately from the kick interval for each
new assignment before considering any change to the energy update.

## 64³ local vortex endpoints, 13 December 2026 UTC

The [registered local runs](../benchmarks/m4/drift-steps/scale/RESULTS.md)
at `0de1662a25` reached t = 1 in both charts. The 78 accuracy checks
passed, including 26 repeated synchronized-to-CT128 comparisons.
nnewl2 and REANA replayed all 21,582 events and rejected 14 altered
records. The original pressure-blended failures under #105 stand.
Keep this result scoped to regular fixed and rigid-rest meshes. Next
measure cost at matched accuracy and preserve a common magnetic time
when reducing the number of face solves.

## Changing contacts and gas clocks, 13 December 2026 UTC

Use the opt-in [topology example](../crates/mhd-vector-pot/examples/topology-clocks.rs)
for the callbacks on `MovingSteps3` or `AdaptiveSteps3`. A successful
`advance_resolving_events` returns an ordinary tick or a fully reviewed
topology window. Record each level separately. Discard external trial
records on rejection. No open face ledger crosses a cell edit. Preserve
the parent checkpoint until the window closes. The [registered checks](../benchmarks/m4/topology-clocks/README.md)
use periodic metric reconstruction with one-sided rates on Cartesian
and partially deformed geometry.
Keep the original topological-curl failures and the shared-clock API.
These runs use Rayon within a process. The distributed face and gravity
entry points retain their previous fixed-support requirements.

## Adaptive 3D cells, 13 December 2026 UTC

[PR #107](https://github.com/arm2arm/openmhd-rs-/pull/107) and
[PR #108](https://github.com/arm2arm/openmhd-rs-/pull/108) landed on
`main` as `76490d4f` and `6995ba77`. See the [adaptive API and replay
commands](../benchmarks/m4/adaptation/RESULTS.md) and the [historical
timestep archive](#integrating-the-individual-timestep-work).

Use `AdaptiveSteps3` on a synchronized periodic total-energy parent.
Store the outer restart, reserve a distinct namespace and resolve all
handles again after an edit. Call the mass or user policy at the start
of synchronized windows only. The test deliberately alternates the
largest and smallest mass selections. Do not copy those thresholds
into a collapse model. New geometry is global and the motion needs
a fresh certificate after each edit. Track donor mixing and magnetic
errors versus a matched fixed-count control before scaling.

The [gas and live-particle example](../benchmarks/m4/adaptation/GRAVITY.md)
exposes a jump in the mesh energy when one PM source follows each
changing Voronoi centroid. Compare with the retained-site method in
the same release. The transpose gather preserves the total force and
a short remap no longer produces the jump. Check the motion of the
sites and the resolution of the force before using this for long
trajectories. The dense fractions in this control are unsuitable for
the 64³ target. The two gravity kicks still use a common clock. The
[2 → 4 MPICH comparison](../benchmarks/m4/adaptation/GRAVITY.md#collective-comparison-results)
uses the same PM step with distributed gas face sweeps. It restarts
after the first complete window, with the added owner and source
fractions still present. The force callback receives a private particle
trial. Preserve rank agreement on failures at both kicks.

The [adaptive 96-core restart](../benchmarks/m4/adaptation/RESULTS.md#two-node-restart-on-96-cores)
now passes on Newton job 1731. Preserve jobs 1729 and 1730 as stopped.
The Peano–Hilbert cut may now pass through a producer's ordered face
list. Every rank participates in this test. The next performance step
is distributed state and geometry. Do not extrapolate the throughput
of the 64–65 cell control to larger meshes.

## Regularized moving cells with individual gas clocks, 13 December 2026 UTC

On `review/c03-recovery`, start with the [method](../benchmarks/m4/moving-bins/METHOD.md),
[case decisions and replay](../benchmarks/m4/moving-bins/RESULTS.md)
and [status table](DEVELOPMENT_STATUS.md). Solver source `330acffa06`
passed 862 workspace tests plus the ten geometry workflows, strict
Clippy, 23 MPI tests and the release filters. The later irregular
example uses the same solver. Preserve the two original physical
failures and the two omitted-test launcher records.

- [MovingSteps3](../crates/mhd-vector-pot/src/moving3/local_steps/moving.rs)
  accepts a synchronized periodic total-energy parent. Choose
  `MeshMotion3::Fluid` for independent generator velocities. Use
  `Planes` only on a product grid with the stated symmetry. A pending
  checkpoint replays and verifies the partial window. MPI distributes
  face work. Newton job 1728 restarted pending flux across 4 → 96 ranks.
- Gravity uses `advance_kdk` around whole hydro windows. Its two kicks
  are synchronous. Combined moving gas and particles still need a work
  audit and controlled force and time convergence.
- The [analytical profiles](../benchmarks/m4/moving-bins/RESULTS.md#analytical-wave-and-shock)
  passed all 24 checks in 14 workflows at `2a65959a15`. A separate
  [reviewed clock switch](../tests/reference/m4_moving_bins/f5168c3f6d/checks.json)
  passed the decline, rollback, acceptance and restart comparison on
  27 smooth cells. Extend this to a verified face birth and death.
  Keep general M2, magnetic speedup and the adaptive 64³ + 64³ run open.

## Fixed 64³ + 64³, individual clocks and gas work, 13 December 2026 UTC

The [status table](DEVELOPMENT_STATUS.md) and [roadmap](ROADMAP.md)
separate the three new fixed 64³ + 64³ controls from the adaptive target.
These commits are on `review/c03-recovery`. Keep the older default
settings and original failures in their archives.

- [Mixed MHD steps](../benchmarks/m4/drift-steps/README.md#quarter-time-comparison)
  passed to t = 1/4 on the frozen `0de1662a25` build. The 1/8 work
  comparison found 35–38% extra Riemann solves. Keep the induction
  defect and common-time CFL calculation consistent during optimization.
- [C1](../benchmarks/cosmology/nonlinear-clock/RESULTS.md) on `bfa848c466`
  retained all six snapshot hashes after the FFT change. At the nonlinear
  restart the eight-PM-interval block schedule passed with direct buckets
  and reciprocal TreePM. The two-interval position test failed. The full
  power, halo and timestep comparisons have no revised verdict.
- [C2](../benchmarks/cosmology/coupled-box/RESULTS.md) on `7e65652123`
  uses `--features large-geometry-budget` at 64³. Keep state comparison
  distinct from whole-file identity across executables. The 96-rank
  Newton sheet uses 8³ of each species. State and geometry remain
  replicated. Do not extrapolate its timings to the larger box.
- [All three 64³ restarts](../benchmarks/cosmology/coupled-box/RESULTS.md#restart-from-a-saved-large-grid)
  used the original Linux executable. Keep the six checkpoints with that
  executable. New builds support [short allocations](../benchmarks/cosmology/coupled-box/SEGMENTS.md)
  with the same full timeline and optional rolling saves.
- The [work-source experiment](../benchmarks/cosmology/coupled-box/RESULTS.md#gravitational-work-and-positivity)
  on `787eb7e4e3` failed positivity under refinement of time and changes
  of force smoothing. Keep `--face-work` experimental. The default has
  a substantial energy defect. [Newton 1718 and 1719](../benchmarks/cosmology/coupled-box/RESULTS.md#where-the-thermal-energy-went)
  separated contributions to K for 1,412 accepted intervals. A pressure
  floor would conceal the discrepancy. Do not start a long adaptive
  collapse on these results.
- [Newton 1720–1722](../benchmarks/cosmology/coupled-box/RESULTS.md#force-and-work-from-a-common-layer-potential)
  used a separate integrated layer force and the potential at each face.
  Both gas reconstructions lost pressure at 8³ and ended below the
  adiabatic thermal bound at 16³. Recheck the two archived histories with
  `slurm/review_infall.py` and its `--linear` option from the coupled-box
  benchmark directory. Each currently reports a verified failure.
  Keep these diagnostics separate from the 3D TreePM force tests.
- [Newton 1723](../benchmarks/cosmology/coupled-box/RESULTS.md#spatial-comparison-at-fixed-softening)
  on `27553dae41` finished all four 32³ trajectories. Both 192-step
  midpoint replays matched on 12 threads. The pressure, balance,
  reversal and central heating checks passed. The separate local
  entropy warning still makes `slurm/review_spatial.py` return 1.
  Use `slurm/review_heat.py` for the aligned volumes and
  `slurm/review_local.py` for the independent Fourier decomposition.
  At step 175 of 384 in Drift, plane 17 lost 0.14905 K₀. Of that,
  0.13193 came from gravitational work minus kinetic kicks. Test the
  face mass flux and impulse together before a larger collapse.

## Joint 3D controls and disc review, 13 December 2026 UTC

Use the [coupled results and replay](../benchmarks/cosmology/coupled-box/RESULTS.md)
for the small synchronized gas and particle tests. Source `017de8dcdf`
and the serial driver shared by the MPI build `7cb8b2f6f0` agree on all
17 amended CSV histories. The [softening comparison](../benchmarks/cosmology/coupled-box/SOFTENING.md)
on `b6d8eb52f5` passed eight runs and reproduced all three baselines.
The gas result worsens when softening is too small for this sampling.
Keep the 1/16 default and test relative particle offsets and sampling
independently. Preserve the earlier CFL stop. The 32³ runs
used fixed sites and a common clock. Keep C1 and C2 open. The next
independent tasks are [nonlinear time refinement](C1_PERIODIC_DARK_MATTER.md#what-to-investigate-first),
a non-radiative first-crossing comparison and mixed-clock state migration.
The [disc method review](galaxy/M6_DISC_METHODS.md) leaves M6 unscheduled.

### Integrating the individual timestep work

The solver on `main` incorporates the clock logic in `cd0f049e` and the
CFL scheduling reserve in `0de1662a`. A trial merge of [PR #100](https://github.com/arm2arm/openmhd-rs-/pull/100)
at `aaf0eafd` against the integrated solver found seven Rust conflicts
and a prompt history conflict. The other four Rust files either matched
or resolved to the integrated version. The archive commit preserves
all 50 files in [the original benchmark directory](../benchmarks/m4/mhd_local_steps/README.md)
without changing the solver. The prompt histories were reconciled by
date, source and time.

| Path under `crates/mhd-vector-pot` | Reconciliation |
| --- | --- |
| `src/moving3.rs`, `src/moving3/stage.rs` | Retain the recovered Drift operators, staged rates and distributed face interfaces. Check one-bin equivalence. |
| `src/moving3/local_steps.rs` and its `tests.rs` | Verify both sets of controls. Preserve pending fluxes, the one-eighth scheduling reserve and the unchanged stage CFL check. |
| `src/moving3/local_steps/restart.rs` | Draft format ends in 0001, current format in 0002. Reject incompatible restarts. The separate C2 synchronized checkpoint is a different protocol. |
| `examples/m2c-c03-initial.rs`, `examples/m2c_c03/local_steps.rs` | Keep explicit method flags, clock selection and wrong-method rejection. |

### Checking the archive

[Commit f78c632d](https://github.com/arm2arm/openmhd-rs-/commit/f78c632d677d0c5afb167ca85e98565141881124)
retains the directory as Git tree `d47f7bf00282aea6401c9cff871ea79fd7f5adbe`.
The tree identifies all file names, modes and contents, including
the diagnostic patches and compressed clock records. To verify the
archived revision without fetching the draft branch, run

```sh
git rev-parse f78c632d677d0c5afb167ca85e98565141881124:benchmarks/m4/mhd_local_steps
```

Use the original source pins for historical reproduction. Both
[original cap ladders](../benchmarks/m4/mhd_local_steps/RERUNS.md)
passed 3/8. The [separate prescribed clocks](../benchmarks/m4/mhd_local_steps/ISSUE_104_NEWTON.md)
passed 8/8 at the original endpoint. Both [64³ vortex comparisons](../benchmarks/m4/mhd_local_steps/SCALE_RESULTS.md)
missed the independent CT128 limits. For the integrated solver, use
the [Drift comparisons](../benchmarks/m4/drift-steps/README.md) and
[moving timesteps](../benchmarks/m4/moving-bins/RESULTS.md).

## C03 recovery, 12 December 2026 UTC

Use the [recovery record](../benchmarks/m2/c03/RECOVERY.md) for the new experiments.
The [first selection](../benchmarks/m2/c03/recovery/selection.json) is
`ae975aa17c` with the opt-in projected-initial and distinct-stencil options.
All wave and restart controls passed on the pinned REANA arithmetic environment.
The [24 staging rows](../benchmarks/m2/c03/RECOVERY.md#selected-staging-results)
passed, including all boost comparisons and both sphere orders. Its 64³
blasts passed the magnetic comparisons and missed five gas fields each.
The [guide-field release](../benchmarks/m2/c03/recovery/selection-guide.json)
at `f9395b2ddf` passed the 24 staging rows, both 64³ blasts and the fixed
64³ vortex. The [rigid vortex](../tests/reference/m2_c03_recovery/f9395b2ddf/vortex-n64-rigid.json.gz)
reached the endpoint and failed the same three field limits and
spectrum as Resolved. The slip release `fbe4515eb7` and centered
release `cb0f4e90f5` each passed all 24 staging cases and both blasts.
Drift `bdeda42e1f` passed [all 28 registered cases](../tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json)
on REANA, including the six earlier misses. All 13 rigid-vortex checkpoints
matched Newton. The optimized build and thresholds are pinned
in [selection five](../benchmarks/m2/c03/recovery/selection-drift.json).
Follow the
[current six-case table and implementation sequence](ROADMAP.md#current-progress-13-december-2026). The earlier mass-frame
tube pair failed already at 16³ and has a [stop record](../tests/reference/m2_c03_recovery/bfb699b518/tube-stop.json).
These experiments leave the December 9 decision and solver defaults unchanged.

## Solver review, 11 December 2026 UTC

Start with the [solver review](SOLVER_REVIEW.md) and [roadmap](ROADMAP.md).
The [M2 close](../tests/reference/m2_close/not-passed-20261209/m2-close.json)
supersedes the December 8 chronology below. The failed C03 decision still
stands. Keep the 2.5D accepted profile and the 3D pressure blend unchanged
by default. The separate [full HLLD weight profile](../benchmarks/m2/c03/HLLD_CONTROL.md)
needs a new physical campaign before adoption. Preserve the local #105 controls
and the draft [#100](https://github.com/arm2arm/openmhd-rs-/pull/100) work.

[Rank ownership](M3_CURVE_COMPARISON.md) now supports Peano–Hilbert and a
single-epoch forecast from local step bounds. The [magnetic source check](../benchmarks/gravity/gas-blob/MAGNETIC.md)
is a fixed, periodic, globally synchronized experiment. General 3D MPI time
evolution, mesh adaptation and magnetic collapse remain unqualified.

## M2c checkpoint (2026-12-08, scoped close)

On 8 December 2026 the owner closed M2c with a scoped qualification, as was
done for F01, F02 and C01. C02 holds the scoped qualification
`openmhd-c02-regular-fixed-rigid-projected-initial-v1`. It covers the regular
fixed and rigid standing and travelling families with
`compact-cell-averages-projected-initial-v1` on one executable at
$8^3$–$64^3$. B01 is scoped to the 16 fixed and rigid wave pairs. The
deforming $8^3$ windows are archived through window 31 (standing) and window
32 (travelling) of 128. The strict C02 gate is open: the deforming families
have no ladders, and the jittered rigid travelling family was projected above
2% at $64^3$. The jittered fixed families are open too. They passed with the
residual-correction profile, but with projected-initial they were reviewed
only through $32^3$. The jittered C02 families, the remaining B01 work, C03
and the stage packets are carried forward. The four jittered $64^3$ chains
and the two B01 deforming chains were stopped on Newton with verified
checkpoints, recorded for a later resume. No threshold or gate definition
changed.
[Gate status, stopped chains and carried-forward items](galaxy/M2C_GATE_STATUS.md)

## M2c checkpoint (2026-12-07, consolidated C02 branch and gate status)

The C02 branch `arm2arm/m2c-c02-certified-advance` now contains the
averaged-screen work from `arm2arm/m2c-scaled-screen`, the C03 pilot from
`arm2arm/m2c-c03-coupled-pilot` and current `main`. It was merged as PR #78.
The B01 branch `arm2arm/m2c-b01-deforming` was then reconciled with it on a
separate branch (owner decision of 7 December 2026). Six of the twelve C02 families have passing ladders with
three different named reconstructions, so C02 has no qualified configuration
yet. The rigid jittered $64^3$ full periods run on Newton as self-submitting
segment chains (jobs 1428 and 1431 onward). The B01 deforming controller has
reached windows 29 and 30. The owner chose
`compact-cell-averages-projected-initial-v1` as the single C02 configuration,
a faster certified event path for the deforming families and a
resolution-independent preconditioner for the screened projection as the next
engineering priority.
[Gate status and what is left](galaxy/M2C_GATE_STATUS.md)

## M2c checkpoint (2026-12-04, scoped C01 qualification)

The registered periodic uniform-state suite passed six smooth trajectories,
six oblique face permutations and a 69-cell transient-face trajectory
through all 319 intervals. The complete trajectory reproduced the original
wall-time-limited prefix byte for byte. The independent topology review
measured a maximum normalized uniform-state drift of $2.97\times10^{-15}$
and a maximum relative swept-volume residual of $3.57\times10^{-15}$.
The C02 full-period wave and deforming-mesh convergence gates remain open.
[C01 scope and evidence](galaxy/M2C_C01_STAGE_REVIEW.md#scoped-c01-qualification).

## M2c checkpoint (2026-12-03, coupled 3D waves)

The regular and jittered 16³ first intervals passed independent geometry,
positivity, mean-field and conservation checks. The fixed and rigid 8³
wave comparison completed all 16 registered boost pairs. At 8³, the
standing and travelling deforming waves completed the 512- and
1,024-step refinements of their first checkpointed window. Both
256-to-512-step comparisons passed. Both original 1,024-step reviews
passed all 3,036 compulsory witnesses. The read-only collector recovered
each compact record on its original workflow. Both 512-to-1,024-step
comparisons passed. The largest scaled signed flux difference, including
the clock bound, was $2.714\times10^{-6}$ against the $10^{-4}$ limit.
Both coarse second windows independently passed all 258 intervals and
3,099 compulsory face samples. Both 514-interval refinements also passed
their independent reviews, and both 1,026-interval runs completed from the
reviewed starting checkpoints. The 1,026-interval reviews and the adjacent
refinement comparisons must pass before the third window can start.
[First refinement and provenance](../tests/reference/m2c_oblique_wave/c02-deforming-first-window-256-512-20261203/verification.json) · [Second refinement and continuation inputs](../tests/reference/m2c_oblique_wave/c02-deforming-first-window-512-1024-20261203/verification.json) · [Second-window reviews and refined releases](../tests/reference/m2c_oblique_wave/c02-deforming-second-window-coarse-20261203/verification.json) · [Both independently reviewed 514-interval trajectories](../tests/reference/m2c_oblique_wave/c02-deforming-second-window-514-20261203/verification.json)

The original compact regular fixed travelling ladder at cap $T/(16N)$ passed its
finest-three order at 2.243 and missed the 2% finest-field error gate.
The 64³ endpoint error was 2.254% with zero recorded mean-field drift.
[Retained ladder decision](../tests/reference/m2c_oblique_wave/c02-fixed-travelling-four-resolutions-20261203/verification.json)

The finest harmonic fit measured a phase lag of 0.020835 radians.
The blended face-gradient trial reduced the initial phase-rate
error on 16³, then increased the full-period error from 50.51% to
64.62% from the same initial conditions.
[Measured initial rates and complete periods](../benchmarks/m2/alfven/README.md#blended-gradients-for-the-fixed-travelling-wave)

The wide-mean and compact-jump reconstruction reduced the initial phase
rate error from 2.20483 to 0.75649 on the same initial cells. Its initial
amplitude rate stayed near −1.65. The complete period increased the
magnetic error from 50.51% to 62.94% and therefore missed its screen for
finer runs. Both the magnetic and velocity harmonics lagged further.
[Face-pair comparison and archived results](../benchmarks/m2/alfven/README.md#wide-face-mean-with-a-compact-jump)

Both fixed-wave phase replays reproduce the ordinary trajectories byte for
byte. On the compact trajectory the sampled realized phase error is
−0.31506 radians and the finite-volume target contributes −0.06631 radians.
The remaining −0.24875 radians motivates a separate residual-correction
comparison. [Complete replays and phase budget](../benchmarks/m2/alfven/README.md#phase-through-the-fixed-travelling-period)

A second application of the screened solve to the remaining target defect
passed the fixed $16^3$ full-period screen. Magnetic error fell from 50.51%
to 49.12%, and phase lag fell from 0.319 to 0.203 radians. The same build
passed the three native controls, including checkpoint replay. The
independently reviewed fixed travelling $32^3$ error fell from 9.52% to
8.55%, and phase lag fell from 0.05747 to 0.02486 radians. The independent
$64^3$ review measured 1.658% magnetic error after 1,025 steps. The regular
fixed travelling ladder passed at cap $T/(16N)$ with order 2.444. Broader
C02 accuracy and conservation gates still precede the long coupled C03
blast and vortex. [Four-resolution measurement and decision](../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/regular-fixed-travelling-ladder/verification.json) · [Independent $32^3$ harmonic fit](../tests/reference/m2c_oblique_wave/c02-residual-correction-20261203/ladder-n32/verification.json)

The same binary passed independent physical reviews for 14 $8^3$ and
12 $16^3$ endpoints, including fixed jittered standing and travelling waves
at both caps and both $8^3$ rigid jittered waves at the lower cap. On regular
$32^3$ meshes the fixed standing and rigid
travelling waves passed independent physical review and measured 3.77%
and 12.32% magnetic errors. The residual-correction standing-wave
calibration projected 8 hours 7 minutes for $64^3$ and released the
registered 12-hour case on the same binary as its three coarser runs.
[Wave matrix and provenance](../benchmarks/m2/alfven/README.md#coarse-fixed-and-rigid-wave-matrix) · [Standing-wave timing and release](../tests/reference/m2c_oblique_wave/c02-residual-standing-calibration-20261203/verification.json)

The midpoint-frozen trajectory uses a private predictor and a shared
affine path for the three physical refinements. Six REANA controls
passed for the law, private prediction, rollback, stationary output,
restart and certified event trial. State-dependent convergence and the
full moving C03 benchmarks have separate physical gates. A manufactured
27-cell slab committed the reviewed finest branch and preserved the
uniform MHD state to $6.44\times10^{-15}$. Sharing immutable endpoint
geometries removed 768 duplicate builds on the nested 1,792-step control
without changing the checkpoint or flux words in the independent replay.
[Midpoint controls and C03 reference](../benchmarks/m2/c03/README.md#state-dependent-mesh-motion)

The four finer slab cases reached the limit on materialized clouds on
their second macro step. The motion replay kept the original accepted
prefix. The independent clock reader found 124 interior nodes where
binary64 rounding splits a starting layer even though both endpoints
and the regular grid keep the layers intact.
[Midpoint temporal control and failure evidence](galaxy/MIDPOINT_FROZEN_MESH_MOTION_SPEC.md#6-uniform-slab-temporal-control)

An exhaustive clock audit found 60 continuous face keys with no rounded
geometry witness. The distinct rounded-endpoint midpoint path passed all
five independently reviewed uniform-slab refinements. The minimum lower
order was 1.99958 and the finest generator error was bounded by
$4.33783\times10^{-12}$. This closes the uniform slab slice of the
temporal validation. General state-dependent motion and coupled wave
accuracy remain open, and the original slab verdict is recorded.
[Audit, comparator and results](galaxy/MIDPOINT_FROZEN_MESH_MOTION_SPEC.md#rounded-endpoint-motion-comparator)

## M2c checkpoint (2026-12-02, scoped F02 qualification)

The named characteristic transport profile passed the 144 periodic sphere and
tube crossings and all 48 three-resolution comparisons. The 130 new native
runs have separate independent reviews, and the 14 carried results retain
their original identities. Conservative sphere orders are 3.008–3.183. All 36
tube families show strict decrease on both refinements. The scope is
periodic prescribed kinematic transport. C01 follows with six smooth
uniform trajectories and the 69-cell topology-changing trajectory.
[Scoped decision](../tests/reference/m2c_compact_fields/20261202-low-dissipation/characteristic-qualification.json) · [Original and revised campaigns](../benchmarks/m2/advection/COMPACT_FIELDS.md).

## M2c checkpoint (2026-12-02, compact-field transport)

F02 ran the 144 independent low-dissipation crossings released after PR #72.
Independent reviewers verified 25 passing tube ladders, one passing rigid regular sphere ladder and
nine failing sphere ladders. Thirteen ladders are incomplete. Eleven finest deforming evolutions
reached the two-hour walltime boundary without the registered endpoint.
Stationary replays of nine original endpoints locate the rigid sphere error
in the curl and the largest finest fixed and deforming errors in transport.
The independent spline pullback and cubic curl give orders 2.457 and 2.519
at a fractional displacement on one fixed and one prescribed-shear mesh
family. Fitting one cubic per cell raises these orders to 2.903 and 3.044 and
cuts the 32³ reconstruction time from about 35 s to 7 s. The trajectory and
full F02 sphere and tube campaign remain open.
C01 follows F02. [Campaign evidence and diagnostics](../benchmarks/m2/advection/COMPACT_FIELDS.md#measured-f02-campaign) ·
[Coupled-stage review](galaxy/M2C_C01_STAGE_REVIEW.md).

## M2c checkpoint (2026-11-30, prescribed transport validation)

The registered M02 periodic mesh-motion gate passed six shear trajectories and 54 transient-face paths. The opt-in low-dissipation F01 profile passed 57 controls and 15 complete three-resolution comparisons. Four additional Cartesian comparisons passed their separately registered roundoff diagnostic. Five finest deforming crossings reached the original walltime limit and have same-input continuations. F01 qualification remains open. [M02 scope](../tests/reference/m2_prescribed_motion/20261129-m02.json) · [F01 measurements and recovery](../benchmarks/m2/advection/LOW_DISSIPATION_POINT.md).

The F02 compact-field reference passed 28 compatibility and nine preparation controls. All 144 candidate inputs are staged. Physical release depends on F01 and precedes the full C01 topology-changing MHD run and the C02 wave campaign. [F02 scope and inputs](../benchmarks/m2/advection/COMPACT_FIELDS.md#registered-transport-profile-compatibility).

## M2c checkpoint (2026-11-29, one-box transport)

The blended upwind point profile passed 53 individual REANA controls. Two fixed-geometry probes measured 87.4% less instantaneous decay on the jittered 8³ and 16³ meshes. The paired 16³ crossing reduced normalized magnetic L1 error from 0.23352 to 0.02997. The 8³ default-profile replay reproduced the original outputs byte for byte. The 8³ blended crossing supplies the remaining endpoint for the first divergence comparison. The 32³ crossing follows only if all three original divergence measures decrease. Full F01 and the coupled M2c gates remain open. [Transport and verified measurements](../benchmarks/m2/advection/BLENDED_UPWIND_POINT.md#first-verified-crossings).

## M2c checkpoint (2026-11-28, spatial refinement of a stationary field)

The periodic double-harmonic helix with zero initial fluid velocity passed both 32³ phase comparisons. The final relative L1 error at the primary timestep was 0.522% against the stationary solution and 19.6% against a deliberately translated reference. The 8³–32³ order was 3.04. Smooth restart and both short-time helix ladders are now measured. The temporal reference, magnetic-energy accuracy, coupled topology changes, one-box transport and 3D blast and vortex have separate gates. [Measurements and replay](galaxy/M2C_STATIONARY_HELIX.md#measured-laboratory-frame-field).

## M2c checkpoint (2026-11-28, spatial refinement of the translating helix)

The separable moving-plane geometry and sparse geometric-conservation solve reached 32,768 cells. The 27- and 64-cell coupled outputs reproduced the original all-pairs reference within 6.3 × 10⁻¹⁷ in the compared columns. The final relative L1 field error on the smooth translating helix fell from 7.66% at 8³ to 0.216% at 32³. The original 512-cell predicate-budget failure is retained. Remaining physical gates include the stationary-field and predictor-order references, topology-changing exchanges, magnetic-energy transfer errors, an oblique Alfvén campaign, and the blast and vortex. [Spatial study, measurements and replay](galaxy/M2C_SPATIAL_REFINEMENT.md).

## M2c checkpoint (2026-11-28, coupled gas and magnetic timesteps)

The opt-in periodic 3D reference now advances gas and vector potential together using a shared-face curl on smooth prescribed trajectories. All five Rust regression tests and 24 physical REANA cases passed the finite-step checks. On 27 cells, four timestep-halving orders spanned 1.94–2.07. The spatial error is substantial. At initialization the 27-cell helix points almost opposite to its analytic cell-average field, and the final 64-cell relative field error is 65.9%. M2c remains open for independent physical refinement, events, restart, blast and vortex validation. [Measured outcomes, figure and archived inputs](galaxy/M2C_SMOOTH_STEP.md#measured-results).

## M2c checkpoint (2026-11-27, prescribed moving curl)

The point-curl derivative passed 10 independent REANA cases. All 18 jittered-field initialization checks exceeded the configured mean threshold. The separately named shared-face candidate passed the mean and Fourier field-error thresholds in all 42 spatial cases. All six irregular families passed the divergence-decrease test. The two regular-grid sequences failed the strict rule near roundoff. Revision 2 passed 18 fresh workflows. Its two cubic null diagnostics used at most 0.527% of the roundoff bound, and every deliberately perturbed case exceeded the bound by at least 116 times. The unequal-wave control gave decreasing nonzero divergence at every refinement. The shared-face derivative also converged at second order on five matched step sizes. Two larger steps changed the observed geometry and stencil. [Results and workflow receipts](galaxy/M2C_MOVING_CURL_RESULTS.md).

## M2c checkpoint (2026-11-27, prescribed centroid motion)

The Rust face-rate and cell-moment operator passed S-CENTROID on the registered
rotating-face, rigid, periodic and error controls. All 50 selections ran in
separate REANA workflows. A subsequent reduction checked the raw endpoint
geometries and rates against closed-form column integrals. The finite-step geometric conservation and topology gates remain open.
[Interface, figure and measured convergence](galaxy/M2C_CENTROID_RATES.md).

## M2b checkpoint (2026-11-27, static 3D operators accepted)

The owner approved revision 2 for the static periodic point curl. The quadratic curl
met the original-field order and error thresholds on all four mesh families. Both
qualified reconstructions decreased the dimensional divergence RMS on all three
irregular keys, for both face operators and imposed means. The regular analytic-null
cases passed the explicit roundoff budget. All 15 overlapping output streams matched
revision 1 byte for byte, including the raw linear fit that missed its original gate.
M2c starts with prescribed motion, centroid rates and geometric conservation.
[Decision](../tests/reference/m2b_static_operators/acceptance.json) · [Measured results and reproduction](galaxy/M2B_STATIC_OPERATORS.md).

## M2a checkpoint (2026-11-26, static geometry accepted)

The serial Rust static Voronoi reference passed the registered G00–G04
campaign. Use the frozen geometry fixtures, exact reference results and
per-case workflow records when developing the M2b spatial operators. M2c
has separate requirements for mesh motion and geometric conservation.
[Scoped M2a decision](../tests/reference/m2a_static_geometry/acceptance.json) ·
[Measured geometry and periodic contacts](galaxy/M2A_FINALIZATION_STATUS.md).

## M1 checkpoint (2026-11-22, scoped acceptance complete)

The coordinator has accepted the named iterative quadratic-Heun,
smooth-extrema, hlld-pressure configuration for the registered periodic,
single-process fixed/rigid **2.5D** reference. The immutable
[acceptance record](../tests/reference/m1_final_acceptance/acceptance.json) and
[archive guide](../tests/reference/m1_final_acceptance/README.md) define the
scope, measured tradeoffs and preserved default-profile failures. The separate
[final joint AI review](M1_FINAL_OUTPUT_ARCHIVE_REVIEW.md) found no unresolved
scientific-output/archive blocker. Root inspected its closed nine-body review
and actual reading receipts. The actual copied verifier, run from its relocated
evidence cwd with `--outer`, returned 0 on 2026-11-22 at 13:26:54 UTC; receipts
are under `results/m1_final_acceptance_execution_20261122/commands/01-outer/`.
The evidence/reviewer subpackets retain their historical false acceptance flags;
the separate coordinator record owns the scoped decision. The original failed
173-method metadata suite is preserved; all repaired 174 methods now pass.

The next work at the M1 checkpoint was to implement the static 3D halfspace geometry oracle
and the typed-units/IDs/particles/direct-Plummer/KDK reference. Each requires its
own reviewed literal fixtures, immutable preflight and per-case REANA evidence.
Full deforming 3D moving-MHD, gravity/ISM coupling and the galaxy merger remain
unaccepted. Binary defaults and the frozen M1 numerical sources are unchanged.

### Completed collection and metadata history

The fresh scientific campaign is complete: all 214 cases, all seven registered
phase check sets and all 238 raw-input identities are accounted for. The separate
[fresh scientific-output review](M1_FRESH_SCIENTIFIC_OUTPUT_REVIEW.md) supports
the unchanged fixed/rigid 2.5D candidate, including the six independent
reductions, 99 boost pairs, eight spatial gates and twelve temporal observations.
It identifies no scientific-output blocker within that scope. The final joint
review and outer closure have now completed as recorded above. Numerical sources
still match frozen `2bdcea0`; defaults and physical thresholds are unchanged.

The original 173-method metadata catalog is now fully acquired and independently
[output-reviewed](M1_METADATA_BASELINE_OUTPUT_REVIEW.md). Its actual result is
**169 passed, four errors, zero pending/incomplete**. The complete packet is
`results/m1_archive_metadata_results_20261122_attempt01/`; its 5,896 body files
and 1,730 transports are closed. Actual offline verification correctly returned
1 for the nonpassing suite. Original submission still records 172 acknowledgments
plus one uncertainty; the same-UUID case0156 recovery is separately verified.
The original acquisition/output fence is satisfied without changing these failed
results or treating masked case0010 as negative-branch coverage.

The exact independently reviewed archive-fixture, collector-runtime and
runner-runtime proposals have now been integrated into five canonical tool/test
files. Their [archive](M1_ARCHIVE_FIXTURE_PROPOSAL_REVIEW.md),
[collector](M1_COLLECTION_RUNTIME_PROPOSAL_REVIEW.md) and
[runner](M1_RUNNER_RUNTIME_PROPOSAL_REVIEW.md) source reviews remain separate
from execution evidence. The fixes use an explicitly labelled nonphysical helper
schema in the archive tests, direct Unix runtime observations in both collectors,
and a handled unlaunched failure packet for unavailable runner runtime metadata.
Production physical-verdict guards remain unchanged. Inert source enumeration
finds **29 collection + 48 archive + 97 runner = 174 prospective methods**;
these were prospective until the new import preflight resolved them. That actual
preflight now passes: workflow `openmhd-m1-final-metadata-0815bf2674ca-preflight.1`,
UUID `457632f9-7ac0-4711-891c-071f7b6854a9`, source `ebc361c`, snapshot
`0815bf2674cae890bce8f722beeaf5e5d4f3492fb2b74b14c0550b26cde6a7ad`.
It compiled 31 Python paths and resolved all 174 exact leaves, with zero test
methods executed. Root verified its ten actual transports and certificate
`4fb44de863adedd02790dc36f1e09c194a1d869eba8257e0317a6dbc0d7c256a`.
The staged catalog `results/m1_metadata_repaired_cases_20261122/plan.json`
has SHA256 `6f45f5d9c9909be2da9dfa30d0d81c04815068dec51843b19208d652af188e2d`.
All 1,219 staged files and exact per-case source/resource/certificate links pass
root release review; the 174 methods are authorized for separate REANA workflows
at 1CPU/2Gi/180-second direct-child wait each. All 174 actual methods now pass
in the complete packet below; the separate output review is recorded below. No new
test was run locally. The original offline tool
quartet and matching replay are retained under
`results/m1_metadata_original_offline_tools_20261122/` for future baseline audits.

The new generic submission is now terminal with return 0. Its original map
retains **170 acknowledgments and four uncertainties**, SHA256
`1894401cd406184f3871b86b4daa469bda2b96291c3eb73151eadccf1974deb7`;
no pending submission remains. Cases 0011, 0057 and 0070 reused their unique
created version1 UUIDs after missing-only input recovery. Case0011's first
full-name start returned 1; later post-submit state/log/input checks supported
one separately authorized UUID-only start, which returned 0. Case0163 was
absent in repeated complete exact-name/all-version observations after the
original transport settled. One explicitly authorized creation produced only
its original planned version1, UUID `ee43500a-7fa5-4be7-a9ee-cd69451521cd`;
its missing original inputs were restored and its UUID-only start returned 0.
The original uncertainty map and failed attempts were not rewritten. Recovery
receipts live under `results/m1_metadata_repaired_case_execution_20261122/`.
Root independently matched all 28 downloaded recovery inputs to their released
bytes, checked the four successful UUID-targeted start/log receipts and verified
the unchanged original submission copy. These checks establish input/recovery
identity, not test success. The subsequent actual results below establish the
passing 174-method metadata verdict; the separate output review is recorded below.

The fresh packet
`results/m1_metadata_repaired_results_parallel_20261122_attempt01/`
is closed with **174 passed, zero failed/pending/incomplete**, 5,930 body files
and 1,740 actual GET/download transport attempts. Manifest SHA256 is
`cabb77a328973c1a8c31fb7a5c853fc22b6d547706c8a9389f288b2d8fad7f84`;
summary SHA256 is
`c8e0450fe108d8b7d266ae094c40e9e864282e718058283469f9d6a7d6f18069`.
Its eight concurrent readers called unchanged reviewed per-case acquisition,
context/source fences, closure and verification functions. The source-pinned
174 REANA jobs were not repeated or changed. The earlier serial acquisition
and its separate packet were left untouched. The unchanged offline
`prepare_metadata_reana.py verify-results` returned0. Root additionally checked
6,992 existing-data relations, including every body hash and all 174 raw
one-leaf/no-error child results, with errors=[]. The actual command/log/source
receipts and report are closed under
`results/m1_metadata_repaired_parallel_acquisition_20261122/`, manifest SHA256
`380f7cb8f073f4dbc3f154487169e8082c3fc9fd560eb9e99a9139f039b42351`.
The failed original 173-case campaign, repaired-catalog uncertainty map and all
recovery attempts remain immutable. This passing consistency verdict
has now received the separate repaired 174-case output review below; it does not accept M1.

The separate [repaired metadata output review](M1_METADATA_REPAIRED_OUTPUT_REVIEW.md)
now supports closing this exact execution/output prerequisite, with no blocking
output finding. Its report SHA256 is
`1f018764a2832a4705d3e7c19543765a511d02da80f301406c8b69ee10951de3`;
the separate 931-file actual-output reading closure hashes to
`65ad25d5134124e6ec31fb518f19e5ecb333daa3c177c25a9adc73ec305e2280`.
Root read the complete report and checked 3,729 existing-data relations,
including all three retained closures and the 186 current source members,
with errors=[]. This closes the metadata prerequisite only; it accepts neither
M1 nor later galaxy components. The original failed results and recovery
history above remain unchanged.

The real final collector now returned 0, with all 13 required commands and
six new reductions in `results/m1_final_collection_20261122_attempt01/`.
Its summary records 214 cases, 238 actual inputs, 99 boost pairs, eight spatial
ladders, twelve temporal observations, twelve primary shocks and six primary
vortices, with every required independent check passing. The closed collection
manifest hashes to
`80c2963e31e2e44f821ee51c1effff2798d91e19f5c60fe2acea4532c9071591`;
summary SHA256 is
`1f75f1dfb9d065e387b60505ed0622df8a5e3281141c21e5a19243a967674ffd`.
These are new reductions on coherently captured current maps. Historical
medium/mean reports retain their original serialized run-map hashes; no old
report was relabelled to hide the later equivalent serialization.

Actual packaging returned 0 and closed
`tests/reference/m1_final_acceptance/evidence/`: 2,545 body files, 30,141,004
body bytes, manifest SHA256
`a0099a73c70a8fb782ec0309567ce4b3a6c64ad5b28309acb8ebb71b64f40934`.
The exact relocated copy under
`results/m1_final_portable_relocation_20261122_attempt01/evidence/`
passed an actual execution of its copied portable verifier from that relocated
cwd, return 0. Root checked 8,751 collection/evidence/command/source relations
and 2,553 relocation/actual-command relations, both with errors=[]. The command
receipts and executor report are under
`results/m1_final_scientific_collection_execution_20261122/`.

The final independent joint numerical-output/archive review supports these
immutable bytes, with no unresolved blocker. Its separately closed nine-body
reviewer boundary is included in the outer closure, and the coordinator's scoped
acceptance record and actual copied outer consistency pass complete M1 as stated
above. The next 3D/gravity/ISM implementation retains its own validation gates.

## Earlier final M1 continuation (2026-11-21/22, historical checkpoints)

2026-11-22 recovery: a host reboot terminated the detached driver and notifier.
The retained checkpoint had 24/24 mean and 47/48 medium cases, with no required
physical failure; medium workflow `openmhd-fu-iter-medium-1e2aacc98313-0014.1`
was still `created`. After validating all 62 expected input sizes, the same
workflow was started and finished successfully. Fresh medium 48/48 and mean
24/24 cases now pass, as does the short bounded stage. All 72 final CSVs are
byte-identical to A; fresh independent reductions pass all 36 boost pairs.
The [fresh checkpoint](../tests/reference/m1_acceptance/fresh/README.md)
retains their verified input/execution identities and exact phase records.
The full 112-wave and 30-physics plans have completed their upload/start
transport stages, and the supervisor is collecting both. Supervision uses the task-specific
login service `org.openmhd.m1-final-20261121`, which resumes the existing
immutable plans after reboot and removes its plist after confirmed coordinator
notification. No numerical sources or case thresholds changed. Live logs and
the previous state are retained under the existing tools directory, including
`recovery_20261122/` and `service_installation.json`.

Full-wave submission hit the legacy client's 300-second `run` timeout.
`driver/transport_plan.py` now resumes the same planned workflows through
authoritative status/listing checks, missing-input uploads and same-workflow
starts. It changes host transport only, preserves input hashes and keeps
eight HTTP clients without capping concurrent remote cases. The old submit
clients were stopped before the replacement service resumed; checkpoint and
host source copies are retained in `transport_recovery_20261122/`. Inspect
each plan's `transport.jsonl` and `submission.json`; do not create replacement
workflow identities for uncertain uploads.

The owner also set the [3D galaxy-merger goal](GALAXY_MERGER_PLAN.md) and
authorized parallel agents. Source/specification work for geometry, gravity/
particles and multiphase ISM proceeds independently while M1 finishes. Coupled
3D implementation remains behind its scientific prerequisite.

The geometry and gravity design/source contracts are now recorded in
`docs/galaxy/MESH_3D_SPEC.md` and `docs/galaxy/GRAVITY_PARTICLES_SPEC.md`, with
hashed primary-source inventories. The
[shared integration contract](galaxy/INTEGRATION_CONTRACT.md) reconciles their
IDs, units, force epochs, source ledgers and endpoint birth activation.
These are unimplemented designs. The candidate geometry library requires
periodic-face/normal-sign fixtures and a complete locked license audit;
moving GCL/projection and bounded magnetic boundaries need separate review.
The ISM/cooling source contracts now include the published SH03 finite-phase
equations, a complete primordial coefficient map with an explicit proposed
dielectronic-sign correction, and the exact author FG20 external-input
identity. Historical SH03 UV identity and permission for raw FG20 data
redistribution were not established. The independent review below does not
supply rate/threshold/ISM numerical evidence, which remains pending.

2026-11-22 source/design review continuation: the independent
[ISM/cooling review](galaxy/ISM_COOLING_DESIGN_REVIEW.md) supports the
transcribed source algebra but found inconsistent subcycled birth metadata.
The shared/gravity interface now preserves each actual source subinterval,
with `formation_end <= activated_at`; all packets activate atomically at
the accepted global endpoint, including their mutual potential-energy terms.
The four ISM/cooling contracts still require the review's root, domain,
tracer and private-input policies before coupled use. The
[direct-gravity source check](galaxy/G1_DIRECT_GRAVITY_REVIEW.md) supports
only units, common fixed-Plummer forces and collisionless KDK equations;
its G1 numerical/reference gates remain unexecuted and M1-dependent.

The independent [M2 design review](galaxy/MESH_3D_DESIGN_REVIEW.md) found six
blocking moving-stage issues: target-frame reduction, explicit corrector/
projection composition, centroid order, transient topology control,
magnetic/thermal and mean-flux accounting, and raw auxiliary/gauge formulas.
They require author revision before moving-MHD implementation. The first
bounded physical reference is now the
[conducting slip box](galaxy/BOUNDARY_MHD_SPEC.md), with unbounded particles
and isolated gravity; the shared/gravity contracts defer general outflow.
Its constrained boundary operators and global reflection fixture remain
unaccepted, with independent findings below. The [analytic geometry packet](galaxy/fixtures/README.md)
and [backend metadata audit](galaxy/dependency_audit/README.md) contain design
inputs/source-byte evidence only. No geometry implementation or dependency
adoption is implied; full locked distribution/license closure remains open.

The author has now replaced the old finite-endpoint moving projection in
[the revised moving-stage proposal](galaxy/MOVING_MHD_STAGE_SPEC.md), after
a manual second-order counterexample. The new covariant-rate increment
scheme requires fresh independent review, Cdot/topology/mean compatibility
evidence and the existing numerical gates; it is not an accepted algorithm.
The independent [bounded-MHD/fixture review](galaxy/BOUNDARY_MHD_DESIGN_REVIEW.md)
supports the seven analytic geometry expectation sets, but requires wall
pressure, constrained-map/adjoint consistency and a globally compatible
reflection packet to be revised. The dependency audit now retains complete
candidate grant/notice texts as well as metadata, without adopting the library.

The fresh scientific campaign now has its complete seven-phase verdict at
`results/followup_iter_verdict_20261121.json`: every registered phase check
passes, with `full_m1_accepted=false`. All 112 wave and 30 physics cases are
complete, alongside the previously completed 48 medium and 24 mean cases.
This finishes the registered 214-case physical campaign; final metadata,
collection/archive execution and separate numerical-output review still
precede M1 acceptance and scientific implementation beyond M1.

A consolidated existing-data identity checkpoint now binds all 238 consumed
raw files: 214 final snapshots, 18 physics geometries and six projected-bin
files. Every actual file matches its fresh record, previously captured fresh
receipt and historical A digest. The four phase counts are 48 medium, 24 mean,
112 wave and 54 physics inputs; no historical raw file was substituted.
The source, captured metadata and closed identity table are retained under
`results/m1_fresh_all_raw_identity_checkpoint_20261122/`; its `identity.json`
SHA256 is `83c49eaa044c6b4295d246b89f58319667956d98439c2fab5c402929f801d7d7`.
The comparison found no digest, coverage or metadata-generation mismatch.
It executes no reducer, test or evolution and does not replace the repaired
final collector's acquisition/lifecycle audit or M1 acceptance.

The complete independently reduced wave checkpoint is now
`results/independent_fresh_waves_checkpoint_20261122_0021*`: all 112 actual
snapshots are byte-identical to A, all 48 boost pairs and eight spatial
ladders pass, and no case, pair or temporal observation remains pending.
The unchanged reducer recomputed every case/pair rather than reusing a
previous reduction. Its report SHA256 is
`537d7bf7320c81c7a4d2357ebe0fb490d9b7359d0f1cfc5d02e3fe5cc453b05b`.
The last jittered v_parallel=1 comoving ladder has order
`1.9098557684340045` and finest relative B L1 `0.0008032230521219695`,
passing the unchanged `1.8`/`.02` gates. Orders across all eight ladders range
from `1.8833871072350659` to `1.9589917244221833`. All twelve temporal
comparisons are observations without an invented order gate. Exact
stager/reducer bytes and input receipts are retained with the checkpoint;
root's source/run-map/coverage and previous-103-input identity checks are in
`results/galaxy_goal_tools_20261122/waves_complete_root_receipt_20261122.json`.
Earlier immutable partial checkpoints retain transient transport failures;
no replacement workflow or historical raw-input substitution was needed.
This existing-data reduction is not the repaired final collection/archive
audit or final numerical-output review.
All thirty physics workflows are now finished. The actual complete observer
checkpoint reports all registered checks passing, no execution/observation
failure and all-terminal status. An isolated raw-input capture has 54 actual
fresh byte-verified inputs: 30 final snapshots, 18 geometry files and six
projected-bin files, all identical to A. All 53 previously captured raw inputs
are unchanged. The unchanged full 30-case independent boost reducer has now
checked all fifteen pairs and their exact partition, recorded states/budgets,
positions and volumes; every pair passes. The latest input/identity checkpoint
is `results/independent_fresh_physics_checkpoint_20261122_0010/`; full boost
inputs, exact staging/reducer sources and report are retained under
`results/independent_fresh_physics_boost_complete_20261122/`. This completes
that independent physics comparison, not the full staged-input/archive audit
or final M1 acceptance. The old frozen collector remains explicitly scoped
to actual-input identity/reducer preparation; it does not supply the repaired
final collector's metadata/lifecycle acceptance.

All twelve primary fresh shock cases are now independently reduced over
their actual rectangular geometry, using the unchanged 50-digit reference
integrator. All four reference ladders pass; the maximum norm discrepancy
with recorded measurements is `3.8163916471489756e-16`. The actual snapshots,
geometry, input hashes and reducer are retained in
`results/independent_fresh_shock_checkpoint_20261122_0001/`. Vortex ladders and
the remaining matrix still gate M1.
The latest independent vortex checkpoint, `results/independent_fresh_vortex_checkpoint_20261122_0005/`,
now reduces all six primary cases, including both fresh N256 regular cases.
Its largest norm discrepancy is `1.1102230246251565e-16`; both complete
64/128/256 ladders pass all four field checks. The jittered N256 boosted
vortex remains pending, so physics-phase completion and its fifteenth boost
pair remain unaccepted. Earlier immutable partial observations are retained.
Read-only PNG/PDF plots of this completed primary reduction are retained in
`results/m1_fresh_vortex_review_plot_20261122/`, with copied report/reducer/
plot source and a closed six-artifact hash inventory. Both renderings were
visually checked; L2 is explicitly observational. This optional figure is
outside the M1 evidence packet and supplies no new test or acceptance.

The read-only host utility
`tools/m1_evidence/prepare_final_evidence.py` is now
prepared for the final completion event. It checks terminal phase counts and
the seven-phase verdict before creating a new output directory, then calls
the unchanged strict phase verifiers and all six independent reducers. It
will read all 238 consumed raw inputs (214 final CSVs, eighteen primary
geometry files and six projected-bin files), report exact A identities,
preserve command/source/observation hashes and close its own inventory.
The original `aa3a1e1` utility's readiness guard read the actual pending plans,
returned exit 2 and created no output. The subsequent collector revisions
described below have only been source/AST inspected; readiness and
complete-input execution remain unperformed. It submits no workflows, changes
no production source and cannot accept M1. Invoke with a fresh `--output`
path after the existing service produces the final registered verdict; do
not replace the live supervisor with it. Final separate review and parent/
reviewer archive closure still follow its successful execution. The new
[archive boundary plan](M1_FINAL_ARCHIVE_PLAN.md) and tracked
[host tools](../tools/m1_evidence/README.md) prepare an immutable evidence
subpacket, a separate later reviewer boundary and final outer closure.
The packager preserves historical source bytes rather than requiring later
3D development files to stay frozen. Its complete-input/portable execution
is unperformed; no final numerical-output review, gate or M1 acceptance is inferred.

The [independent archive design review](M1_FINAL_ARCHIVE_DESIGN_REVIEW.md),
committed in `b402753`, identifies four high and four medium host-workflow
findings. The complete path must be repaired before use: wave-stage symlinks
currently leave the collection, and portable manifest/provenance/coverage
checks are incomplete. Coherent observation, transport/timeout receipts and
optimized-execution guards also need correction. These are source/metadata
findings, not M1 scientific failures; the live campaign is unchanged.
The collector repair `0398825` now materializes verified fresh wave bytes,
freezes metadata/private views and preserves command/transport failures with
redacted logs. Eighteen metadata unittest methods are written and unexecuted;
independent review and actual REANA execution remain required. The final
delivered fixture has its required workflow identity; a coordinator warning
had compared an earlier in-progress read, and no production change was needed.
The packager/portable verifier repair `ba6fa80` now binds the original
collection manifest, exact export/omission partition, actual workflow
receipts, consumed-input/report/source links, journals and nested historical
closures under `openmhd.m1-final-review-evidence.v2`. Twenty-eight ordinary
metadata unittest methods are written and unexecuted. Source/AST/hash checks
alone do not establish integrated packaging; independent source review,
collector lifecycle integration, separate REANA cases and actual complete
collection/portable execution remain required. Its future outer mode checks
sibling consistency only and makes no acceptance decision.
The independent [portable revision review](M1_PORTABLE_REVISION_REVIEW.md),
committed in `ae57045`, supports the provenance/closure repairs but requires
exact verdict/check observation semantics, physics diagnostic/history
consistency and spatial fit/error/uncertainty consistency. These are source
metadata gaps, not observed numerical failures. Its 28 tests remain unrun;
the author correction `46378c2` now connects exact phase checks to captured
mean/calibration measurements, case-dependent physics histories and consistent
spatial fits. It retains and validates the delivered `3b2c6f7` ownership
records, launcher links and nested status. The archive suite now has 48
written, unexecuted direct tests. The independent
[portable gate review](M1_PORTABLE_GATE_REVIEW.md), committed in `45328bd`,
supports all three repairs against the exact `3b2c6f7` collector baseline;
it identifies no additional blocking portable mismatch within that scope.
This is conditional source support, excluding the two later collector
failure-path repairs. Final revised collector/runner integration and actual
preflight/case/complete-path execution remain required.
The independent [collector revision review](M1_COLLECTION_REVISION_REVIEW.md),
committed in `8790fb1`, supports the wave-materialization, coherent-capture
and collector optimized-mode repairs by inspection. It identifies remaining
nested-process/interruption cleanup and early failure-envelope gaps before
complete collection. The author repair `3b2c6f7` now adds held private-session
guardians, inherited locked ownership records, coordinated cancellation and
immediate post-mkdir typed failure envelopes in both entrypoints. Uncertain
cleanup remains unfinished and requires external evidence. The exact successful
status and thirteen scientific command stages are unchanged; the collection
suite now has 24 written, unexecuted direct tests. The independent
[lifecycle review](M1_COLLECTION_LIFECYCLE_REVIEW.md), committed in `7973901`,
supports the immediate envelopes and ordinary nested cleanup but requires
two further failure-path repairs: persist cancellation/signal intent before
dispatch, and retain partial output from a timeout during interrupted
cleanup. The author correction `0bab08c` now publishes ancestry launch fences
and persistent one-shot signal intent before dispatch, and preserves the latest
cumulative timeout snapshots. All 24 prior test ASTs are unchanged; the suite
now has 29 written, unexecuted direct methods. The independent
[signal/output review](M1_COLLECTION_SIGNAL_REVIEW.md), committed in `09f782b`,
supports both repairs and their narrow `46378c2` portable compatibility within
the declared cooperative POSIX scope. It found no additional blocking source
defect; failure markers/fields are rejected before successful export. Final
coherent runner/results-collector integration and actual execution still gate
use of these tools. Neither inspection nor
these source repairs establish executed cleanup, complete collection or M1
acceptance.
The separate metadata REANA runner is source-prepared with one workflow per
unittest after an actual source/import preflight, pinned committed sources,
per-job resources and no scientific evolution. Its execution remains pending
until the repaired tools and tests are ready; it grants no physical acceptance.
Its [independent runner source review](M1_METADATA_RUNNER_DESIGN_REVIEW.md),
committed in `462dca3`, requires failure-packet, preflight-status/certificate,
process-group timeout, exact unittest identity and coherent artifact-read
repairs before use. That review inspected source only; no metadata workflow
or new test has run. The active physical campaign is unaffected.
The runner author correction `4783576` supplies strict v2 preflight/source/
payload/result validators, exact plain-TestCase leaf identities and
failure-safe eight-artifact envelopes. The subsequent `40603a0` delivery adds
the single-process, GET-only HTTPS adapter and repairs group signalling by
holding the original waitable leader's PID/starttime/PGID/SID through group
and writable-log-FD closure, before reaping. Lost authority fails cleanup.
The adapter uses certificate/hostname verification, rejects redirects and
retains exact workflow/version observations; at that delivery it had not been
exercised against the configured service. That runner suite had 83 written,
unexecuted direct methods. Independent source/primary-interface review is
now retained against the exact `40603a0` bytes, excluding later author changes:
the [transport review](M1_METADATA_TRANSPORT_REVIEW.md), committed in `ad9f509`,
supports the preflight/leaf/buffer and held-leader repairs within their stated
limits, but requires correction of the adapter's deadline claim/control.
Progressing buffered reads can exceed its claimed 120-second total plus
15-second overshoot; the observer's outer 300-second direct-process timeout
remains the operational bound. The subsequent result-collector correction and
its independent source review below disposition that historical finding.

Source inspection also identified a missing operational step after case
submission: acquisition of the eight actual per-case outputs and a strict
whole-catalog result verdict. The author correction `29a38f9` now adds
`collect-cases` and offline `verify-results`, snapshot-derived three-suite
coverage, original input/submission/certificate pins and shared-byte
deduplication. Failed/stopped acquisition is forensic only; passing rows
and preflight release still require finished observations and strict linked
outputs. The adapter deadline is now explicitly cooperative, rechecked after
buffered reads/EOF and before publication, with the mandatory 300-second
direct-adapter process timeout retained in both acquisition paths.
The runner suite has 96 written direct methods, including all 83 prior names;
together with 29 collection and 48 archive methods, the current source catalog
has 173 independent cases. Actual coverage must still derive from the frozen
snapshot. Root verified the six delivered identities, 23 retained prior files,
closed sixteen-file reading inventory and Python ASTs without imports/tests;
the source receipts remain under
`results/metadata_case_results_design_20261122/`. The independent
[metadata-results source review](M1_METADATA_RESULTS_DESIGN_REVIEW.md),
committed in `b8496c9`, now conditionally supports that exact new delta and
its collector/portable/runner interfaces. It found no new blocking source
defect within the declared cooperative process/storage contract. Its closed
69-entry reading boundary is retained under
`results/m1_metadata_results_review_20261122/`; this source assessment did
not execute tests or accept M1.
Root's separate read-only observation at 05:13/05:17 UTC verified the host's
default TLS trust and authenticated single-page list access to the existing
scientific-preflight workflow. The actual response has the expected
`items`/integer-`total`, versioned name and UUID fields; receipts, raw response
and exact observation sources are closed under
`results/m1_final_campaign_tools_20261121/api_observation_20261122_051710/`.
This did not invoke the new adapter, fetch workspace outputs, identify the
service version, execute a test/preflight or issue a certificate. A separate
05:24 UTC GET subsequently fetched that scientific workflow's runtime file:
octet-stream, attachment filename `outputs/runtime.json`, chunked transfer
without Content-Length, 2,257 bytes identical to the existing artifact and
its original manifest. The nine-file closed observation is at
`results/m1_final_campaign_tools_20261121/download_observation_20261122_052449/`.
It did not exercise the new adapter or metadata certificate/download pipeline.
At 05:51 UTC, a separate default-trust authenticated GET to the documented
`/api/you` endpoint returned the server-reported version `0.9.4`, matching
the upstream version label consulted in the transport source audit. Only
the validated version scalar was retained; the private profile response was
neither stored nor hashed. The exact observer/public specification and
projected receipts form the six-file closed boundary
`results/m1_final_campaign_tools_20261121/server_version_observation_20261122_055153/`.
This identifies a reported version, not identical deployed source bytes or
configuration, and supplies no new adapter/preflight/test/certificate evidence.
Those narrow observations did not establish the new adapter or image
capabilities. The actual metadata source/import preflight has since run:
source revision `b8496c98c85ad7339ec461deabc012f9f08c1d90`, snapshot
`4ff43e5940c51380282f6a1a0a0f0de30c45c0520dbee657e1c35c703bfbab6f`,
186 source files and 173 snapshot-derived selectors are retained in
`results/m1_archive_metadata_source_20261122/`.
Workflow `openmhd-m1-archive-metadata-4ff43e5940c5-preflight.1`, UUID
`adeedb1f-f934-4619-85d2-def4c9242c5b`, finished at 06:06:39 UTC.
Its child parsed/compiled 31 Python files and resolved/imported all 173 test
identities; no test method or scientific evolution ran. The new read-only
adapter actually acquired two finished observations and all eight outputs
through ten successful transport attempts. The retained strict certificate
is `results/m1_archive_metadata_preflight_observation_20261122/certificate.json`,
SHA256 `a95fd026c598b97145aa2fa940abc8842774aeb0b78d08848e103ec4d955d805`.

The actual interpreter was CPython 3.11.6, with optimization disabled.
The nominal private-leader/proc/writable-FD cleanup completed with the leader
held through group closure and no remaining live writers. This does not
exercise timeout, interruption or detached-writer controls. The workflow
declares one CPU and 2Gi; runtime observed a 2Gi memory limit, 16 visible CPUs
and `cpu.max=max 100000`, so hard one-CPU enforcement is not established.
The declared image digest is likewise not a runtime image attestation.
Collector `ps`/`flock`/signal-mask operations, failure/forensic paths and
nontrivial pagination/framing controls still need their registered evidence.
All 173 independent case inputs are staged in
`results/m1_archive_metadata_cases_20261122/`, each with one CPU, 2Gi and a
180-second direct-child-wait timeout. The independent
[actual preflight output review](M1_METADATA_PREFLIGHT_REVIEW.md), committed
in `95001f0`, now supports releasing these exact cases with no blocking output
or identity defect. Root checked the two review identities, its closed
414-entry reading boundary, all 186 working source identities and 1,211
staged input files. A read-only server observation found zero existing case
workflows. The unchanged generic submitter has now finished: its durable
journal registered all 173 original names before upload/start and retains
172 acknowledged submissions plus one uncertain submission. All 173 planned
names were present in the actual 09:41:34 UTC server observation. The uncertain
`-0156.1` workflow was missing only `preflight_certificate.json`; all six
existing remote files matched their original staged bytes. Root restored
that original certificate, retrieved and verified all seven remote files
against the original plan/payload, then started the same existing version 1
once. The actual before/after observations preserve UUID
`456f3101-cf1a-4b25-b391-94e7762a8de8`, changing from `created` to `queued`.
The original submission uncertainty and its hash are unchanged; no replacement
workflow, new version or passing test was inferred. The recovery's 45-file
closed packet is `results/m1_metadata_case_0156_recovery_20261122/`, manifest
SHA256 `2e0550da1c7278c0598bd4d4b1f62df74fd80c08974e9abf215356f61b418f7a`.
The missing-file upload, seven-file verification retrieval and start used the
installed SDK with enforced CA/host verification and redirects/proxies disabled.

That observation reports three failed archive-test workflows (`0011`, `0014`,
`0037`). The actual `0011` calibration test has been forensically acquired:
all eight artifacts and ten successful UUID-linked adapter transports, with
failed/version-1 before/after observations, are retained under
`results/m1_archive_metadata_failures_20261122/case_0011_attempt01/`. Its
36-file closed manifest has SHA256
`3b82232422bdec939908dfae26600aa8cfd35909bd7fe60a95bca062677350ab`.
The child records one test, one error and the exact requested source identity.
Its traceback calls the fresh-only verdict guard on unchanged historical A
verdict metadata before reaching the intended calibration mutation assertion.
Root's artifact/raw-child/source/UUID checks found no identity contradiction;
whole-catalog strict result validation is still pending. The actual `0014`
and `0037` artifacts now corroborate the same verdict-identity rejection.
A source-only fixture proposal is delivered under
`results/m1_metadata_archive_fixture_repair_20261122/`: replacement test
SHA256 `4aaa928d594dd682e51e97ab9e99ba398753a70747c544e39cad0697130f801d`.
It also addresses the masked negative-only `0010` control, keeps all 48
selectors, and now has conditional independent source support in
[the fixture proposal review](M1_ARCHIVE_FIXTURE_PROPOSAL_REVIEW.md).
That review checks the seven-phase/58-check producer schema, all 48 methods,
four changed/44 unchanged method ASTs and three actual failure packets without
executing the proposal. Root read the full report and verified both owned
document hashes and its closed 218-file reading boundary, with no identity
error. This is source support only; the proposal remains unintegrated.
Working tools and
the original source/case bytes remain frozen for the baseline collection;
production guards and physical gates are unchanged. This metadata failure
blocks final collection/escalation, not a new scientific-evolution claim.
The 09:54:43 UTC metadata observation has 90 finished, four failed, one
running, one pending and 76 queued cases, plus the then-created `0156` now
recovered above. The fourth failure is collection case `0057`,
`test_command_start_failure_has_durable_attempt_and_logs`. Its actual
one-test/one-error traceback shows `runtime_info -> platform.platform ->
uname.processor -> subprocess.check_output` reaching the patched `Popen`
before the intended journal attempt exists. Seven artifact hashes and the
three raw-child representations verify. The first acquisition retained a
failed manifest download and its partial bytes; a separate three-transport
retry retrieved that manifest without changing the original failure packet.
Both are under `results/m1_archive_metadata_failures_20261122/`, with the
root identity/causal receipt in
`results/galaxy_goal_tools_20261122/collection_actual_failure_root_diagnosis_20261122.json`.
Its source/runtime/fixture disposition remains required; no production guard,
scientific source, historical evidence or registered numerical gate changed.
The actual 10:18:35 UTC server observation now has all 173 original metadata
workflows terminal: 169 `finished`, and only `0011`, `0014`, `0037`, `0057`
`failed`. Recovered `0156.1` finished at 10:14:25 UTC with the original
submission map still unchanged. A `finished` server label is not strict child
output acceptance, particularly for the masked `0010` negative controls.
Actual read-only whole-catalog acquisition is running under
`results/m1_archive_metadata_results_20261122_attempt01/`; it preserves all
original case/source/certificate/transport identities and failed outputs.
Do not replace or relabel this original catalog or treat its unfinished
packet as closed. Keep its original acquisition tools and context frozen.

The collector's source-only runtime repair is delivered under
`results/m1_metadata_collection_runtime_repair_20261122/`: proposed collector
SHA256 `a781e4ea910038a4c1be045c2e88a06e460d6492dd7d47ac1cfc24f76b44d355`,
proposed test SHA256
`4059589b6c2077f99387af729a20f944b1d42da0140f19397d084a15507b132a`.
It replaces the unowned platform probe with explicit actual sys/Unix kernel
metadata, keeps the seven-field schema and all 29 selectors, and strengthens
the existing causal failure control. Root read its full diagnosis/diffs and
verified its 10-file closure; independent source review and actual REANA
regressions remain required. The same high-level platform call also appears
in runner `runtime_record` before its `try/finally`. This is a separately
confirmed source exposure, not another observed failing runner workflow;
its narrow probe/failure-envelope disposition is required before the next
coherent source freeze. The runner is part of the live acquisition's pinned
four-tool host set and must remain unchanged during this original collection.
Actual per-method results, whole-catalog acquisition/offline verification
and independent result review remain open. Metadata success cannot accept M1
or replace the final scientific collection, archive execution and separate
numerical-output review.

The new independent [moving-stage review](galaxy/MOVING_MHD_STAGE_DESIGN_REVIEW.md)
supports the revised conditional smooth prescribed-path ODE order, while
requiring sharper transient-event coverage/exchange/reference semantics and
all numerical gates. It does not establish spatial/mean compatibility,
state-dependent motion, bounded operators or moving-MHD acceptance. The
[author follow-up](galaxy/CURL_3D_MEAN_SPEC.md), committed in `3b9719c`, now
separates mandatory event coverage, noncancelling transient exchange and
surface/time versus centroid-rule references, with event-width-relative root
uncertainty. It also derives a separately named periodic shared-face curl
comparator and its moving mean identity. This changes B sampling to a
cell-average approximation; the raw point-LS reference remains available.
The independent [curl/event review](galaxy/CURL_EVENT_DESIGN_REVIEW.md),
committed in `5cdf51d`, supports F1–F9 algebra and E1–E5 design semantics
under their stated assumptions. It requires literal rounded-input/oracle
identities, distinct surface and centroid-rule reducer definitions, and a
stage point-versus-cell-average wording correction before those packets.
The author clarification `23b7770` now specifies the actual dyadic-input
oracle target, separate exposure reducers, sampling IDs and deterministic
periodic CPQR/kappa1 policy; new independent review and literal fixtures
remain required. F1–F9 and S1–S19 equations are unchanged.
The comparator and smooth metric-support comparison remain unadopted;
spatial, conditioning, Cdot, switching, energy/partition and physical
evidence remain pending. Mean cancellation alone proves none of those gates
or bounded/state-dependent moving MHD. The
[softened spherical-equilibrium source note](galaxy/SPHERICAL_EQUILIBRIUM_SOURCE_NOTE.md)
now supplies primary inversion references and manual center/edge derivations
for a concrete proposed G-EQUIL-SOURCE target. The independent
[equilibrium/sampling review](galaxy/EQUILIBRIUM_SAMPLING_DESIGN_REVIEW.md),
committed in `d1059b8`, supports its source algebra but requires separating
the fixed-taper Newtonian limit from the untapered Plummer control and
defining virial kinetic energy in the center-of-mass frame. Explicit DF
domains and independently frozen DF/CDF error budgets also remain required.
Numerical DF positivity/reconstruction/sampling/live evidence is pending;
no equilibrium or disk/merger result is claimed.
The author correction `d3d156d` now makes the two Newtonian controls and
DF domain explicit and uses COM-relative internal kinetic energy in the
unchanged 2% virial gate, retaining laboratory energy and actual sampled
P/L. Independent review of the new bytes and DF/CDF budgets/evidence remain
pending.

The new [axisymmetric Jeans source note](galaxy/AXISYMMETRIC_JEANS_SOURCE_NOTE.md)
records a manual radial mixed-moment derivative discrepancy in
the retained Y14 Eq.24, a reduced tilt/axis formula, and a conditional
negative-moment edge result for an untilted constant-anisotropy closure with
the proposed separable radial-only taper. It changes no selected density
or scientific gate. The [independent Jeans review](galaxy/AXISYMMETRIC_JEANS_DESIGN_REVIEW.md),
committed in `311d413`, supports these source formulas and the conditional
taper exclusion. A compatible complete rotating-galaxy density/stress/DF
prescription and numerical references remain required; no stellar or gas/MHD
equilibrium is accepted.

The author continuation `bbc2997` supplies the
[compound equilibrium source note](galaxy/COMPOUND_DISK_EQUILIBRIUM_SOURCE_NOTE.md).
It retains the proposed density, taper and softened common field, preserves
the excluded constant-anisotropy closure as a negative control, and proposes
nonnegative invariant-orbit feasibility before the selected Yurin velocity
optimization. Its local edge and whole-orbit symmetry arguments establish
neither a globally positive DF nor a stable live galaxy. Rotation, hotness,
library priors and independent numerical reference budgets remain open;
gas/nonzero-B/source equilibrium requires rebuilding all components.
Root checked the two delivered identities, 24 frozen context blobs and the
closed 45-entry reading inventory without numerical execution. The independent
[compound source review](galaxy/COMPOUND_DISK_EQUILIBRIUM_DESIGN_REVIEW.md),
committed in `8897b72`, conditionally supports the source/manual algebra while
requiring one narrow support-claim correction: zero outside stationary-measure
mass does not prove that an arbitrary generating trajectory never makes an
excursion. Maximum-excursion, invariant-support and unresolved-support checks
remain distinct. It also records that a finite bound-orbit library cannot
exactly reproduce the infinite vertical tail; tail/reference error enclosures
and continuum-limit coverage are required without changing the target.
The narrow author correction `b239407` now distinguishes stationary-measure
support from arbitrary-launch excursions and adds the finite-library tail
limitation. Root's independent source/manual inspection supports those two
corrected inferences; all eight CD equation blocks, parent targets and gates,
historical reviews and closed 20-entry revision boundary match their pinned
identities. The post-delivery inspection is retained at
`results/galaxy_goal_tools_20261122/compound_support_revision_root_review_20261122.json`;
the author-delivery labels themselves still record its then-pending inspection.
Root also verified both independent review identities and the closed 78-entry
review boundary without numerical execution.
All numerical work remains gated on M1 and component/preflight prerequisites.
Author and independent source/manual receipts are retained under
`results/galaxy_compound_disk_design_20261122/` and
`results/galaxy_compound_disk_review_20261122/` respectively.

The separate [state-dependent motion proposal](galaxy/STATE_DEPENDENT_MESH_MOTION_SPEC.md)
defines an explicit fluid/centroid-regularized velocity law, a separate
wall-relative taper and augmented Heun stages with distinct old, predicted
and corrected geometries. The corrector uses the predicted tangent metric;
GCL uses the actual corrected volume. Its manual smooth-ODE order argument
includes the velocity law's state dependence. The [independent motion review](galaxy/STATE_DEPENDENT_MOTION_DESIGN_REVIEW.md),
also committed in `311d413`, supports the conditional smooth-branch algebra
without an additional SM1–SM7 equation defect. It is unimplemented and
unexecuted, and does not replace the selected prescribed-path
profile. A predictor-only face can differ from the proposed continuous
trajectory's actual face: path-aware accepted exchange/controller design
remains an explicit blocker, alongside all spatial, bounded, gravity/source
and full merger evidence. No 3D numerical acceptance is inferred.

A separate [midpoint-predicted linear-path alternative](galaxy/MIDPOINT_FROZEN_MESH_MOTION_SPEC.md)
now specifies a private half-step velocity prediction, discarded predictor
work and recomputed physical stages sharing one frozen macro path. Its
manual smooth-ODE chain-rule derivation includes the velocity law's state
dependence. Inner controller refinements retain the same velocity/path;
outer retries recompute both. This is an unreviewed, unimplemented proposal,
not SM4–SM8 adoption or an event-coverage result: the limited controller's
short-face alias challenge and all numerical prerequisites remain open.

The proposed [IC random-address and sampling contract](galaxy/RANDOM_SAMPLING_SPEC.md)
selects a separate SHA-256/open52 stream using the existing pinned hash
primitive, explicit typed-ID/seed/purpose bytes and inverse-CDF spherical
sampling. It preserves the existing half-open SF stream. Complete official
hash/vector sources and context identities are pinned without executing
vectors or draws. The same independent review supports its address/open52
algebra within scope. Accepted DF/CDF inputs and all new REANA
hash/address/endpoint/scheduling/sampling cases remain pending; this is not
an accepted RNG or equilibrium generator.

The revised ISM/cooling policy contracts (`6d8f634`) now define finite root
and event policies, actual-subinterval atomic births and new-new GP2 terms,
passive-metal bounds and prospective private-UV handling. The revised bounded
contract (`bed56a4`) supplies physical wall shock/rarefaction pressure and
explicit vacuum rejection, fixed-geometry operator maps and a global
reflection reference. The separate
[policy review](galaxy/ISM_COOLING_POLICY_REVIEW.md) identified an entry-event
unit mismatch and an incompatible manufactured timestep ladder. The narrow
author correction `a7ef086` uses specific-energy and mass guard scales,
explicit unit/parcel representations, a shared finer ladder and an additional
heating-only level 5. The failed level-4 history bound is retained, all norms
and gates are unchanged, and discrete BE and continuum references are distinct.
This correction still needs independent review and numerical evidence.
Owner authorization for project REANA tests already exists; actual private
FG20 input/restart/artifact visibility and retention remain unverified.

The independent [bounded revision review](galaxy/BOUNDARY_MHD_REVISION_REVIEW.md),
committed in `59bc5c8`, supports W1–W5 wall-pressure algebra but finds a blocking
signed-cubic O7 kernel error: its inner cubic must use the absolute value.
Literal column scaling/conditioning and reflection-response/aperture/lag
definitions must also be frozen before the corresponding fixture packets.
The author revision `f3fa362` corrects the even O7a kernel and specifies a
QR/Frobenius convention and unit-response reflection estimator. The independent
[kernel/map revision review](galaxy/BOUNDARY_MHD_KERNEL_REVIEW.md), committed
in `9d0fd01`, supports those exact `f3fa362` source repairs and finds no new
demonstrated source blocker within its scope. Its closed 58-file reading
boundary is retained under `results/galaxy_boundary_kernel_review_20261122/`.
Only the non-evolving fixed-geometry map/wall-pressure slice is conditionally
eligible after actual M1 acceptance, independent literal-fixture review and
immutable preflight. No numerical evidence was executed. U1–U4, bounded
moving Cdot/GCL/frame and state-dependent-motion integration, gravity/source
coupling and full-duration domain controls remain unaccepted. The mesh
author's narrow ISM provenance cleanup in `3b9719c` now distinguishes the
unretained historical working copy from reproducible committed `6d8f634`.

The [independent dependency review](galaxy/MESH_DEPENDENCY_REVIEW.md) supports
the isolated candidate's license elections but found missing additive MIT
notices in glam's `ATTRIBUTION.md`. The exact attribution is now retained in
a [readable notice candidate](galaxy/dependency_audit/release_notice_candidate/THIRD_PARTY.md)
with all 33 audited packages' materials and selected source notices. Its
91 files reproduce byte-for-byte from checked archives and retained texts.
The earlier audit observations remain unchanged. The independent
[notice-repair review](galaxy/MESH_NOTICE_REVISION_REVIEW.md), committed in
`59bc5c8`, closes the missing-attribution finding and supports this intended
91-file layout. The actual integrated graph, feature unification and final
source/binary/container artifact inspection remain open; the dependency has
not been adopted.

The owner authorized continuing until M1 is finished, without asking for
routine decisions. [The final sequence](M1_FINAL_ACCEPTANCE_PLAN.md) retains
campaign A, including the measured smooth-extrema limiter tradeoff and
historical trial fraction 1. B's .95 fraction remains optional; no binary
default changes. Full M1 acceptance is still pending, not inferred from the
owner's authorization.

The [provisional final-review packet](../tests/reference/m1_acceptance/README.md)
now independently reduces A's 112 wave snapshots, all 99 registered boost
pairs, twelve primary shock cases and six primary vortex cases. All checked
norms/gates pass, with rounding-level agreement with production measurements.
It records current prescribed-flow source dependencies without asserting a
fresh full-ladder reproduction. The current source audit now distinguishes
the integrated iterative/smooth-extrema configuration from historical
cached-solve/default-limiter choices.

A fresh registered campaign is running from development source `2bdcea0`:
`openmhd-m1-final-preflight-20261121.1`, immutable snapshot SHA256
`b67ce03779a194099983b7ff07c0cafed23e9ea3a9051047492d072255e0160f`.
The preflight passes all eight commands: fmt, strict all-feature Clippy,
236 debug Rust tests, release build, 163 Python tests, 13 M0 algebra checks,
reference integrity and 245 release/all-target Rust tests. The
detached driver in `results/m1_final_campaign_tools_20261121/` waits for its
actual result before short bounded, medium + mean, precondition and full
waves + physics. It survives chat sessions, preserves same-workflow recovery
and cancels unnecessary active siblings only on a verified required failure.
Do not launch duplicate campaigns. Its source record and the submission
snapshot are retained in the provisional packet. The
[separate AI review](M1_FINAL_AI_REVIEW.md) conditionally approves the source,
historical reductions and prescribed-flow applicability, with no scientific
source blocker in the declared scope. Actual fresh physical outputs, their
independent reductions/complete input identity checks, and a final output
review remain required before acceptance. A completion notifier reads only
the existing driver's local state and wakes this coordinator Run when the
driver ends; it never duplicates workflows or accepts M1.

## Candidate solve decision (2026-11-19)

The owner made the iterative projection the candidate's standard solve. The
M1 validation candidate is now `bulk-frame-heun-quadratic-v1
--projection-screening 1 --riemann hlld-pressure --potential-limiter
smooth-extrema` without `--accelerated-projection`.

- **Evidence.** It passed every registered phase check as campaign A, and it
  reproduces the cached-solve campaign of 2026-11-14 to the solve's 1e-11
  tolerance ([evidence](../tests/reference/m1_iterative_step_campaigns/README.md)).
- **Measured cost.** In the speed-up review it was 1.05–1.28 times faster at
  N128 and N256, used 4–6 times less memory, and was two times slower in the
  small 512×4 Brio–Wu case.
- **Running it.** Use the `iter-*` plans, `run_m1_bounded.py
  --iterative-projection` and `fanout_campaign_verdict.py
  --iterative-projection` ([plan](M1_FULL_VALIDATION_PLAN.md#configuration-under-test)).
- **Unchanged.** `--accelerated-projection` and every binary default.

At that checkpoint still open: independent review, the owner's decision on the opt-in limiter,
deforming meshes (Heun is fixed/rigid only), and adoption of B's step
fraction. B's execution is complete; see its result below. Not M1 acceptance.

## Branch integration (2026-11-18)

On 2026-11-18 the owner asked to merge every unmerged branch into `main`.
Branch `arm2arm/merge-all-developments` brings in, as a development
checkpoint:

- the five `arm2arm/m1-iterative-step-campaign` commits (the iterative and
  step-fraction campaign options, declaration and comparison script); see
  [their outcome](#iterative-projection-and-step-fraction-campaigns-2026-11-1718);
- the three 2026-11-09 commits left on
  `arm2arm/m1-run-alfv-n-wave-and-field-loop-benchmarks` after #23: the
  fixed/rigid Voronoi [CT comparator](M1_CT_COMPARATOR.md), the coupled
  [CT admissibility limiter](M1_CT_POSITIVITY.md) and their evidence. Its
  Rusanov comparator flux joins main's Riemann selection as a separate flag;
  every existing caller passes `false` and is unchanged;
- the [mesh-motion visualisation](MESH_MOTION_VISUALIZATION.md) of
  `arm2arm/M0`, cherry-picked from `d059fb4`.

Those three parts merged as #28. Branch `arm2arm/merge-m0` then merges the
other 42 `arm2arm/M0` commits (2026-11-05). They are an earlier, independent
implementation of the same #7 work; main later built files with the same
names differently, and 24 files conflicted. The rule for every resolution:
main's profiles, options and output bytes stay as they were, and the
`arm2arm/M0` features are added beside them, selected only by their own
names.

- **Solver:** the six opt-in `bulk-frame-hll-*` profiles. The symmetric-fan
  A-face completion is a third `FaceCompletion` variant (`M0`'s
  `RiemannState` is main's `Intermediate`). `M0`'s quadratic module is now
  `moving_mesh::quadratic_jet`, beside main's `quadratic`. Its quadratic,
  compact, matched and projected fits are `MagneticFit::with_projection` and
  `Geometry::jet_fit`, and its centred face weights and curvature-corrected
  transport apply only to those fits; every other profile calls main's
  unchanged fit. Its signal-travel counters are computed for its profiles
  only. Its stoppable observer, `advance_with_observer`, now drives main's
  `advance_to_observed`.
- **Checkpoint/restart** with the `mhd-io` crate (`sha2`, MIT/Apache-2.0),
  the exact mesh cache and polygon output. Restart covers the eight `M0`
  profiles with default options and refuses everything else; see
  [CHECKPOINT_RESTART.md](CHECKPOINT_RESTART.md).
- **CLI:** `--checkpoint-steps`, `--restart-out`, `--resume`,
  `--stop-after-steps`, `--mesh-cache`, `--mesh-only` and `--nx` (= `--n`).
  The `M0` case names `brio` and `vortex` run the same setups as `brio-wu`
  and `orszag-tang` with `M0`'s defaults and outputs (`polygons.csv` and its
  summary fields). Restart runs use `M0`'s output loop; all other runs use
  main's.
- **Scripts:** `M0`'s versions of three add/add tools are
  `archive_m1_hll_completion.py`, `plot_m1_hll_completion.py` and
  `test_m1_hll_archive.py`, and its wave driver is `run_m1_hll_wave_loop.py`.
  Main's `run_m1_wave_loop.py` is unchanged. Main's REANA runner already
  fails a pair that passes only the alternate normalization, so `M0`'s
  relabelling of such pairs stays in `M0`'s driver.
- **Docs:** `M0`'s plan and AI review are
  [M1_HLL_COMPLETION_PLAN.md](M1_HLL_COMPLETION_PLAN.md) and
  [M1_HLL_COMPLETION_AI_REVIEW.md](M1_HLL_COMPLETION_AI_REVIEW.md). Its
  results are in [M1_IMPLEMENTATION.md](M1_IMPLEMENTATION.md),
  [M1_HLL_RESULTS.md](M1_HLL_RESULTS.md),
  [M1_MATCHED_RESULTS.md](M1_MATCHED_RESULTS.md),
  [M1_COMPACT_RESULTS.md](M1_COMPACT_RESULTS.md),
  [M1_PROJECTED_CONTROLS.md](M1_PROJECTED_CONTROLS.md) and
  [M1_WAVE_DIAGNOSTICS.md](M1_WAVE_DIAGNOSTICS.md). Its evidence is under
  `tests/reference/m1_completion` and `checkpoint_restart`. Archived review
  scripts and provenance records keep the `M0` paths. All irregular Alfvén
  ladders of those studies fail the 1.8 order gate (best 1.64).

The ported `M0` code is not the code that produced `M0`'s archived numbers;
those come from the `M0` commits, which are ancestors after this merge. No
default, profile or threshold changed. Not M1 acceptance.

**Verification on REANA (2026-11-18).** The baseline is the binary
`fc49c442…` that the #28 preflight built from main's pre-merge code.

- `openmhd-m0fix-preflight-20261118` on `d0f74e5`: all eight commands
  pass. 236 debug and 245 release Rust tests and 162 Python tests, none
  failing.
- `perf-compare-historical` on `f99683c` and again on `d0f74e5`: all seven
  historical-profile cases are bit-identical to the baseline.
- `perf-compare` on `f99683c`: all 12 campaign-configuration comparisons
  are bit-identical. They include N256, Brio-Wu and Orszag-Tang with their
  physics, geometry and shock-face files, and the iterative projection.
  `d0f74e5` changes only a test file.
- The first preflight, on `f99683c`, failed in one restart test that
  expected `polygons.csv` from a default-profile run; `d0f74e5` fixes the
  test. Records are under `results/reana_remote_m0*_20261118`.

## Standing-wave limiter controls (2026-11-13, issue #26)

Nothing below is reviewed or accepted. No gate, threshold, grid, reference or
default changed, and M1 remains unaccepted. The work was paused by the owner
on 2026-11-12 and resumed on 2026-11-13.

**Cause.** The registered controls support hypothesis H1 of the
[plan](M1_STANDING_WAVE_PLAN.md): the neighbour-extrema limiter applied to
the `A` gradients of the `b · grad(A)` transport clips smooth extrema of `A`
where fluid moves through a fixed mesh. Switching off only that limiter
(`--potential-limiter none`) raises the regular N64→N128 B L1 order from
1.643 to 1.932 and both standing ladders to **1.9590** and **1.8834** (gate
1.8; baseline 1.6591 and 1.7705). Unlimiting the primitives instead leaves
the order at 1.635 and the distortion at the potential extrema.
[Numbers, reducers and run records](../tests/reference/m1_standing_limiter/README.md).

**Candidate.** `--potential-limiter smooth-extrema` (opt-in, engineering
choice, defined in the plan) keeps the limiter and widens its bounds by a
curvature that two cells confirm.

- **Standing ladders pass the unchanged gate:** finest-three orders 1.9590
  (regular) and 1.8834 (jitter .15), all eight boost pairs pass. It
  reproduces `none` (byte-identical on the regular mesh at every resolution).
- Screens (98 workflows, all completed, no registered gate fails): 24/24
  wave and loop boost pairs at N32/64, 12/12 mean-field pairs, and the
  26-case shock/vortex screen with reference errors within .9984–1.0021 of
  the baseline.
- Measured cost: fixed-mesh loop passive errors are 3–10 % larger than the
  baseline's and the potential undershoot at the loop rim is 17–36 % larger.
  No registered gate measures this.

**Full registered sequence for this configuration: every registered phase
check passes (2026-11-14 17:35 UTC).** It was declared before execution in
[M1_FULL_VALIDATION_PLAN.md](M1_FULL_VALIDATION_PLAN.md#explicit-smooth-extrema-continuation-2026-11-13-before-execution),
which also holds the result table.

- Frozen source `7fef6e2`, snapshot SHA256 `e6f390ef…`, per-case binary
  `7544a6ab…`. 214 per-case workflows and one short-stage workflow, none
  failed or timed out.
- All eight Alfvén ladders pass (orders 1.8834–1.9590; the two that failed
  with the default limiter give 1.9590 and 1.8834). 48/48 wave and loop boost
  pairs, 12/12 mean-field pairs, 15/15 shock/vortex pairs and every
  shock/vortex gate pass. The N256 loops completed for the first time.
- Verdict, summary and run records:
  [tests/reference/m1_standing_limiter](../tests/reference/m1_standing_limiter/README.md#8-fan-out-campaign-from-the-campaign-snapshot-2026-11-13-to-14).
  Raw snapshots stay in the REANA workspaces and, locally, under
  `results/limiter_campaign_*_20261113`.
- The 162 cases shared with the earlier screens, which used another build of
  the same Rust sources, are byte-identical.
- It took 25.5 hours; N256 loops need 11.5–15.2 hours each. For the
  speed-ups that followed, see the next section.

**Open, and not the implementing assistant's to decide:** whether an opt-in
limiter that admits curvature-confirmed extrema, with its measured 3–10 %
cost on fixed-mesh loop diagnostics, becomes the M1 configuration; and
independent review. No default changed and M1 remains unaccepted. Issue #26
has not been updated. On 2026-11-17 the owner asked to push and merge these
commits, with the speed-ups below, into `main` as a development checkpoint;
that is not M1 acceptance.

How the sequence was run, for the next one: a detached driver
(`results/limiter_campaign_tools_20261113/driver_long.sh`) submitted the long
plans, finished uploads that stopped midway, checked both plans every ten
minutes from an export of the snapshot's scripts and wrote the verdict. The
check refuses to run if a `scripts/` or `benchmarks/` file differs from the
plan, so always run it from such an export
(`git archive <revision> scripts benchmarks reana | tar -x -C <dir>`). If
`/tmp/openmhd-reana-command.py` is gone, recreate the client adapter (it
reads `~/.config/openmhd/reana-p4n.json` and must redact the token).

## Result-preserving solver speed-ups (2026-11-16/17, issue #26)

The owner asked on 2026-11-15 for a review and speed-up because the N256
tests did not finish in reasonable time. Branch `arm2arm/perf-solver-speedup`
on top of `32155bc`, merged into `main` at the owner's request on 2026-11-17;
not reviewed.

- **What changed:** each geometry validated once, CFL-rejected trials stopped
  before the projection, accepted closures reused, a faster Voronoi clipping
  kernel, a flat parallel curl and transpose, per-cell pressure-blend ratios
  and parallel vector updates in the iterative projection. Every change keeps
  the floating-point operations and their order. Commits, tests and numbers:
  [tests/reference/perf_identity](../tests/reference/perf_identity/README.md).
- **How it was checked:** the REANA study `perf-compare` runs six short
  excerpts of the campaign configuration with the campaign binary `7544a6ab…`
  and with the new build; all physical outputs were byte-identical. The
  `m1-fanout-preflight` study runs the tests on the same snapshot.
- **What remains:** the cached-Cholesky solve is two thirds of the stepping
  time in the campaign configuration, and the mesh build stays superlinear
  in its fixed clip order. Neither can go faster without changing results.
- **Open, for the owner:** the iterative projection instead of the cached
  factorization (roundoff-level change), the opt-in `--trial-step-fraction`
  (every rejected trial missed the bound by less than one per cent and was
  halved), and a different mesh build order. None is adopted and each would
  need the registered matrix again.

## Iterative-projection and step-fraction campaigns (2026-11-17/18)

**Status (updated 2026-11-21).** A finished on 2026-11-18 at 10:03 UTC;
B's resumed driver finished on 2026-11-19 at 16:32 UTC. The evidence is in
[tests/reference/m1_iterative_step_campaigns](../tests/reference/m1_iterative_step_campaigns/README.md),
with A archived on 2026-11-19 and B's archive/comparison completed on
2026-11-21. Both pass all seven registered phase checks.

- **A (`iter`):** every registered phase check passes, and the eight ladder
  orders equal those of 2026-11-14. The registered reproduction measurement
  finds agreement to the projection solve's 1e-11 residual tolerance, not to
  roundoff. The largest relative differences in the named quantities are
  1.6e-9 and 1.8e-9, against the expected 1e-10. In 4 of 214 cases a
  discrete decision flips: a few HLL fallbacks, or one CFL rejection. No gate
  outcome changes. The comparison tool first matched summary lists by
  position, and A's reordered upload put its boost pairs out of order; it now
  matches rows by identity. On 2026-11-19 the owner selected A as the
  candidate's standard solve (see the decision above).
- **B (`step`):** initially stopped at 20:44 UTC on 2026-11-17, before its long
  phases. At its precondition check the result download of medium case
  0034 had failed ("REANA download failed"); 13 minutes earlier that case
  had been counted as complete. Every physical check of the phase passed;
  only `terminal_without_errors` and `every_planned_case_completed` failed.
  This is an observation failure, not a physical one. The case's workflow
  finished at 18:54 UTC with all outputs. At the owner's request B resumed
  alone at 07:58 UTC on 2026-11-19, after the result was recovered. Its
  precondition passed, and all 214 per-case workflows completed, including
  30 physics and 112 wave/loop/temporal cases. All eight Alfvén ladders pass
  (1.8834–1.9590); all 99 boost-pair evaluations pass. Against A, the
  largest named B/v L1 error change is 0.0660%, and the largest shock/vortex
  reference L1 change is 0.145%. CFL rejections fall from 463,020 to zero;
  accepted steps fall from 957,006 to 751,514. Summed case time is
  449,857 s versus A's 726,567 s, a shared-cluster observation rather than a
  controlled speed-up measurement. The 24 mean and 16 prescribed-dt temporal
  final snapshots are byte-identical to A. No registered outcome changes.
  The frozen verdict and summary reproduce exactly, and 642 files (execution
  receipt, run record and final snapshot for each case) verify against the
  downloaded artifact manifests. B's step fraction is not adopted.

The owner asked to validate options 1 and 2 of the speed-up review. Both run
through the unchanged registered phases, declared before execution in
[M1_FULL_VALIDATION_PLAN.md](M1_FULL_VALIDATION_PLAN.md#iterative-projection-and-trial-step-fraction-2026-11-17-before-execution):

- **A (`iter`):** the 2026-11-14 configuration without
  `--accelerated-projection`, so the same equations are solved by Jacobi-PCG.
  It is expected to reproduce 2026-11-14 to roundoff.
- **B (`step`):** A with `--trial-step-fraction 0.95`. This changes the step
  sequence.

Branch `arm2arm/m1-iterative-step-campaign`, frozen source `11d149f`,
snapshot `results/reana_submission_followup_20261117` (`f1fee181…`).

- A detached driver (`results/followup_campaign_tools_20261117/driver.py`)
  does three things:
  - waits for the shared preflight `openmhd-fu-preflight-20261117`;
  - runs each configuration through its short bounded stages, then the
    medium and mean plans and the precondition verdict, then the physics and
    waves plans and the final verdict;
  - writes `driver.log` and `state.json` next to itself.
- A and B stop independently. Plans are `results/followup_{iter,step}-{medium,mean,physics,waves}_20261117`
  (workflow prefix `openmhd-fu-…`). Verdicts are written to
  `results/followup_{iter,step}_{precondition,verdict}_20261117.json`.
- `driver/resume_b.py` restricted the existing driver to B. The completed
  A/B workflows need no restart. `driver/state_before_resume.json` preserves
  A's completed state and B's original failed precondition; `driver/state.json`
  is the final B-only state. The combined log retains both executions.
- It runs the case runner from the frozen export
  `results/followup_campaign_tools_20261117/frozen`, as plan hashes require.
- `scripts/compare_campaign_runs.py` measurements are archived for A and B
  against the 2026-11-13 plans `results/limiter_campaign_full-*_20261113`,
  and additionally for B against A. The post-hoc magnitude analysis separates
  named physical errors from ratios of roundoff-level component residuals.

A's iterative solve is the candidate's standard; B's trial fraction is
unadopted. Binary defaults are unchanged and this is not M1 acceptance.

## Independent REANA case execution (2026-11-11)

`scripts/reana_cases.py` now implements the owner's separate-workflow policy
for independent wave/mean/loop and shock/vortex cases. It shares the existing
case execution/measurement functions; all 66 workspace Rust/Cargo/toolchain
files remain unchanged. It verifies a matching preflight, reuses its binary,
submits cases concurrently and evaluates available pairs/ladders while other
cases run. A required failure saves its evidence before stopping unnecessary
siblings. Missing observations are not classified as physical failures.

The new `m1-fanout-preflight` passes all eight commands on REANA: format,
strict Clippy, 154 debug Rust tests, release build, 94 Python tests, M0 and
reference checks, and 163 release/all-target Rust tests. Six separate real
workflows then pass all case checks and three boost comparisons. All six final
CSVs exactly reproduce the corresponding pressure-reuse campaign outputs.
Submissions are concurrent; the backend staggers starts and up to three
workflow executions overlap. CPU hints are declared, but the observed CPU
quota remains unlimited; dedicated CPU reservation is not established.
[Frozen sources, receipts, logs, parity and resource evidence](../tests/reference/m1_pressure_campaign/fanout_execution/README.md).
An additional real timeout control verifies the stop path: the monitor saves
the triggering failure and automatically stops the running sibling after
54 seconds, before its 90-second cap. These are intentional execution-control
outcomes, not new physical failures. All submitted validation/control workflows
are terminal; no numerical job remains running from this increment.

Use `prepare_reana.py --minimal --compact-history` for new snapshots. The
private one-commit export reduced the Git bundle from 538.9 MB to 20.6 MB;
metadata retains the actual source parent, dirty status and exact file hashes.
Do not mistake the export fixture's revision for a development commit.

The monitor must remain running on an available client host for automatic
cancellation. It is not an always-on REANA service. No full matrix has been
restarted. New independent postprocessing verifies 12 existing snapshots:
at N64, reducing dt by 16 changes B by only 0.001–0.0015% of the analytic error;
the regular-mesh distortion beyond the fundamental converges at order 1.4423.
[Reproducible localisation and scope](../tests/reference/m1_pressure_campaign/standing_diagnosis/README.md).
Next numerical work should isolate limiting/spatial fluid–A reconstruction
with bounded controls. The cause is not yet established, and M1 remains open.

## Stopped pressure campaign and execution policy (2026-11-11)

The owner authorized stopping unnecessary long runs after the read-only check
found two required convergence failures. REANA confirms
`openmhd-m1-pressure-reuse-20261110.1`, UUID
`7a615758-c141-4903-a2ea-8da3094ddd58`, **stopped at 11:53:34 UTC** after
109,072 seconds. Do not restart this frozen workflow. Its raw remote workspace
is retained. Earlier instructions below to keep this workflow running are
historical.

The physics runner completed **30/30** cases and reports all its registered
gates passing; final independent review is still separate. The wave phase
completed **104/112** cases: all 64 Alfvén and 16 temporal cases, plus 24/32
loops. Eight N256 loop cases were interrupted. Two fixed-mesh standing-wave
base ladders fail the unchanged finest-three B L1 order target of 1.8:
**1.6590660064** on the regular mesh and **1.7704518931** at jitter .15.
Independent raw-CSV reduction verifies both failures; finest-grid amplitude
errors pass, which does not repair the failed orders. Full M1 remains open;
M0 retains its accepted scope.

The runner evaluates combined gates only after all futures finish, explaining
why expensive loops continued after the standing-wave ladders completed.
The next work is bounded diagnosis of the standing-wave error and execution
changes that evaluate complete pairs/ladders promptly. Do not infer the
numerical cause from the failed order alone or weaken the gate.

[Stopped status, immutable checkpoints and independent failure report](../tests/reference/m1_pressure_campaign/stopped_standing_wave/README.md)
are retained with checksums. The eight supporting local raw snapshots were
hash-verified again when archiving; the full raw workspace remains on REANA.

The owner's new scheduling instruction is **one separate REANA workflow per
independent test case, all ready cases submitted concurrently**, assuming no
aggregate CPU/resource constraint. It supersedes every older shared
24-core/64-GB limit below. Keep explicit per-job resources and prerequisite
checks; all new numerical execution stays on REANA. The existing monolithic
campaign runner has not yet been converted. See [the policy and implementation
boundary](REANA.md#current-execution-policy-2026-11-11).

## Active binary-reuse campaign (2026-11-10)

`openmhd-m1-pressure-reuse-20261110.1`, UUID
`7a615758-c141-4903-a2ea-8da3094ddd58`, starts **05:35:42 UTC** after all
26 inputs upload. Packet/export:
`results/reana_{submission,export}_m1_pressure_reuse_20261110`.
Snapshot SHA256
`00d823cc61e3ebfca3c79645625e528bf45f59e0a94967f532d74cd52b56390b`,
323 sources, actual parent **4f491de**, clean at freezing; private export
revision is only a fixture. All 70 Rust/Cargo input hashes match the previous
passing pressure candidate. The only implementation change is the execution
correction below; previous numerical failures and thresholds remain intact.

The same `m1-pressure-campaign` study runs full preflight, all five bounded
stages, mean, calibration and full matrices in a fresh workspace. The five
new Python regressions must pass before any evolution. At this checkpoint
all eight preflight commands pass: formatting, strict Clippy, 154 debug Rust
tests, release build, 85 Python tests, 13 M0 algebra checks, independent
reference verification and 163 release/all-target Rust tests. The scientific
campaign starts **05:47:05 UTC**. All five bounded stages pass in 1308.14 s,
including the 48-run medium stage in 1096.51 s. The 24-run mean ladder also
passes in 14.87 s. [Verified preflight archive](../tests/reference/m1_pressure_campaign/reuse_preflight/README.md).
All 471 short-stage raw artifacts were downloaded and verified; all 365
scientific files reproduce the preceding campaign exactly. The 106 changed
runtime/log files and new provenance are retained in the
[short-stage parity archive](../tests/reference/m1_pressure_campaign/reuse_short/README.md).
All 384 medium and 168 mean raw artifacts are also downloaded and verified;
their 288/120 scientific files exactly reproduce the preceding campaign.
Independent reductions pass all 24 medium and 12 mean pairs. The complete
bounded/mean total is 1023 verified raw artifacts and 773 identical scientific
files. [Verified bounded/mean archive](../tests/reference/m1_pressure_campaign/reuse_validation/README.md).

Both N128 calibration drivers start **06:09:08 UTC** and record
`prebuilt_binary_sha256=90d40a752e357ed6a459e828d8a48cba51eed13549229271583f89fb7384a426`,
matching the campaign binary. Neither calibration log contains a Cargo build.
The wave pair now completes and passes in 1896.65 s: relative B L1 .00316421,
independently reduced maximum normalized boost L1 2.74699e-14, peak process
RSS 667,435,008 bytes. All 16 raw files verify; the N64→N128 order is 1.841711,
an observation rather than the required finest-three fit.
[Verified wave-calibration archive](../tests/reference/m1_pressure_campaign/reuse_calibration/README.md).
The vortex also completes and passes in 2547.03 s: normalized mean-B drift
9.41954e-5 and limited-face divergence RMS .0257406. All 27 calibration raw
files verify; independent reductions and inspected gas/magnetic reference
figures are retained in that archive. Both real drivers reuse the verified
binary without invoking Cargo. Their peaks are 667,435,008 / 666,353,664 bytes.
The checked resource rule selects **10 workers × 2 threads**, with an 8-GB
reserve under the 64-GB cap. The full 30-case physics matrix starts
**06:51:35 UTC**. Monitor completed pairs, especially the N1024 column shock,
and stop on a verified required failure. Full wave/loop/temporal and final
review remain pending; M1 is still open.

Execution issue [#25 is closed](https://github.com/arm2arm/openmhd-rs-/issues/25#issuecomment-6761181555)
after its REANA regression and real concurrent-calibration requirements pass.
This is a scoped execution review by the implementing assistant, not M1
acceptance. The earlier archived full physics checkpoint has **22/30 completed**:
all 18 shocks and four N64 vortices. All state/diagnostic gates and all 11
independently reduced boost pairs pass. In particular, the formerly failing
N1024 column pair is **6.04941e-14**, against 1e-8.
[Immutable partial run map, reductions and retained finest pair](../tests/reference/m1_pressure_campaign/reuse_physics_checkpoint/README.md).
At that checkpoint eight N128/N256 vortices remain running/pending. Monitor with
`/tmp/monitor_reuse_physics.py` after downloading the latest physics run map;
it downloads completed final snapshots and checks all currently complete pairs.
Its `results/reana_remote_m1_pressure_reuse_20261110/physics_pair_checkpoint.json`
is a mutable monitoring report, distinct from the committed partial archive.

While the finer vortices run, the completed primary shock-reference subset
is independently verified using 50-digit decimal prefix integrals over
rectangles derived from raw face planes, without importing production
polygon clipping or error routines. All 12 regular/column cases and four
base/boost reference ladders pass; maximum L1/L2 disagreement with production
is **4.30212e-16**. The self-contained archive reproduces every observation
and retains an inspected profile/refinement figure.
[Independent primary shock-reference evidence](../tests/reference/m1_pressure_campaign/reuse_shock_reference/README.md).
All 224 per-run raw artifacts for the first 22 physics cases are downloaded
and hash verified locally. This still does not accept the incomplete full
physics stage or M1. Keep the same REANA workflow running unless a required
failure is verified; no numerical source changed during this postprocessing.
The old `openmhd-m1-pressure-campaign-20261110.1` remains stopped. Only this
new compute workflow is active, within 24 aggregate worker cores / 64 GB.

The next checkpoint has **23/30 completed**: the N128 regular rest-frame vortex
finishes in 2192.08 s and passes its state/diagnostic checks. All 235 raw files
for those 23 cases verify. An independent raw-face rectangle/interval reduction
checks the N64 base/boost and N128 base vortex reference bins and norms; maximum
L1/L2 disagreement with production is **2.77556e-17**. The N64→N128 base errors
fall from .05626/.11460/.09506/.08505 to .02247/.04761/.04098/.03426 for
rho/p/Bx/By. Both primary refinement ladders remain pending because the finest
N256 cases are absent. The self-contained archive reproduces every measurement,
and its gas/magnetic figures have been inspected.
[Independent partial vortex-reference evidence and plots](../tests/reference/m1_pressure_campaign/reuse_vortex_reference/README.md).
Seven finer vortex cases and the full wave/loop/temporal phase remain pending.
No required failure has been observed; keep the same workflow running.

The next live checkpoint reaches **24/30**: N128 regular boost completes in
2440.86 s and independently passes its pair at **1.51895e-14**. All 12 completed
pairs and 24 state/diagnostic records pass. Six finer vortex cases remain.
The committed vortex-reference archive above deliberately retains its earlier
23-record checkpoint; do not overwrite its immutable run map.

The [#21 disposition review](../tests/reference/m1_mesh_symmetry/disposition_review/README.md)
is complete: historical operator/rank archives verify, the bound/gauge/source
interpretation is reviewed and the existing owner-approved Bx amendment has
passing full primary shock evidence. This supports scoped issue closure,
not full M1 acceptance. [#21 is closed](https://github.com/arm2arm/openmhd-rs-/issues/21#issuecomment-6761865379)
at 07:42:20 UTC after that review is committed/pushed. The review is by the
implementing assistant; #20's default planar pressure failure remains visible
and unresolved.

The live physics map then reaches **25/30**: N128 planar-jitter base completes
in 3276.70 s, with normalized mean-B drift 9.41954e-5 and limited-face divergence
RMS .0257406, both passing. Its boost sibling and the four N256 vortices remain
pending. The complete wave phase has not started.

For that later phase, the [incremental independent wave monitor](../tests/reference/m1_pressure_campaign/wave_monitor/README.md)
is prepared and measured against the actual 48 medium and two calibration
snapshots. It checks analytic errors, both boost normalizations, recorded
history gates and file hashes without importing production reducers. All
25 existing pairs agree; incomplete spatial ladders remain pending. Cached
case/pair reductions recheck snapshot hashes and avoid repeated CSV work.
Full spatial/temporal branches still await the complete physical wave data.
After downloading its run map, manifest and completed final CSVs, invoke the
documented command; investigate a verified required failure and stop the same
workflow, without interpreting missing observations as execution failures.

The **complete N128 checkpoint reaches 26/30** and all 13 independently
reduced boost pairs pass. N128 jitter boost takes 3566.52 s; its pair is
1.40549e-14. All four N128 final-state reductions and all four regular N64/N128
reference cases verify. All 268 raw files and 73 phase source dependencies
verify. The two-thread N128 jittered base case reproduces all nine scientific
files from its eight-thread calibration exactly; timing/log differences are
retained. A compensated-sum postprocessing check resolves a dot-product
roundoff discrepancy without any solver or threshold change.
[Immutable complete N128 checkpoint and reproduction](../tests/reference/m1_pressure_campaign/reuse_n128_physics/README.md).
Only four N256 vortices remain in physics; full wave/loop/temporal still waits
for the entire physics gate. Keep the same live workflow running. This is
not full physics or M1 acceptance.

Download root `results/reana_remote_m1_pressure_reuse_20261110`. Monitor
`outputs/execution.json`, `outputs/logs/00.log`–`08.log` and
`source/results/reana_m1-campaign/campaign.json`. In Python test logs, the new
mocked calibration-failure test intentionally emits failed/cancelled phase
messages; distinguish that regression from the actual scientific campaign.
No gate or issue is closed until the required evidence passes. Keep the
active M0/M1 goal intact.

## Calibration execution correction (2026-11-10, issue #25)

[Issue #25](https://github.com/arm2arm/openmhd-rs-/issues/25) records the
shared-target calibration build failure below. The correction introduces
`--reuse-binary-sha256` in the wave/physics drivers. When explicitly supplied,
the existing preflight executable must exist and match that digest; Cargo
is not invoked. Standalone default builds keep the original command. The
campaign supplies the frozen binary digest to mean, both calibration drivers
and full physics/waves; provenance records the reuse choice.

Calibration futures are inspected as they finish. A failed return, missing
measurement or failed scientific check cancels the sibling process group,
including descendants. Both failed/cancelled outcomes remain in the campaign
record. The default bounded stage timeout behaviour is retained.

Five new Python regressions cover correct/missing/wrong/malformed reuse,
standalone build compatibility, campaign failure propagation/provenance and
real Linux descendant-process cancellation. At implementation time these
were unexecuted; all tests must run on REANA. Static inspection confirms unchanged Rust/Cargo
inputs and unchanged measurement/configuration/nested evolution-worker
functions. This is an orchestration correction, not a new numerical method.
The fresh campaign above subsequently passes all five new regressions as
part of its 85-test Python suite. Actual concurrent calibration remains pending.

The fresh `m1-pressure-campaign` packet above now runs the unchanged
acceptance sequence on REANA. Keep the old workflow stopped;
do not reuse an incomplete calibration as a pass or silently omit gates.

## Pressure-blend campaign checkpoint (2026-11-10)

`openmhd-m1-pressure-campaign-20261110.1`, UUID
`b04502aa-c906-4efa-9333-7f2649a28757`, started **04:39:05 UTC** after all
26 inputs uploaded. Packet/export:
`results/reana_{submission,export}_m1_pressure_campaign_20261110`.
Snapshot SHA256
`de65afe4f1920ec3a6db0535f904d48112227ce1fc57324fe604b3fbaf8b5c95`,
321 source files, actual parent `d1127f2`; private export revision is a fixture.
The only dirty file at freezing is `scripts/prepare_reana.py`, adding the new
campaign evidence directory to future minimal-export omissions. Relative to
the passing focused snapshot, only docs, the plotting script and that packaging
list differ. **Every Rust source and Cargo input is unchanged.**

The focused comparison below passes and its verified archive is committed.
This campaign runs full workspace/M0 checks, five bounded stages, the 24-run
mean ladder, N128 wave/vortex calibration, 30 full physics cases and the 112-run
wave/loop/temporal matrix. It uses explicit `hlld-pressure` throughout the
candidate; historical literal controls stay HLLD. Every phase must pass before
escalation. All thresholds, grids, times and caps remain as preregistered.
At most 24 aggregate worker cores / 64 GB; calibration determines the full
worker count from measured memory. Stop unnecessary long work at a verified
required-gate failure. No other compute workflow is active.

Monitor authoritative REANA status, `outputs/execution.json`,
`outputs/logs/00.log` through `08.log`, and
`source/results/reana_m1-campaign/campaign.json` with per-stage results.
Download root `results/reana_remote_m1_pressure_campaign_20261110`.
Final `outputs/artifacts.sha256.json` and the compact
`outputs/m1-pressure-campaign-measurements.tar.gz` appear on wrapper exit.
Do not restart or mutate the frozen packet. All eight preflight commands pass:
format, strict Clippy, 154 debug Rust tests, release build, 80 Python tests,
13 M0 algebra checks, independent reference verification and 163 release/all-target
Rust tests. [Verified preflight archive](../tests/reference/m1_pressure_campaign/preflight/README.md).
The scientific campaign starts at **04:51:22 UTC**. All four short stages
pass: 51 completed evolutions (49 candidate and two literal column controls),
with two literal planar pressure failures retained. All 471 raw artifacts
are hash verified; the [short-stage archive and plot](../tests/reference/m1_pressure_campaign/short/README.md)
include independent wave, vortex-norm, boost and final-budget reductions.
Short magnetic/velocity orders range 1.918–1.952 / 1.907–2.038. N32 vortex
diagnostics pass; N16 jittered mean-field drift .0016708 remains a failed
coarse diagnostic under the registered finest-quick-grid rule.
The 48-case N32/64 t=1 medium stage passes all 24 boost pairs, state and
budget checks in 1073.24 seconds. The complete five-stage bounded gate passes:
99 completed evolutions plus two expected literal planar failures. The
24-run mean-field ladder also passes all 12 pairs and four candidate refinement
rows, with maximum transformed component error 1.04361e-14.
[Verified medium/mean results and independent reductions](../tests/reference/m1_pressure_campaign/README.md).

**Stopped at 05:22:00 UTC:** the wave-calibration Cargo build exits 101 while
removing missing faer-traits/gemm rlibs during concurrent shared-target builds.
No calibration waves run. The vortex build succeeds with the same binary but
its evolution is interrupted by the stop. Its partial result is not accepted.
The campaign waits for both futures before checking failure, so it could not
advance and was stopped explicitly. No full physics or full wave matrix starts.
The [failure archive](../tests/reference/m1_pressure_campaign/calibration_build_failure/)
retains logs, failed memory record, partial vortex provenance and terminal status.
Running JSON checkpoints are historical, not authoritative workflow status.

Next fix hash-validated binary reuse in concurrent drivers and calibration
sibling cancellation, then test on REANA before a fresh complete campaign.
No Rust numerical change or threshold change is warranted by this build error.
M0 remains accepted; M1/#7/#19–#22/#24 remain open. No compute workflow remains
active after this stop.

## Passing focused pressure-blend comparison (2026-11-10)

`openmhd-m1-pressure-blend-20261110.2`, UUID
`976c4360-a91b-4a5c-842a-01c997ff82c5`, finished **04:31:45 UTC** after
741 seconds. Snapshot
`85cbaf2025f591ee989c59a33c4c5db5b3a212ef7fe6dd5c95feb5649760ad89`;
321 sources, actual parent `c0265ee`, private export revision is a fixture.
All 224 artifacts and 28 uploads verify. All 169 archived executable/config
files match published commit **144ac35** exactly. Format, strict Clippy,
163 release/all-target Rust tests, 80 Python tests and M0 checks pass.
All tests/evolutions ran on REANA, at most 16 worker cores / 16 GB.

All 24 evolutions finish; **all 96 historical HLLD/HLL files match**.
The eight `hlld-pressure-blend-v1` candidates and four boost pairs pass.
Column shock boost maximum L1 is **6.049405107e-14**, limit 1e-8;
regular shock is **5.619539122e-14**. Regular/jitter N32 vortex normalized
limited-face divergence maxima are **.06846058 / .07301384**, limit .1.
All positivity, budgets, mean-field, shock reference/Bx/seam checks pass.
Column base/boost vx row ranges are 1.87642e-12 / 8.42881e-13.
The original HLLD column failure and global-HLL vortex failure stay visible.
[Verified exact source/results, independent reductions and inspected plot](../tests/reference/m1_column_boost/pressure_blend/README.md).
The earlier strict-Clippy-only failure is preserved separately below.

Next run the unchanged complete sequence with `m1-pressure-campaign`:
workspace/M0 checks, five bounded stages, mean-field ladder, N128 calibration,
full 30-run physics ladder, then 112-run wave/loop/temporal matrix. Each phase
must pass before escalation. Use at most 24 aggregate cores / 64 GB, with
registered case caps and memory-based workers. Numerical source is unchanged
since the focused pass. At this checkpoint no workflow is active; the new
campaign is being prepared. Do not close M1 or claim general invariance yet.

## Pressure-blend implementation and failed preflight (2026-11-10)

The [registered pressure-weighted HLLD/HLL blend](M1_PRESSURE_BLEND_PLAN.md)
is implemented as `hlld-pressure-blend-v1`, with seven new Rust tests and two
Python tests. It blends the complete fluid/induction vector using the fixed
cubed neighbouring gas-pressure ratio; no shock-only theta correction is
combined with it. The earlier numerical paths remain separate. All numerical
tests/evolutions must run only on REANA.

First workflow `openmhd-m1-pressure-blend-20261110.1`, UUID
`e6315eaf-fc64-4a78-9d0f-2c7b84c3c33d`, ran **04:11:35–04:15:40 UTC**.
Snapshot `beda7bd90d04dfef8e004bf06030c173c18ffd75bdebb69a95a1569e35d64daa`,
321 sources, actual parent `c0265ee`. Formatting passed; strict Clippy failed
on `needless_range_loop` in the new covariance test. **No simulations ran.**
[Verified failed preflight](../tests/reference/m1_column_boost/pressure_blend_preflight/README.md).
The test-only loop is corrected using `enumerate`, without numerical changes.
A fresh v2 packet is being prepared; never restart the failed immutable packet.

The current source also prepares conditional `m1-pressure-campaign` routing
for the unchanged full sequence. It is not submitted unless all focused gates
pass. Require the 24-case shock/vortex comparison to preserve all 96 HLLD/HLL
control hashes and pass every candidate gate. Eight two-thread workers,
16 GB, 600 seconds per case. New observations use rest-frame shock windows
and `omega` metadata; the original shock-only archive remains untouched.
This failed-preflight record and the test-loop correction are retained together
with the implementation; the newer run .2 is described above.

## Completed failed shock-only HLLD trial (2026-11-10)

`openmhd-m1-shock-sensor-20261110.1`, UUID
`443effc9-4179-46ba-97d0-e27ca17e21c2`, finished **04:00:01 UTC**, 756 s.
Snapshot `2a8cadb08e98a2368ab48414a3e80ab780920f60b25bbaba0c63af33c374e969`,
315 source files, actual parent `8f48a08`; private export revision is a fixture.
All 28 inputs and 224 output artifacts verify. Format, strict Clippy,
156 release/all-target Rust tests, 78 Python tests and M0 checks pass.
All 24 focused evolutions finish; **all 96 historical HLLD/HLL files match**.
All tests/evolutions ran on REANA, at most 16 worker cores / 16 GB.

The new `hlld-shock-sensor-v1` passes both vortex diagnostics but fails the
column shock boost at **7.503948931e-6**, limit 1e-8. It is active but does not
remove the row instability. No long campaign was started. The workflow's
finished status is not scientific acceptance. [Exact source/results archive,
independent reductions and inspected plot](../tests/reference/m1_column_boost/shock_sensor/README.md).
The first remote face-window report used absolute x for boosted states;
archived independent reductions correct only that observation to rest-frame x.
No gate depends on this reporting error.

The next hypothesis is the [registered pressure-weighted HLLD/HLL blend](M1_PRESSURE_BLEND_PLAN.md).
This is an explicitly new MHD engineering extension, using the published
pressure ratio exponent three without tuning. Implement/test it separately;
require historical controls and both shock/vortex gates before escalation.
No workflow is active at this checkpoint. M0 remains accepted, M1/#24 open.

## HLL campaign failure checkpoint (2026-11-10)

`openmhd-m1-hll-campaign-20261110.1` started **03:06:16 UTC**, UUID
`f32fda39-1696-4fe2-8950-54e4ec10fd55`. Frozen packet
`results/reana_submission_m1_hll_campaign_20261110`, snapshot SHA256
`cf55c78de31a305bb06f0059e7a347cfe5c6563bcfcf64bba023b64932a067b4`;
307 source files, all 26 remote input names/sizes verified before start.
Preparation independently verifies input hashes. Actual source parent
`8d53b79`; the private export revision is a build/provenance fixture.
The Rust numerical source is unchanged from the passing HLL shock comparison.
Runner changes propagate and validate the explicit HLL choice, including four
new configuration/provenance tests. No new tests or evolutions run locally.

Preflight completes at approximately **03:19:16 UTC**: format, strict Clippy,
139 debug Rust tests, 148 release/all-target Rust tests, 76 Python tests,
13 M0 algebra tests and independent M0 reference checks pass.
[Verified preflight archive](../tests/reference/m1_hll_campaign/preflight/README.md)
retains all eight logs, the full snapshot manifest and 163 exact source/config
files; all 307 frozen source files and upload hashes verify. The first bounded
short-shock, symmetry and short-wave stages pass in 61.45 / 40.40 / 70.66
seconds. The coarse physics stage fails after 78.85 seconds: regular N32
vortex normalized limited-face divergence is .385293086709, limit .1.
All 20 physics evolutions finish with passing positivity, budgets and boost
pairs. The medium and every later phase never start. REANA ends **failed at
03:23:35 UTC** (1039 seconds). No workflow remained active at that checkpoint.
[Preserved failure, independent reduction and plot](../tests/reference/m1_hll_campaign/bounded_failure/README.md).
Two weak-field cells account for 98.35% of the squared normalized error;
dimensional divergence RMS is actually lower than HLLD. This is not permission
to change the diagnostic or claim a pass. Global HLL is not adopted.

Next implement and test the [prospective HLLD shock-sensor comparison](M1_SHOCK_SENSOR_PLAN.md).
It uses Minoshima–Miyoshi's published transverse-compression pressure-jump
correction with an explicitly documented Voronoi extension, not global HLL
or a relaxed divergence denominator. At this historical checkpoint the plan had not been implemented or executed;
see the newer failed-trial record above. Preserve existing numerical paths and require
exact historical HLLD/HLL controls plus both shock and vortex gates.

The `m1-hll-campaign` study executes workspace/M0 checks, all five bounded
stages, the 24-run mean-field ladder, N128 wave/vortex calibration, the 30-run
full physics ladder and the 112-run wave/loop/temporal matrix. Each phase must
pass before escalation. All numerical thresholds, grids, physical times and
resource/case limits remain as [registered](M1_FULL_VALIDATION_PLAN.md#explicit-hll-continuation-2026-11-10-before-campaign-execution).
At most 24 aggregate worker cores / 64 GB were permitted.

Monitor authoritative workflow status, `outputs/execution.json`,
`outputs/logs/00.log` through `08.log`, and
`source/results/reana_m1-campaign/campaign.json` with per-stage records.
Download root: `results/reana_remote_m1_hll_campaign_20261110`.
The wrapper exports compact results and an artifact hash manifest on exit;
all 13 final output artifacts now verify.
Do not mutate or restart the frozen packet. Stop unnecessary long work at a
verified required-gate failure. M0 remains accepted; M1 and #24 remain open.

## Completed HLL shock comparator (2026-11-10, #24)

`openmhd-m1-hll-shock-20261110.1` started **02:34:02 UTC**, UUID
`b689d692-63c5-40cb-9026-b338872346b2`. Frozen packet
`results/reana_submission_m1_hll_shock_20261110`, SHA256
`20c103fef9facca21884aed961dd7349997555492ebac9607f88e059daf4ff9c`;
305 source files, all 28 uploads successful. Actual parent `cac0088`.
At most eight two-thread simulations (16 worker cores), 16-GB job memory,
600-second case limits and 900-second per-command limits. The workflow finished **02:43:56 UTC** (594 s). No workflow remained active at that checkpoint.
All tests/evolutions ran on REANA.

Opt-in `--riemann hll` selects the existing two-wave formula explicitly with
separate `hll-comparator-v1` metadata and no fallback-count conflation. Default
HLLD and historical wrapper APIs retain their arithmetic. The comparison has
four original nx1024 regular/column base/boost HLLD controls requiring 24
byte-identical scientific files, plus four matching HLL trials. It measures
positivity, budgets, Bx/seam, original reference errors and 1e-8 boost gates,
with accepted-step row-mode observations. Success is not full M1 acceptance.
New algebra/covariance and derivative-symbol tests run in the full preflight.

Monitor `outputs/hll_execution.json`, `outputs/check_07.log`,
`source/results/hll_shock_probe/report.json` and authoritative workflow status.
The final `outputs/hll_artifacts.sha256.json` covers all artifacts. Download
root: `results/reana_remote_m1_hll_shock_20261110`. The wrapper's opening
"no-evolution" wording is a copied docstring typo in the immutable packet;
this study explicitly executes eight bounded shock evolutions. The working
wrapper corrects only that comment; its frozen bytes remain in the archive.

All eight complete in 131.92–172.59 s. Format, strict Clippy, 148 release/all-target
Rust tests, 72 Python tests and M0 checks pass. **All 24 HLLD control files are
byte-identical** to the original failure; the HLLD column boost still fails at
5.818394374e-6. The explicit HLL column pair passes at **9.589525564e-14**;
regular HLL passes at **6.836139727e-13**. All four HLL cases pass positivity,
conservation, Bx/seam and original finest-grid reference limits. Final column
row-to-row vx ranges are 1.27701e-12 / 7.46736e-13 (base/boost), compared with
.001680084 / .002194238 for HLLD. This is a strong bounded remedy, not full
M1 acceptance or proof that one HLLD term alone causes the instability.
Next promote the explicitly labelled HLL configuration into the unchanged
bounded wave/loop/shock/vortex suite, then calibration and full gates only
if it passes. HLL's accuracy cost must be measured. Keep the HLLD/default
profiles and failed evidence intact; do not close M1 or #24 yet.

## Uniform response checkpoint (2026-11-10, #24)

`openmhd-m1-transverse-symbol-20261110.1` finished at 02:24:18 UTC (425 s),
UUID `8e21b7ea-c053-41a6-9461-25286b170419`. Frozen packet
`results/reana_submission_m1_transverse_symbol_20261110`, snapshot SHA256
`6a70c0c542ae41773d9d49adc53460b9238119972a727df8a33cfe08335e373c`.
All 96 no-evolution uniform/unlimited probes complete; format, strict Clippy,
146 release Rust tests, 72 Python tests and M0 checks pass. All 204 artifacts
and 303 frozen source files verify. No resolved positive screened eigenmode
in the sampled states/wavelengths; this does not explain or repair the limited
nonlinear shock. The unprojected stationary short-mode control grows.
[Full data/source archive](../tests/reference/m1_column_boost/uniform_symbol/README.md).
The next bounded comparator is explicit two-wave HLL versus unchanged HLLD,
using the original four nx1024 shock cases and unchanged gates. It is not
adopted as a fix. M0 remains accepted; M1/#24 remain open.

## Acceptance campaign checkpoint (2026-11-10)

Current branch: `arm2arm/m1-require-bounded-shock-wave-and-boost-regressi`.
M0 #1/#2 are accepted and closed; #7 and #19–#22 remain open. The owner
requests continuing through genuine acceptance on REANA, within 24 total
cores / 64 GB. Old execution holds below are historical, not current.

**Stopped after a verified required-gate failure at 01:16:53 UTC:**
`openmhd-m1-reporting-campaign-20261110.1`, UUID
`01947a14-a507-4384-a4ca-9533395d08e8`, started **2026-11-09 23:52:22 UTC**.
Frozen submission: `results/reana_submission_m1_reporting_campaign_20261110_v2`,
snapshot SHA256 `b102b766bc5b8e116811924f977e923e097c7ec3cf351647fae3bd2c8c46de04`.
All 391 uploads succeeded before start. This is an exact source snapshot over
`9ce5304`, including the reporting correction and resource allocation below.
It reruns workspace/M0 checks, 20 metadata-parity evolutions, then bounded,
mean-field, calibration and full gates. Do not mutate or restart that snapshot.
Monitor `outputs/execution.json`, `source/results/reana_projection-metadata/report.json`,
and `source/results/reana_m1-campaign/campaign.json` with per-phase run records.
The reporting correction is committed as `9e99b74`; resource allocation is
`cb70b85` (only a clarified help string differs from the executed runner).
Format, strict Clippy, **135 debug Rust / 143 release Rust / 66 Python tests**,
M0 algebra/reference checks and **20/20 reporting evolutions** pass. All ten
comparisons preserve scientific files and every remaining summary field.
All five bounded stages pass, including the 48-case medium wave/loop suite
(1061.49 s). The 24-run nonuniform mean-field suite also completes with all
12 boost pairs passing (56.9 s). **All N128 calibration checks pass**:
both wave frames pass at t=1 (1745.37 / 1915.21 s), with relative B L1
.003164125 and maximum normalized boost residual 2.69922e-14. The vortex
completes at t=.5 in 2574.25 s: normalized mean-B drift .000137274 and
limited-face divergence RMS .0361845 both pass, with positive states and
conserved budgets. Each case used eight threads. Wave peak process RSS is
667,623,424 bytes, vortex 665,624,576. All 24 raw files and exact source hashes verify;
see the [calibration archive](../tests/reference/m1_reana_calibration/README.md).
The matching N64→N128 order is 1.841645, a two-grid diagnostic that does not
replace the full N64/128/256 gate. The full 30-case physics matrix ran
from about **01:10:36 UTC**, with ten workers and two threads per case. The
8× N128 memory forecast and 8-GB reserve determine this allocation within
24 cores / 64 GB. It was stopped with 20/30 runs complete after the N1024
column-jitter Brio boost pair failed: maximum normalized L1 5.81839e-6 versus
1e-8. All 18 Brio runs and two N64 regular vortices completed with passing
state/diagnostic checks. Eight other Brio boost pairs and the completed vortex
pair pass; the regular and column Brio reference/refinement gates pass.
The 112-case wave/temporal matrix never started. Preserve the partial records;
forced-stop campaign JSON can still say running. See the
[new failure evidence](../tests/reference/m1_column_boost/README.md).

**Completed bounded reproduction:** `openmhd-m1-column-repro-20261110.1`, UUID
`1f6ce890-5340-4842-989c-049b780aaddb`, started 01:25:37 and finished
01:28:23 UTC. Frozen packet:
`results/reana_submission_m1_column_repro_20261110`, snapshot SHA256
`65c556d30ed5f171ed608c6fe22c7c26eb2edf1097c84231360e9bf2185ce800`.
All ten uploads succeeded. Four N1024 regular/column base/boost cases use
the exact original Linux binary, SHA256
`ac3e8e895624f80e02e25fb0794c69b1f2a1e2162b697db812b4d46128b8648c`,
two threads each, 8-GB job memory and 600-second case limits. It requires
scientific-file parity with the original cases and reproduces the known
pass/failure pattern. All four cases complete in 124.87–155.06 s; all 24
scientific-file comparisons match byte for byte. The regular pair passes
at 5.70035e-11; columns reproduce 5.81839e-6. A successful reproduction is
not physical acceptance. No compute workflow remains active at this checkpoint.
No solver change has been made for this failure yet. Alternating-row errors
are measured; the responsible operator and mechanism remain to be isolated.
Next: add bounded observation of transverse-mode growth without changing
timesteps, then isolate reconstruction/fluid-flux/curl/projection contributions.
Run all new tests and evolutions on REANA. Do not restart the full matrix
while this required boost regression fails.

### Active bounded row-mode diagnosis (2026-11-10, #24)

The original failure/reproduction packet is committed and pushed as `411d917`.
New bug [#24](https://github.com/arm2arm/openmhd-rs-/issues/24) and a parent
[#7 update](https://github.com/arm2arm/openmhd-rs-/issues/7#issuecomment-6756435422)
record the failed gate. No numerical correction has been claimed.

Two immutable diagnostic workflows were submitted and both are now finished. Their
overlap used at most 16 worker threads / 32 GB. Each has four original nx1024 regular/column
base/boost cases, two threads per case, 600-second case limits, and requires
all 24 original scientific files to remain byte-identical. Their instrumented
sources are separately hash pinned; private source-export commits are only
build/provenance fixtures, not the repository's real revision (`411d917`).

- Snapshot-only: `openmhd-m1-column-trace-20261110.1`, UUID
  `c4ad247d-9fb4-438f-8387-92bcf7edd1bc`, started **01:41:19 UTC**.
  Packet `results/reana_submission_m1_column_trace_20261110`, SHA256
  `4ecb1c27d91d6ba285b208cd47de8bd8b4ff5fb3a353073402f38c1f4a0d1308`;
  all 35 uploads succeeded. Format, strict Clippy, release/all-target workspace
  Rust tests, Python tests, M0 algebra/reference and invalid stride parsing
  pass (143 Rust / 68 Python tests). Four evolutions started at approximately
  **01:48:49 UTC** and the workflow finished **01:51:42 UTC**. All four
  complete in 135.63–165.12 seconds, and all 24 scientific-file comparisons
  match exactly. All 152 snapshot mode records are retained; four intermediate
  raw snapshots are downloaded/hash checked and their 36 coefficients independently
  reproduced with a NumPy row DFT. See the
  [trace archive](../tests/reference/m1_column_boost/accepted_trace/README.md)
  and [inspected plot](images/m1_completion/column_mode_growth.png).
- Frozen-rate decomposition: `openmhd-m1-column-rates-20261110.1`, UUID
  `658b9f65-b318-474c-a81a-71e2ef2da244`, started **01:48:39 UTC**.
  Packet `results/reana_submission_m1_column_rates_20261110`, SHA256
  `488774a9fc2f50764cdce1826ceb881bc2cc0127e194443e4b5eee3897601b9d`;
  all 35 uploads succeeded. Finished **01:59:08 UTC**. Format, strict Clippy,
  145 release/all-target Rust tests, 70 Python tests, release build and M0
  checks pass. All four evolutions complete in 143.11–174.09 seconds; all 24
  original scientific files and all 152 earlier snapshot records match exactly.
  The six current instrumentation sources match the frozen input hashes.
  [Raw rate/source archive](../tests/reference/m1_column_boost/frozen_rates/README.md).

Instrumentation adds `--snapshot-stride 64`: step 1 and each 64th accepted
step, with no new landing times. `--trace-frozen-rates` additionally samples
the immutable production RHS. It groups fluid face exchanges by normal
orientation and measures curl(projected A-rate), curl(unprojected A-rate),
and the same comoving FV-induction target as production. No evolved operator
is changed. Files are under `outputs/column_trace`; `row_modes.json` is reduced
only after each evolution completes. Monitor `outputs/trace_execution.json`,
`outputs/column_trace/report.json`, and authoritative workflow status.
Local download directories use matching `results/reana_remote_m1_column_*` names.

`scripts/plot_column_modes.py` is subsequent local postprocessing, not in
either frozen input. It verifies report/snapshot provenance before plotting.
Both plots pass visual inspection and reproduce byte for byte.
Measured column-mode envelope slopes over t=.04–.09 are approximately 260
per simulation-time unit, versus 100–103 on the regular mesh. The column mode
reaches about 1e-3 by t=.1 and tracks the right-moving slow-shock region.
Investigate the signs of the x/y fluid
contributions before changing fluxes or curl/projection. Positive instantaneous
mode growth on a nonlinear shock is not itself a linear eigenvalue or a proof
of numerical instability. A uniform-state finite-amplitude/linearized mode
probe is a possible next discriminator if the frozen shock rates are ambiguous.
Primary-source hypotheses and links are in `M1_SHOCK_INVESTIGATION.md`.

The rate decomposition finds **negative y-normal-face contributions in all
77 observations** with max |vx mode| >= 1e-10 (range -100.330 to -83.335 per
time unit). The x-normal contribution varies between about -1341 and +1233.
This does not support direct transverse-face anti-diffusion as the source.
The magnetic projected/unprojected/FV rates differ substantially and change
phase as the shock moves; their differences alone do not prove a bad term.
Four raw rate snapshots are hash verified and their acceleration mode rates
independently reduced with NumPy DFTs. Maximum relative-growth discrepancy
is .000339 for the tiny regular modes and 1.80e-8 for columns; local fluid
face-group sums differ from production by at most 1.34e-13.

**No compute job is active after this checkpoint.** Next investigate the
shock-propagation-direction fluid/magnetic feedback with bounded REANA
operator probes. A regular uniform-state Fourier response at the same
aspect ratio (dy/dx=16) can test whether the coupling has an intrinsic growing
short-wave mode before changing any Riemann or projection term. Distinguish
unlimited linear-symbol analysis from the production limited nonlinear shock;
the limiter at a uniform state is not automatically differentiable. Test
perturbation amplitude dependence and retain the unchanged shock control.
Do not insert a transverse shock detector merely from the visual row pattern,
or hide the growth by enforcing symmetry or changing the boost threshold.

[Verified bounded/mean archive](../tests/reference/m1_reana_bounded/README.md).
All 480 medium/mean raw files and their execution source hashes verify.
The medium wave coarse N32→N64 orders are 1.565–1.769; they do not satisfy
or replace the registered finest-three N64/128/256 gate. See the
[medium plot](images/m1_completion/medium_screened_gate.png).
Read-only [wave-mode postprocessing](../tests/reference/m1_reana_bounded/wave_modes/README.md)
checks all 96 medium wave snapshots. Phase supplies 65–84% of N64 fixed-mesh
final squared B error; this identifies a leading component, not its numerical
cause. The new analysis/plot scripts change no solver or acceptance threshold.
See [the immutable verification packet](../tests/reference/m1_projection_metadata/README.md).

**Completed performance study:** the cache code in **`9ce5304`** exactly
matches the tested numerical sources. Format, strict Clippy, 133 debug and
141 release Rust tests, 64 Python tests and M0 checks pass. All 11 performance
evolutions complete and seven comparisons match scientific files byte for
byte. All 52 downloaded scientific-file hashes verify. Evolution speedups
are 1.068–1.106 for four serial baseline/cache pairs; N128 threading at
4/12/24 gives 1.367/1.479/1.382. These are single shared-node samples.
See [the archived evidence](../tests/reference/m1_projection_cache/README.md)
and [the performance plot](images/m1_completion/projection_cache.png).

The parent cache workflow `openmhd-m1-cache-campaign-20261110.1`, UUID
`9122c09e-93da-4bda-9f57-a534713cf4d3`, is **stopped** (23:51:52 UTC), before
the replacement started; there was no compute overlap. Its four short
numerical stages pass. 42/48 medium cases completed with positive states and
conserved budgets; six cases and final boost comparisons remain incomplete.
This is not a medium-stage pass. Raw remote and local partial records remain.
Its original snapshot SHA256 is
`c559771dac2006da0bc84f176b2146a80e890e2dfe03753f32c3bceacb2f9939`.
Force-stop can leave local execution/campaign JSON labelled running; use
REANA's authoritative workflow status when interpreting those partial files.

**Reporting defect:** screened summaries falsely label the factor shift as
1e-8, although the matrix uses κ=1 and `projection_screening` correctly
records it. The verified correction stores/reports the actual factor coefficient and
add solver/CLI tests plus `run_projection_metadata_check.py` (20 small matched
evolutions; only that field may change). Keep old outputs immutable and
annotated. The correction changes metadata, not the executed equations.

The measured cached N128 **standing** wave costs 91.60 evolution seconds to
t=.02, suggesting about 76 minutes to t=1 before setup. Calibration instead
uses a travelling wave, so this is a cost warning, not its measured runtime.
The replacement prospectively uses two-hour calibration/24-hour full-case
caps, with worker-count-aware stage caps. Calibration uses three cases with
eight threads each; full matrices use memory-bounded workers and remaining
threads within 24 cores total. Physical targets and thresholds stay unchanged.

The [candidate audit](M1_CANDIDATE_AUDIT.md) separates every engineering
departure from the source formalism; it is an assistant implementation audit,
not an independent review. The archived prescribed-flow packet's 12 file
hashes, 32 completed evolutions, 16 boosts, 16 comoving gates and two refinement
gates verify. A source-dependency review finds the serial transport arithmetic unchanged;
see the audit and `tests/reference/m1_completion/prescribed/applicability_20261110.json`.
This retains historical evidence, not a new full-ladder binary reproduction.

`openmhd-m1-campaign-20261109.1` **failed at numerical launch** at 22:57 UTC:
the pinned image lacks `/usr/bin/time`. Format, strict Clippy, 133 debug Rust
tests, 141 release Rust tests, 61 Python tests and M0 checks passed first.
See [its preserved preflight evidence](../tests/reference/m1_reana_preflight/README.md).
The Linux `wait4` resource wrapper replaces that dependency and passes
success/failure/memory tests in the cache campaign. Its RSS is the maximum
individual process, not the concurrent-worker sum. Memory scheduling reserves
8 GB and forecasts eight times the largest N128 peak per N256 worker.

## Verified follow-up reporting correction (2026-11-10)

A source audit found that `evaluate()` only emits mean-field refinement rows
for the three historical `PROFILES`, even when `--candidate-mean` evolves the
new quadratic profile. Per-run and pair errors are still computed; this is
an omitted-summary-row defect, not a numerical evolution change. Commit `c6cda9d`
derives additional smooth profiles from measured pairs, preserve
historical rows, and require the candidate's four registered spatial/time
observation series in the campaign reducer. No new physical-order target is
introduced for roundoff-sensitive boost residuals.

Both added regressions pass within **68 Python tests on REANA**.
The original completed mean summary confirms zero candidate refinement rows.
Its 24 runs and 12 pair measurements are preserved in `m1_reana_bounded/mean`.
The original report remains unchanged. A verified copy restores only its
`mean_refinement` field; all other fields are identical and the four candidate
spatial/time observations are present. No MHD evolution was repeated.

The supplemental workflow **finished successfully at 01:17:44 UTC**:
`openmhd-m1-mean-report-audit-20261110.1`, UUID
`9fb39416-290c-4028-b199-8aa0e0248d18`. Frozen input directory:
`results/reana_submission_m1_mean_report_audit_20261110`; snapshot SHA256
`becbff01b4671d52de3e597093ded7d7f3bcc5d862d241318961ce5e61874dc5`.
All six uploads succeeded. It ran Python regressions and restored only the
missing refinement observations from the original hash-verified summary.
No MHD evolutions; 2 GiB limit. Its private export Git commit exists only
for unit-test provenance fixtures; the actual source revision `c6cda9d` and
all 80 source/config hashes are pinned separately. It started after the main
compute job was authoritatively stopped; no resource overlap occurred.
[Verified supplemental archive](../tests/reference/m1_reana_bounded/mean_reporting_audit/README.md).

## Earlier campaign submission (2026-11-09, 22:45 UTC)

Current branch: `arm2arm/m1-require-bounded-shock-wave-and-boost-regressi`.
The owner explicitly requests continuing until M0/M1 gates pass, using
REANA for tests and long runs. M0 #1/#2 remain accepted and closed; M1 and
#19–#22 remain open. No numerical solver changes accompanied this earlier snapshot.

The local four-stage gate passes in 71.1 seconds: 51 evolutions complete,
two literal planar controls reproduce the pressure failure. Exact source,
raw measurements and hashes are archived under `tests/reference/m1_bounded_gate`;
see the [plot](images/m1_completion/bounded_screened_gate.png).

`openmhd-m1-bounded-20261109.1` passed format, strict Clippy, 133 workspace
Rust tests, 57 Python tests, release build and M0 algebra/reference checks.
Its 30-second local-case budget was too small on REANA: nx512 × ny8 shock
and both N32 jittered vortices timed out. The workflow was stopped with raw
workspace retained; 16 N32 medium wave records also completed before stopping.
They took 20–49 seconds, around 2.5–3 times local costs. No timeout is a pass.

`openmhd-m1-campaign-20261109.1` started at **22:45:55 UTC** from the frozen
`results/reana_submission_m1_campaign_20261109_v5` packet, snapshot SHA256
`29e467e6a0af19cc2afd59701c7132e9f813d71bdaae704bef13bdccafcd828d`.
It reruns all checks (also release/all-target Rust tests), then short/medium
gates, candidate mean-field boosts, N128 memory/time calibration, the full
30-case physics matrix and 112-case physical/temporal wave/loop matrix.
New remote budgets: short cases 120 s, medium cases 1800 s; local defaults
stay 30/600 s. A failed short stage now prevents medium execution.
At most 24 serial simulations and 64G memory; calibration may reduce workers.

Monitor `outputs/execution.json` and, once present,
`source/results/reana_m1-campaign/campaign.json`, then each phase's `runs.json`.
The campaign must not be called accepted merely because its workflow finishes.
The plan, historical prescribed-loop evidence and paper/code audit remain
part of final M1 review. Preserve failed records and physical thresholds.
The snapshot contains the current uncommitted runner changes over `3cbd1d5`;
commit them after the new remote checks, then publish verified result links.

## Updated merge instruction (2026-11-09)

Latest instruction: continue until M0/M1 acceptance gates pass and close
their issues only with measured evidence. Use REANA for tests and long runs,
within 24 total cores and 64 GB. Work on
`arm2arm/m1-require-bounded-shock-wave-and-boost-regressi`. M0 issues #1/#2
are already closed under their documented AI review. The screened quadratic
candidate passes the combined **short-only** gate; the medium and full
matrices remain required. See [results](M1_SHOCK_INVESTIGATION.md#bounded-m1-gate-for-the-screened-candidate-2026-11-09-issue-22)
and [the plan](M1_FULL_VALIDATION_PLAN.md). New REANA validation is authorized;
the older execution hold below applies to the archived stopped workflows.

The user explicitly requests merging this development branch into main after
being informed of the remaining Bx failure. Merge the tested implementation
and evidence as a development checkpoint; full M1 acceptance remains pending.
This supersedes earlier "do not merge" instructions in this historical handoff,
not the physical gates. Keep #7/#19–#22 open and long REANA jobs stopped.
See the [updated merge contract](M1_MERGE_PLAN.md).

## Latest bounded candidate result (2026-11-09)

The [coupled CT admissibility guard](M1_CT_POSITIVITY.md) now provides an
opt-in `voronoi-ct-admissible-v1` comparator. A frozen Rusanov Euler update
is positive at the old CT failure, unlike first-order HLLD. One global
convex coefficient limits fluid integrals, face fluxes and Bz together on
both SSP Heun legs; no energy reset or fixed pressure floor. All 42 short
controls complete, 17 boost pairs pass, budgets <=1.50e-14, each <=4.12s.
Nx256 jitter survives to .04; at .02 it uses 59 limited legs, theta>=.834377.
However, smaller dt drives minimum p toward zero (~dt²), and all jittered
Bx/wave-order failures remain. This is a conservative robustness guard,
not a physical fix or the Springel A method. All 16 waves stay unmodified
byte for byte. A repeat of the original CT frozen failure is also identical.
146 release Rust, 138 debug, 45 Python and 13 M0 tests pass. Preserve default
profiles, open physical gates and stopped long jobs. Next address magnetic
reconstruction/spatial accuracy, not simply more pressure limiting.

Subsequent [Athena/public-AREPO literature and source review](M1_SHOCK_INVESTIGATION.md#athena-and-arepo-source-comparison-2026-11-09)
confirms the distinction between full CT coupling, direct-B Powell evolution,
and the paper's A method. The recommended experiment was a separately
named complete fixed/rigid-mesh CT comparator, including face evolution and
cell-field recovery; the rejected face-normal-only patch was not that test.
This comparator has now been implemented and measured, with failures; see
the [bounded CT results](M1_CT_COMPARATOR.md). It is a separately named
fixed/rigid 2.5D face-flux/edge-EMF method using Mocz et al. (2014) equations
25–32 and the existing moving-face HLLD/ALE kernels. It is not a replacement
for the Springel (2026) A formalism. Thirty of 32 short runs complete; nx256
jittered base/boost fail at .01406918923 in cell 645, despite CT flux divergence
<=7.5e-13 there. That cell's frozen dp is -11.04467 as p tends to zero. The
original cell253 initial drain is removed. All jittered Bx gates and two
jittered wave-order screens still fail. Eleven complete boost pairs pass;
no new long job. Independent SVD recovery agrees within 1.45e-15; failed
retry immutability is checked. Preserve this diagnostic comparator separately;
do not promote it over the projected quadratic candidate. Further work needs
coupled positivity/reconstruction, not another divergence-only patch.
Keep the paper profiles and original gates. Optional entropy/floor safeguards in external methods
are not evidence of their activation in the published shock or authorization
to reset our energy. The original source review ran no evolutions; the CT
continuation runs 32 controls plus one frozen failure-audit repetition.

The new opt-in `--accelerated-projection` caches a sparse Cholesky
preconditioner for the existing projected-rate profiles. It changes neither
the projection objective nor its original residual tolerances. The quadratic
profile completes both nx512 jittered Brio base/boost cases to t=.02 in
7.64/7.92 seconds, minimum accepted pressure .0467862, budgets <3.74e-15,
zero state rejections, passing boost agreement. All 40 bounded controls now
complete. Its four N8/16/32 t=.02 wave families have B/velocity orders
1.909–1.953; the linear-curl comparator still fails two velocity screens.
Matched N32 jittered waves are about 10 times faster. Across 38 completed
old/new pairs, physical states agree within 2.8e-13, A within 2.33e-10.
Serial and 1/2/4/24-thread states/diagnostics/counters agree bitwise.

This is a working short-time **engineering candidate**, not the literal paper
algorithm or full M1 acceptance. The fine shock Bx error is .0457136 initially
and .0549856 finally, versus the unchanged 1e-8 gate. Do not merge main or close
#7/#19–#22. Next investigate the transverse curl representation (#21), using
this faster comparator for bounded controls, then the original full physical
gates. Long REANA jobs remain stopped. Preserve all failures and thresholds.

A positive, quadratic-consistent Laplacian was also implemented independently
and passed standalone moment/maximum-principle/Fourier checks, but its coupled
nx512 shock failed at .00113439. That evolution profile is removed; only its
measurement API/probe remains. No retained evolution uses this dissipation.
See [measured results](M1_SHOCK_INVESTIGATION.md#measured-projection-retry-2026-11-09)
and the [exact source/data archive](../tests/reference/m1_projection_retry/README.md).
Checks pass: 138 release Rust, 43 Python and 13 M0 tests, strict Clippy, format
and reference integrity. faer 0.22.6 is pinned, MIT, Rust 1.84 minimum;
its Rayon feature is disabled. Default solver behavior remains unchanged.

## Previous rejected dissipation result (2026-11-09)

The user requests a deeper solution and completion. Optional paper Eq. (77)
was implemented in two separately named trial profiles: successive raw-LS and
direct quadratic Hessian trace, alpha=.2 primary, .1/.3 short sensitivities.
37 local evolutions take <=3.52 seconds each; no long job is resumed. Both
variants stabilize nx256 to t=.02, but both fail nx512 before .000824, base
and boost. The unchanged Bx gate still fails. A new regular-mesh Fourier proof
shows that the quadratic trace amplifies high-frequency modes despite passing
polynomial/smooth tests. Both evolution profiles are rejected and removed.
Do not propose either archived profile as a validated repair.

Retained changes: tested second-derivative measurement API and Fourier-sign
regression, accepted-step diagnostic CSVs, reproducible analysis and plot,
complete failed source/data archive. 134 Rust/42 Python/13 M0 tests, format,
strict Clippy and reference integrity pass. Original jittered baseline CSVs
are byte-identical. See [full findings and next decision](M1_SHOCK_INVESTIGATION.md#measured-dissipation-result-both-candidates-rejected-2026-11-09)
and [archive reproduction](../tests/reference/m1_paper_dissipation/README.md).
Next work must establish the discrete magnetic-energy damping property before
another diffusion evolution. Pressure, initial Bx representation, and full
wave/mean-field boost gates remain distinct problems. #19–#22 remain open;
M1 is not ready to merge. No pressure floor, energy reset or relaxed gate.

## Resumed session (2026-11-09)

The user requested bug reports on 2026-11-08 and explicitly resumed development
with "continue" on 2026-11-09 (Europe/Berlin). The pause is lifted for local
development. Preserve the short-test constraint and paper formalism; all long
REANA workflows remain stopped.

The next-session order under [#7](https://github.com/arm2arm/openmhd-rs-/issues/7) is:

1. [#18: checkpoint current source and evidence](https://github.com/arm2arm/openmhd-rs-/issues/18).
2. [#19: audit the paper-to-code interfaces](https://github.com/arm2arm/openmhd-rs-/issues/19).
3. [#20: isolate cell 253's pressure failure](https://github.com/arm2arm/openmhd-rs-/issues/20).
4. [#21: resolve the jittered Bx representation/gate conflict](https://github.com/arm2arm/openmhd-rs-/issues/21), separately from pressure stability.
5. [#22: pass bounded regressions before longer validation](https://github.com/arm2arm/openmhd-rs-/issues/22).

The accumulated code is now checkpointed in `4c5341a` (Riemann completion),
`76470eb` (mesh derivatives/threading), `b5bea83` (M1 solver profiles/tests)
and `5175240` (measurement/REANA tooling). A fresh local check passes 127 Rust,
41 Python and 13 M0 tests plus format, strict Clippy and reference integrity.
The retained paper-audit source is byte-identical apart from this handoff.
All 126 files named by study archive manifests verify. The reports embed
measured failures, reproduction commands and archive hashes; their initial
uncommitted status is historical. The paper-source comparison
still fails both jittered short shocks at t=.00334288704. All long REANA jobs
remain stopped; full M1 acceptance and merge remain blocked by numerical gates.

Checkpoint issue #18 is closed: `e17cf9b` publishes the source/evidence with
the preceding four component commits. New face-assembly and geometry probes
retain the original solver. The stationary first-step reconstruction matches
the production Q/A update bit for bit. Faces 1050 and 1051 explain 99.4% of
cell 253's initial energy loss; both use HLLD and agree between state/flux EMFs.
The optional mixed-Hessian paper trial fails earlier (t=.00295085417) and is
removed; its exact source/data remain archived. Seven of eight short geometry
controls complete. At fixed nx256, increasing ny4 to ny8/16 permits t=.01
completion, but Bx errors remain .110146/.0821556. Original ny4 still fails.
See [the new measured interpretation and plot](M1_SHOCK_INVESTIGATION.md).
The subsequent exact-pattern controls separate local geometry from row count:
repeating the original stretched four-row pattern in taller boxes still fails
at t=.00334, while compressing the same perturbation pattern reaches t=.01.
Repeated effective derivative rows agree within 3.87e-14 relative L1.
Compression removes the 253/255 face and changes neighboring magnetic
reconstruction; cell 253's initial dp changes from -35.3551 to +3.34461.
This localizes sensitivity to shape/topology at the magnetic discontinuity;
it does not isolate aspect ratio alone or fix the original benchmark.
The original physical CSVs reproduce byte for byte; no library solver changes.
All six configurations plus face audits take 3.16–11.27 seconds each, no
timeouts. Final checks pass 129 Rust, 42 Python and 13 M0 tests, strict
Clippy/format/reference integrity. See the [pattern evidence](../tests/reference/m1_pattern_controls/README.md)
and [plot/interpretation](M1_SHOCK_INVESTIGATION.md#measured-repeated-pattern-result).
Next focus on discontinuity reconstruction and conservative energy/curl
coupling under the verified source formalism. Keep the original ny4 benchmark
and Bx gate; #19–#22 remain open, and no long workflow is restarted.

The next frozen audit tests the paper's optional primitive fit through the
central value. It passes operator tests but changes cell 253's initial dp from
-35.3551 to -35.4438; zero magnetic face slopes worsen it to -61.9306. No new
evolution profile is added. Counterfactual Riemann inputs isolate the neighboring
cell values: analytic Bx at cells 254/255 leaves dp=-30.6001, analytic By gives
-.0320103, both give +5.89480. These inputs are inconsistent with stored A and
never evolved; they diagnose, rather than repair, the coupling. Independent
kink-residual/normal-equation calculations reproduce the neighboring initial B
to about 1e-14. The broadened By jump dominates this initial energy drain;
Bx-only correction would be insufficient. Source-supported broadening itself
is not a coding error. Robust conservative energy/curl coupling on the original
geometry remains the problem. See [results and plot](M1_SHOCK_INVESTIGATION.md#measured-reconstruction-input-result)
and [reproducible archive](../tests/reference/m1_reconstruction_inputs/README.md).
The final 80 frozen evaluations take 5.43 seconds; 131 Rust/42 Python/13 M0
checks plus strict Clippy/format/reference integrity pass. Production solver,
all gates and stopped long workflows are unchanged.

**Historical handoff:** subsequent local work added the [M0 source audit](PAPER_IMPLEMENTATION_SPEC.md), [kinematic pilot](KINEMATIC_2D.md) and [experimental coupled planar reference](COUPLED_2D.md). Issue #6 adds a separate [general 2.5D endpoint implementation](VECTOR_POTENTIAL_REFERENCE.md). Issue #7 has [historical incremental results](M1_WAVE_LOOP_RESULTS.md) and a [continuation with full wave spatial/temporal measurements and prescribed-flow loops](M1_COMPLETION_RESULTS.md). The named signal-completion comparator improves boost agreement but still fails the N256 fixed-grid standing-wave pair; spatial and temporal limitations remain explicit. Consult README/AGENTS and the continuation's labelled AI review for current status; the planning-only descriptions below describe the original handoff.

Current continuation (2026-11-08): the separately named `bulk-frame-heun-v1`
adds fully reevaluated stages for fixed/rigid meshes. See [its contract](M1_HEUN_INVESTIGATION.md)
and [measured status](M1_HEUN_RESULTS.md). New REANA submissions use up to 24
serial cases concurrently and a 64 GB test-job memory limit. Existing frozen
full matrices retain their original resource settings.

At the user's request, a bounded within-simulation threading experiment now
adds `vector-potential --threads 1..24`, default 1. The REANA N64/N128 scaling
runs have byte-identical physical outputs across 1/4/12/24 threads; N128 wall
time is 72.7/25.3/15.2/16.7 seconds. Twelve threads are fastest overall in these
measurements. The N256 24-thread full-wave demonstration completed in 49.1
minutes (earlier serial: 148.0 minutes, different checkpoint clocks), with
positive sampled states and budget residual <=1.171e-12. Its initial CSV
matches the frozen serial reference. See
[threading results and evidence](THREADING_RESULTS.md). This user-authorized
experiment does not imply M1 acceptance or completion of the MPI/3D milestone.

The subsequent [auxiliary-projection study](M1_AUXILIARY_RESULTS.md) adds
`bulk-frame-heun-spline-v1`. All 80 REANA cases and 16 boost pairs complete;
limited jittered standing-wave time slopes improve from 1.729/1.598 to
2.000/2.011. Unlimited magnetic slopes remain 1.704/1.668, and the full
physical/spatial gates remain open. All 102 Rust/29 Python checks pass;
the original profiles are unchanged. Raw outputs and source are archived.

## What the user wants

Latest execution constraint (2026-11-08): the user requested short tests for
development and stopping unnecessary long studies. All four long REANA
workflows are stopped: original 28/112 completed, candidate 100/184,
spline-full 64/112, physics 14 completed + 6 failed of 24. Partial records/logs
are saved locally and raw remote workspaces retained. Use
`scripts/run_shock_repro.py` (four cases, measured .87 seconds) and targeted
unit tests while developing the coupling fix. Hold new long submissions;
passing this short screen does not satisfy M1 or authorize a merge. Report
the candidate's measured short-test results before considering long validation.

The current user request is to pass M1 gates and then merge to main; see
[the merge contract](M1_MERGE_PLAN.md). The 112-case spline wave/loop study
was stopped after 64 completed cases. A [general shock/vortex driver and measurement contract](M1_PHYSICS_PLAN.md)
now implement the M0 Athena comparison packet, including periodic polygon
overlap and a passive shock characteristic-travel diagnostic. Sixteen small
execution probes complete and all eight boost pairs pass, but jittered Brio
Bx diagnostics fail. These probes are not the registered resolution ladder,
and do not establish M1 acceptance. Preserve all failures and historical
profiles; merging is still conditional on the full gates.

The full remote physics study subsequently failed all six jittered Brio
cases before t=.004. See [the diagnostic investigation](M1_SHOCK_INVESTIGATION.md):
smaller dt converges to the same failure, and two tested reconstruction
comparators failed and were removed after archiving. The retained
`--trace-energy`/accepted-state observer and cell/stage error context do not
change physical outputs. The fluid/curl energy mismatch remains unresolved;
do not describe either rejected comparator as a fix or relax the M1 packet.

A subsequent shared-vertex face-normal comparator also fails the short shock
screen (t=.00333372, .85 seconds for four cases), despite eliminating the
initial Riemann face-sum divergence to roundoff and passing seven bounded
operator/Heun checks. It too is archived and removed. See
[the probe evidence](../tests/reference/m1_face_normal_probe/README.md).
The energy-transfer mismatch persists; no accepted M1 fix or merge is ready.

The next initial-state least-squares probe shows that the historical curl
cannot exactly represent the FV induction rate on these jittered meshes:
nx256 retains a .4718 relative rate residual after a converged normal solve.
A separate `bulk-frame-heun-projected-v1` candidate projects each stage's
comoving FV rate onto that curl range. It completes all four short shocks
to t=.01 in 2.62 seconds with positive pressure, conservative budgets and
both boost pairs passing. The jittered Bx error remains .112966 versus the
unchanged 1e-8 gate: the overall short screen still fails. Retain this as a
partial stability improvement only; long jobs stay stopped. See the
[contract and results](M1_SHOCK_INVESTIGATION.md) and
[exact experiment archive](../tests/reference/m1_projected_rate/README.md).

The subsequent initial-curl audit isolates the remaining Bx error. Independent
70-digit free-intercept fits reproduce the Rust gradients. Jittered Brio
initial max Bx errors at nx256/512/1024 are .160355/.149907/.284451; errors
outside stencils spanning an Az slope change are <=3.34e-16. A smooth 1D
control also has nonzero transverse error. This implicates the chosen spatial
reconstruction rather than roundoff; it does not prove the entire code correct.
All 12 probes take 2.29 seconds. No production algorithm or gates change;
see [the audit evidence](../tests/reference/m1_curl_audit/README.md).

The [deeper interpretation](M1_SHOCK_INVESTIGATION.md#root-cause-interpretation-two-separate-errors)
separates the worst initial-field cell 640 from the first pressure-failure
cell 253, which starts with the correct B. Cell 640's fit matrix has condition
number 1.46; inventing a transverse slope reduces the least-squares objective
by 49.25%. The exact neighbour contributions explain its Bx error. A new
figure and reproducible analysis script use only preserved measurements.
The paper cross-check supports the selected affine-fit formula but does not
establish machine-precision Bx for our jitter family. No numerical changes,
gate changes or new evolutions accompany this explanation.

The subsequent bounded development adds `bulk-frame-heun-quadratic-v1`: a
quadratic double-neighbour A/phi derivative coupled to the existing projected
rate. Eight short trials and six t=.02 extensions complete. At t=.02 on the
jittered nx256 shock, the retained candidate reduces max Bx error from .107515
to .0604426 and has minimum p=.0493331, with zero state rejections and passing
budgets/boosts. A concurrent-Hessian face-slope variant is rejected and removed
after giving Bx error .0701692. The 1e-8 gate still fails; this is partial
progress, not a fixed/accepted solver. The wider quadratic fit improves smooth
convergence order but has larger absolute 2D errors on the small ladder and
costs more per run. See [the measured tradeoffs](M1_SHOCK_INVESTIGATION.md) and
[all source/data versions](../tests/reference/m1_quadratic_curl/README.md).
126 Rust, 41 Python and 13 M0 algebra tests pass; strict Clippy/format/reference
checks pass, and ten historical cases retain byte-identical physical outputs.
All long jobs remain stopped. No commit or merge is made by this continuation.

The user's latest steering explicitly requests the Springel–Mayer–Pakmor
formalism. The independent face-integral prototype was removed and archived.
A matrix-rank audit finds a severe numerical representability constraint for
the current jittered Bx gate; it does not authorize changing that gate or
replacing the paper method. See the
[paper-source comparison](M1_SHOCK_INVESTIGATION.md#paper-source-comparison-measured-result).
`paper-state-emf-v1` isolates the literal Eq. (69) state product in both
historical endpoint stages, with linear cell curl and original gauge. Its
unit/uniform tests pass. Both regular short shocks complete, but both jittered
shocks fail at t=.00334288704 (matched default: .00336336379), still at cell
253. The pressure mismatch is unresolved. Do not continue independent
projection/face-integral method development under the paper's name.
127 Rust tests, strict Clippy and formatting pass; ten historical wave/loop
cases remain byte-identical. Exact source and raw observations are in
[m1_paper_audit](../tests/reference/m1_paper_audit/README.md). The latest work
is uncommitted; no full acceptance or merge is claimed.

Develop a new **Rust** scientific HPC code implementing the new **moving-mesh magnetic vector-potential ideal-MHD** method presented in **Springel, Mayer & Pakmor (2026), arXiv:2609.35989**. The target is an independently developed, scientifically validated, **hybrid MPI/Rayon** code runnable on the user's **Mac Pro** for local development and later on Slurm clusters for multi-node scaling. The initial discussion also considered C++ with MPI/OpenMP; the user explicitly preferred the additional **Rust implementation** and asked to preserve the plan in GitHub for future coding.

User repository: **https://github.com/arm2arm/openmhd-rs-**. The trailing hyphen in `openmhd-rs-` is intentional and part of the actual repository name. It is **public**, with an existing **MIT** license; the user explicitly wants public visibility.

## Conversation decisions in chronological order

1. Asked for the main findings of arXiv:2609.35989. Discussion centered on a new vector-potential, moving-Voronoi mesh approach to ideal MHD, aiming for stable magnetic-field evolution and Galilean invariance.
2. Asked whether we could implement the physical method using MPI/OpenMP. Initial engineering proposal used C++20, finite-volume ideal MHD (HLLD as candidate), moving Voronoi meshes, second-order integration, 3D, MPI/OpenMP, refinement and local timesteps, with quantitative validation and Slurm benchmarks.
3. Asked whether it could be written in Rust. Agreed target: Rust 2024 + `mpi`/rsmpi + Rayon, `f64` scientific precision, HDF5/Slurm, 2D serial validation first and MPI/3D later. Rayon replaces OpenMP for native Rust loops; MPI provides multi-node scaling.
4. Asked to create a GitHub project and save the plans. The repository `arm2arm/openmhd-rs-` was created by the user; the assistant published planning documentation and 17 GitHub issues to `main`.
5. Confirmed project should be **public**, not private. README and docs describe the planning-only state; existing MIT LICENSE was detected and preserved.
6. On Nov 3, 2026, asked to move this ChatGPT discussion to **Codex on the user's Mac Pro**. This file and root `AGENTS.md` enable an effective **project handoff** through Git; they do not migrate the actual conversation thread, Codex session history, or the Mac's local filesystem.

## Current GitHub state at handoff

- Repository: `arm2arm/openmhd-rs-`, default branch `main`, public.
- Planning docs: `README.md`, `docs/ROADMAP.md`, `docs/NUMERICS.md`, `docs/ARCHITECTURE.md`, `docs/VALIDATION.md`, `docs/PARALLEL_HPC.md`, `docs/REFERENCES.md`, `docs/DECISIONS.md`, `docs/ISSUE_BACKLOG.md`.
- Contribution policy in `CONTRIBUTING.md`; example Slurm script in `examples/slurm/hybrid.sbatch`; GitHub issue templates.
- Issues #1–#17 cover M0 numerical-method extraction, M1 serial solver, M2 3D moving mesh, M3 MPI/Rayon, M4 adaptivity/physics, M5 scientific release, and governance.
- **No validated or compilable MHD solver has been implemented.** The Slurm script is illustrative, not runnable at this stage.

## Scientific requirements that must not be simplified away

- The equation `B = B_mean + curl(A)` identifies the strategy, **not an entire implementation**.
- M0 must extract the **exact published discrete equations**, including gauge choice, smooth auxiliary velocity, terms/signs, cleaning, mesh/timestep coupling, treatment of periodic mean magnetic flux and any positivity/energy subtleties. Existing planning docs are not authoritative transcriptions.
- Verify and document the exact relation between vector potential, the solver's discrete curl, independent `div(B)` diagnostics, and conservation. Avoid an unjustified blanket assertion of machine-zero `div(B)`.
- The numerical scheme must pass **Alfvén wave, magnetic flux-loop advection, Brio–Wu shock tube, Orszag–Tang, 3D field advection/blast, MRI and magnetized-collapse** tests as the relevant physics modules become available.
- Numerical targets should be declared in advance, assessed via resolution studies and compared with the paper where possible. Reproducibility includes configs, code revision, hardware/compiler/MPI/runtime and plotted error data.
- MPI domain decomposition, cross-boundary face flux conservation, Rayon race-free face reductions, geometry rebuilds after mesh movement, per-cell timesteps and adaptive remapping are separate milestones, not trivial add-ons.
- Avoid reusing/copying AREPO source without checking licensing, provenance and whether the user's requested independent method warrants it.

## Proposed order of work

**M0 — scientific specification (#1 and #2):** Read the full primary paper; produce a detailed equation-by-equation, stencil-by-stencil, and stage-by-stage implementation plan. Resolve 2D embedding, boundary conditions and mean field. Predeclare benchmark reference curves/tolerances.

**M1 — serial Rust baseline (#3–#7):** Introduce a Cargo workspace, EOS/conservative states, robust HLLD-style moving-face fluxes, 2D Voronoi mesh, paper-specific A evolution and diagnostics, with analytic/small benchmarks.

**M2 — 3D moving mesh (#8–#9):** Real 3D dynamic Voronoi geometry, smooth velocity/gauge, full moving-face operations, 3D published cases.

**M3 — hybrid HPC (#10–#12):** rsmpi ranks, ghost halos and geometry, consistent face owners, Rayon kernels and Slurm strong/weak scaling with correctness checks.

**M4 — advanced physics (#13–#15):** Mesh refinement/derefinement, local timesteps and optional gravity/magnetic collapse.

**M5 — scientific release (#16):** Documented numerical tests, open reproducibility data, performance report and deviations from the paper.

## First Codex session

Open this repository locally on Mac Pro and give Codex the prompt in `codex/FIRST_TASK.md`. Start at M0, GitHub issue #1. Treat the full paper as authoritative for numerical claims. Do **not** invent code or claim the solver already exists.

## Open questions for a later design decision

- Which Rust Voronoi geometry implementation survives 3D periodic moving-topology robustness tests?
- Should M1 use 2D unstructured Voronoi from the start or a temporary, strictly labeled structured-mesh verification kernel?
- Exact face flux method and fallback, reconstruction and limiting choices compatible with the paper.
- Gravity and cosmological coordinate extensions: optional and out of initial M0/M1 scope.
- Mac Pro architecture (Intel or Apple Silicon), macOS version, local compiler/MPI availability; obtain from the machine rather than guessing.
