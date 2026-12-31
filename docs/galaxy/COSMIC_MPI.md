# Distributed cosmology with stars and one black hole

**31 December 2026.** The [magnetic source experiment](../../benchmarks/cosmology/formation-history/magnetic/README.md)
uses the carried field in `galaxy-sim`. A manufactured box exercises
births, winds, accretion and heating. Two evolved redshift-four parents
test the response to synthetic UV and a primordial cooling table. Both
use the same MPI executable. These are engineering checks independent
of the moving-mesh `mhd-vector-pot` wave and shock tests.

**30 December 2026.** A short, nonmagnetic, expanding box exercises
moving gas cells, dark matter, stellar births, stellar gravity, one
gas-funded black hole, thermal feedback and optional paired stellar
winds in a common MPI run. The
[activated case](../../benchmarks/cosmology/active-k08-clocks/README.md)
uses artificial initial conditions. It tests the coupling and rank
ownership. Resolved galaxy formation and large-scale performance of
this combination are open [C1–C3 work](../ROADMAP.md#cosmological-large-scale-structure-and-galaxy-formation).

## One step of the source-enabled box

```mermaid
flowchart TD
    R["Restore owned records, rebuild geometry and gravity"] --> A
    T["Read input ranges, group by ID, sort and distribute"] --> A
    A["Synchronized gas, dark matter, stars and optional central sink"] --> B["Agree on controls and stage a private trial"]
    B --> C["Choose outer endpoint from gravity, gas, seed epoch and growth bounds"]
    C --> D["Opening gravity kick"]
    D --> E["Gas and optional magnetic field on the Courant schedule"]
    D --> F{"Which short gravity clock?"}
    F -->|Shared| Q["Drift dark matter, stars and sink once"]
    F -->|Dark matter| P["Subcycle dark pairs, drift stars and sink once"]
    F -->|All particles| G["Subcycle dark matter, existing stars and the one sink together"]
    E --> H["Joint TreePM solve and closing kick"]
    P --> H
    Q --> H
    G --> H
    H --> I["On seeding, retain the potential minimum before new births"]
    I --> J["Threaded thermal G3 and draws, ordered births and owner transfer"]
    J --> W{"Kinetic feedback enabled?"}
    W -->|Yes| Pairs["Match funded neighbours, kick the remaining gas and refresh copies"]
    Pairs --> K["Update the stellar aperture, gas donors and sink"]
    W -->|No| K
    K --> L["Refresh gravity after any mass transfer and book binding once"]
    L --> M["Publish the accepted trial and synchronized clock report"]
    M --> N["Write source histories and local births"]
    N --> O["At a save boundary, write owned pages and publish one shared file"]
```

The branches in the diagram describe numerical dependencies. They
do not assert concurrent hardware execution. The [outer update](../../crates/galaxy-sim/src/cosmic.rs)
uses comoving Mpc/h, masses in 10¹⁰ solar masses/h, canonical velocities
a × peculiar km/s and a periodic cube. The ideal gas has γ = 5/3. The
[stellar update](COSMIC_STARS.md) uses physical elapsed seconds. The
source split is first order. MPI divides the data, with Rayon for local
work. The [trial](../../crates/galaxy-sim/src/cosmic/stars.rs) keeps
failed transfers out of the accepted state.

| Component | Ownership and integration | Evidence |
|---|---|---|
| Gas | Each rank advances its own Voronoi cells, exchanging boundary data. G3 cooling, stellar draws, supernova heating and enrichment run on owners. | [Thermal control](../../benchmarks/cosmology/stellar-mpi/README.md) |
| Dark matter | The integrator uses slices of the global catalogue. TreePM redistributes work by position and uses distributed FFT slabs. Adaptive short-range pairs use the faster particle clock. | [Dark clocks and restart](../../benchmarks/cosmology/dark-blocks/README.md) |
| Stars | Birth order gives a consecutive global ID. Star n is sent once to rank n modulo P. Existing stars can take short steps on the joint clock. | [Stellar clock test](../../benchmarks/cosmology/stars-clocks/README.md) and [joint clock](../../benchmarks/cosmology/particle-blocks/README.md) |
| Stellar winds | A cell owner stores its energy reserve and applies its side of a matched impulse. Only the initiating owner counts an event. | [Distributed pairs](../../benchmarks/cosmology/wind-mpi/README.md) |
| Black hole | A [distributed potential query](../../benchmarks/cosmology/seed-mpi/README.md) locates one seed. Every rank holds the same orbit. Rank zero supplies the single gravity row and counts the sink once in global sums. | [Coupled seed and drift](../../benchmarks/cosmology/live-k08-mpi/README.md) |
| Accretion and feedback | Owners select the nearest 40 gas donors with the 41st distance defining the kernel. Once the host qualifies, the next interval uses the smaller of the Bondi and Eddington rates. | [Source controls](../../benchmarks/cosmology/k08/mpi/README.md) and [active feedback](../../benchmarks/cosmology/active-k08-clocks/README.md) |

Use `Universe::divided`, then `enable_divided_stars` and optionally
`enable_divided_k08` before advancing. Call the same method on every
rank. The default `step` uses the ordinary gravity clock.
`step_dark_blocks` adds short dark–dark substeps. The new
[`step_particle_blocks(end, eta, maximum_bin)`](../../crates/galaxy-sim/src/cosmic/particle_clock.rs)
also subcycles short pairs involving stars and the sink. It requires
G3, dark matter and a fixed gas catalogue. Bin b advances
on 2ᵇ equal intervals in ln(a). Each short pair follows the faster
partner. The component acceleration at the start sets the bins.
The long force, interactions with gas and source transfers keep the
outer schedule. The closing kick uses the full joint field.

The report counts **opening** dark matter and stars by bin, gives the
sink bin if present and records the total scheduled short half-kicks.
A birth or seed enters at the next step. On the [16³ active mesh](../../benchmarks/cosmology/particle-blocks/README.md)
one and four ranks reproduced the same clocks, material records and
forces. In the last interval, 1,233 existing stars and the hole used
two substeps and 1,024 dark particles used four. A separate direct
six-body test resolved a change in the orbits and measured a fourfold
drop in position and velocity error on each of two clock halvings.

In the [32³ comparison](../../benchmarks/cosmology/wind-mpi/owners/README.md)
eight dark particles used eight substeps, 26 stars used four and the
hole used one. All four bins and the complete final physical records
agreed on four ranks, eight ranks and across a four-to-eight restart.
The choice depends on the evolving system and the force criterion.

The [MPI example](../../apps/openmhd-mpi/examples/cosmic-stars-mpi.rs)
is a benchmark driver. The [file-based driver](../../apps/openmhd-mpi/examples/cosmic-box-mpi.rs)
accepts the same thermal and K08 controls, plus paired winds.

## Magnetic field with live sources

In a new MPI stellar run, add `--magnetic-seed 1e-12` to seed a uniform
comoving a²B along +z in h gauss. Repeat the flag and value on restart.
An explicit zero activates the same field solver with zero field.
Omitting the flag retains the earlier hydrodynamic path. Use one or more
MPI ranks and a fixed number of gas cells. No split, merge or gas
reordering is supported on this path. All three gravity clocks are
available. Only short-range collisionless gravity subcycles.

The field solver uses √a times the comoving field in box units, with
magnetic pressure B²/2 in those units. It transports the vector potential,
applies the Lorentz force and accounts for expansion and heat exchange
during the gas step. The endpoint source update changes the contents of
the gas at fixed volume. The field, including its magnetic energy, remains
on the gas mesh as stars form or the hole takes gas. There is no model
for flux removal by these particles. Winds and thermal events affect
subsequent field evolution through the gas. This split is experimental.

Call `enable_divided_stellar_field(StellarField { seed, clock })` after
source setup and before stepping. Each trial copies owner values to its
new ghost layout. The gas, stellar events, gravitational state, field
and energy accounts commit together after the source checks. Use
`write_divided_checkpoint_with_clock` and
`from_divided_magnetic_checkpoint` with that same clock and model.

The `C3part04` file binds the seed and explicit gravity schedule to the
source configuration. It stores the mean field, fallback count, work,
expansion, growth and heat ledgers in the header, plus a fourth paged
table in gas ID order. Each field row contains three binary64 potential
components and the magnetic cell energy. The reader rebuilds ghosts
from those owned rows. A separate gas-only `.field` file is never used.

Each `b-{a}.bin` sample contains three little-endian binary64 values
per gas ID, in h gauss. The full epoch string matches `a-{a}.bin`.
After the 13 original columns of `history.tsv`, the solver writes the
volume mean of |a²B|²/2, volume- and mass-weighted mean magnitudes,
peak magnitude, two divergence ratios, peak magnetic to gas pressure,
field energy, energy gained through expansion, work, heat given and
taken, and the linear fallback count. Add the field energy separately
when accounting for the total. The divergence ratios are
Σ V V^(1/3) |D| / Σ V |B| for the trace of the fitted gradient and for
the signed sum of face fluxes using arithmetic mean fields divided by
cell volume. Both ratios are undefined for a zero field. On restart
the reader verifies the magnetic sample if it coincides with the
checkpoint. A timed save may be newer than the last sample.
The [time-limit tests](../../benchmarks/cosmology/formation-history/magnetic/OUTPUT.md)
cover an outer endpoint reached on the last allowed step and the final
snapshot after a rank change. As of `9182f95d8`, the stellar driver
rejects a missing quadratic diagnostic before writing a placeholder
as a physical field value. The original measurements used the earlier
`854d6ffe2` release.

See the [registered MPI controls](../../benchmarks/cosmology/formation-history/magnetic/MPI.md)
and [results and replay instructions](../../benchmarks/cosmology/formation-history/magnetic/README.md).

## Run and resume on a different rank count

Use a shared, initially empty directory. Each line below corresponds to
a separate REANA job with the same executable and one thread per rank.
Preserve the first job's directory, including its histories, for the
second. These commands exercise an intentionally dense control.

```sh
mpiexec -n 2 ./cosmic-box-mpi stars-zero-uv --dense 16 0.0101 1 run 0.678 1e-12 17 \
  --k08-bh 0.0101 4095 245 --dark-blocks 1 8
mpiexec -n 3 ./cosmic-box-mpi stars-zero-uv --dense 16 0.010101 1 run 0.678 1e-12 17 \
  --k08-bh 0.0101 4095 245 --dark-blocks 1 8
```

The [seven driver jobs](../../benchmarks/cosmology/source-driver-mpi/README.md)
verified both this continuation and a two-to-one thermal restart. In the
example, all 8,192 stellar records, gas, dark matter and the sink histories
matched uninterrupted evolution. The largest relative source difference
was 2.50 × 10⁻¹⁴. The dark clock stayed in bin zero. Actual half and
quarter steps appear in the [four-to-three-to-two experiment](../../benchmarks/cosmology/source-restart/README.md).

For the [joint-clock repeat](../../benchmarks/cosmology/particle-blocks/README.md#restart-through-the-public-mpi-driver),
use a new directory and replace `--dark-blocks 1 8` on **both** lines
with `--particle-blocks 6e-14 8`. This small η is specific to the
nearly symmetric fixture. Eight dark particles and six stars used
half steps on resumption. All physical records matched the uninterrupted
three-rank run. Requesting the dark-only variant with the same numerical
parameters was rejected with the checkpoint and histories unchanged.
Omit both flags for shared stepping.

For a [cold start](../../benchmarks/cosmology/source-catalogue/README.md)
use `stars-zero-uv particles.csv 8 0.016 1 cold 0.678 0.1 17` in a new
directory. Multiple ranks read disjoint sets of rows, join each lattice
group in serial order, sort by Morton key and route results to gas and
dark owners. In the measured case, each of three ranks parsed about
one third of the 128³ catalogue. The 16³ grouped box formed no stars
in its first two steps.

Only rank zero appends global `sources.tsv`, `history.tsv` and optional
`holes.tsv`. Gas totals exclude ghost copies. Each writer appends local
births to `births-rank-NNNNNN.tsv`. Read **all** birth files, including
those of earlier layouts, and sort by step and ID. Histories append
independently of checkpoint publication. Before appending, the
[restart check](../../benchmarks/cosmology/resume-audit/README.md)
compares the global tables with the saved endpoint and routes each
old birth record to its current owner to check the immutable fields.
It includes shards from ranks outside the new team. A partial write,
newer history or duplicate birth stops the job before append. Restore
the matching histories and checkpoint together. This check assumes one
writer group on shared storage. It cannot reconstruct old positions,
velocities or all intermediate values.
For [stationary initial conditions](../../benchmarks/cosmology/resume-audit/stationary/README.md)
with both total momentum and sum of momentum norms zero, the driver
records zero drift. Histories with a nonfinite drift remain invalid.

## Start with an evolved halo

Use the MPI example with a fixed-count C2 snapshot of the periodic
50 comoving Mpc/h box. Each rank reads its gas and particle ranges.
The snapshot omits the mesh motion. Choose the original motion using
`--c2-collapsing`, `--c2-angled` or `--c2-flow`. The
[importer](../../crates/galaxy-sim/examples/cosmic_box/parent.rs)
checks each gas row, the reconstructed cell volumes and centroids
and each dark particle. The source clock and budgets start at zero.
The gravity field is rebuilt. The earlier step, retries and energy
integral remain in `c2-origin.txt`.

The [redshift-one protocol](../../benchmarks/cosmology/formation-history/host/PROTOCOL.md)
uses the original collapsing mesh at `a = 0.5`. The dark row 28695
belongs to that file alone. Start in an empty output directory.

```sh
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1
mpiexec -n 16 ./cosmic-box-mpi --mpi-profile-single-pass stars-zero-uv \
  --c2-collapsing a-0.5000.bin 0.501 1 box 0.678 0.1 17 \
  --k08-bh 0.5005 28695 245 --wind-fraction 0.25 --wind-loading 2 \
  --particle-blocks 0.001 8
```

For a split run use eight ranks and end at 0.5005 first. Resume in
the same directory with the command above. Keep the parent on the
shared filesystem and immutable. The driver requires its SHA-256,
motion and provenance to match before appending. The source histories,
birth shards and synchronized checkpoint must also be present. The
[denser start](../../benchmarks/cosmology/formation-history/host/dense/CONTINUATION.md)
uses a different file, anchor, seed time and interval.

The [64³ restart with exact source sums](../../benchmarks/cosmology/formation-history/host/sums/README.md)
matched the direct checkpoint on the same final 16 ranks. The
[16³ test](../../benchmarks/cosmology/source-restart/budgets/README.md)
matched 8,192 births through a two-to-three-rank restart. Earlier
checkpoints retain the rounding of totals accumulated before saving.

## Paired stellar winds

Append `--wind-fraction 0.25 --wind-loading 2` to **both** MPI
commands in a new directory. Wind parameters are dimensionless.
They split the original supernova budget before the gas model is
calibrated. The [pair impulse](KINETIC_WINDS.md#pair-impulse)
uses physical SI units at the synchronized endpoint. Newborn stars
keep their pre-kick velocities. The optional K08 sink acts on the
updated gas. The same order applies for all three gravity clocks.

The [MPI implementation](../../crates/galaxy-sim/src/cosmic/stars/wind_mpi.rs)
uses existing face-neighbour copies. An exchange of available credits
determines which pairs can afford to launch. Each rank visits incident
edges in the serial priority order and settles a local pair when neither
endpoint depends on an earlier unresolved edge. Otherwise the pair
waits. Across a rank boundary both owners must select each other in
the same pass. The ranks exchange the decisions and retire matched
cells before the next pass. A cell can launch at most once per source
interval. No process needs a catalogue of all available pairs. The
[comparison](../../benchmarks/cosmology/wind-mpi/README.md)
measures how much data the local decisions save.

The [wind budget](COSMIC_STARS.md#records-and-restart) is global on
every rank. `wind_credits_j()` returns the unspent joules of owned
cells in `Gas::own()` order. Only rank zero writes `winds.tsv`.
Reserves and launches measure energy held and spent, independent
of whether gas subsequently leaves a halo.

## Distributed checkpoint

All ranks call `Universe::write_divided_checkpoint(path, dark_clock)` at
a synchronized endpoint. Restore with
`Universe::from_divided_checkpoint(path, background, accuracy, config, k08, dark_clock)`.
Use the same path and settings on every rank. The clock describes
the **next** interval, either `None` for a shared step or
`Some((eta, maximum_bin))` for short dark steps. A different key,
cosmology, force control, K08 model or clock fails the collective
check. The rank count may change. The restored universe stays divided
even with a single reader.

For an explicit `GravityClock` use `write_divided_checkpoint_with_clock`
and `from_divided_checkpoint_with_clock` with the same arguments,
passing `GravityClock::Shared`, `GravityClock::Dark(eta, maximum_bin)`
or `GravityClock::Particles(eta, maximum_bin)` last. The following three
layouts apply when no magnetic seed is supplied. Without winds, shared
and dark-only runs retain `C3part01` and joint particle clocks
use `C3part02`. Wind runs use `C3part03`. This layout records the clock
type explicitly, the two wind controls and cumulative budgets, and
adds one binary64 reserve to each gas row. A collective check compares
the exact sum of reserves, rounded once, with the global pending
amount before publication and after reading. The credited energy must
also agree with the integrated smooth stellar mass. Scaled work must
lie within the bounds set by the start and end scale factors and the
known work of the last step. On a one-step checkpoint it must equal
the final debit times a² in box energy units.

All [layouts](../../crates/galaxy-sim/src/cosmic/stars/checkpoint/divided.rs)
have a 2,048-byte header with a SHA-256 digest. It stores common controls,
clocks, budgets and the optional K08 state. Every page of at most 256
records has a digest covering the header digest, page offset and data.
Gas and dark readers fetch their new ranges. Stars are read in writer
order and routed to their new cyclic owners. Mesh and forces are rebuilt
before advancing. No root process collects all particle or gas records.

The root creates an exclusive `.part` file. Each writer synchronizes
its pages before the collective vote to rename the file onto the
destination. The [recovery tests](../../benchmarks/cosmology/source-restart-guards/README.md)
cover bad settings, failed writes and data corruption. The design assumes
a shared filesystem with consistent reads and rename, and live peers.
A process failure may leave a `.part` file to inspect before retrying.
Restarts inside a substep remain unsupported.

## Profile a run

Put `--mpi-profile` immediately after `cosmic-box-mpi` in the commands
above. Each rank prints the elapsed time, peer calls and remote payload
by phase, together with the team size and peak resident memory when
available. Parent phases include their children. Use the same switch
on every process. For reproducible transfer counts, the separate
`--mpi-profile-counted` option partitions TreePM by operation counts
throughout the profiled run. The ordinary driver still considers
measured walk time when balancing ranks.

The driver checks profiling-mode agreement across ranks before
opening files. All profiled runs now report shared-memory placement
after timing. The [profile reader](../../scripts/cosmic_profile.py)
checks rank coverage, including cyclic and uneven groups. Pass a
single combined standard output log from all ranks.

```sh
python3 -B scripts/cosmic_profile.py driver.log > profile.json
```

The [profile and instructions](../../benchmarks/cosmology/source-profile/README.md)
cover both switches. With measured balance, four hybrid layouts
reproduced all physical files at fixed MPI size but missed the exact
source payload limit. Repeating the same binaries varied only the
gravity portion of that payload. With counted balance all reported
phases repeated their transfer and reduction totals within each
tested rank layout.

## Evidence for scale

The [earlier source-free benchmark](../../benchmarks/cosmology/gas-box-ranks/README.md)
used 128³ gas cells and 128³ dark particles. For five steps it took
365.90 seconds per step on one process and 2.48 on 256 processes
across four nodes. Its reported speedup was 147.5 and peak memory
0.34 GB per process at 256. The 1,024-process run oversubscribed the
nodes and checked output identity only.

The source tests launched real MPICH processes inside individual
REANA jobs. Distinct layouts agreed on the measured state. In the
16³ [rank study](../../benchmarks/cosmology/source-profile/README.md#one-worker-per-rank),
four ranks each owned 1,024 gas cells. At eight ranks the same four
groups left half the ranks with no cells to cool. Increasing rank
count from four to eight raised application payload from 75.67 MB to
106.23 MB. No multi-node timing or efficiency claim follows for the
active configuration. Potential costs include
the additional particle mesh solve for bin selection, the extra potential
transform at seeding, the private trial, rank summaries, and gravity
refresh after mass exchange.

The [32³ profiles with winds](../../benchmarks/cosmology/wind-mpi/owners/repeat/PROFILE.md)
used one Rayon worker per MPI process with 16 CPUs in the affinity mask.
From four to eight ranks the median driver time fell from 27.96 to
16.71 seconds and peak memory per process from 131.04 to 89.76 MB.
The gravity refresh after mass exchange accounted for 91.53% and
84.96% of the respective source payloads. All six jobs used a single
node each. Timing includes time waiting for other ranks.

The [single-pass comparison](../../benchmarks/cosmology/wind-mpi/owners/single-pass/README.md)
tested `--mpi-profile-single-pass` on these same dense inputs. When
new stars or the first black hole invalidate the work estimates, the
first gravity walk can supply forces and cost estimates together.
At 32³ this reduced refresh traffic by 8.22% on four ranks and
12.51% on eight. The earlier four-rank seed also resumed on eight
ranks with the same physical records. The first count-based partition
may be imbalanced in a clustered box. This opt-in policy has no
multi-node timing result.

The [placement study](../../benchmarks/cosmology/wind-mpi/owners/domains/README.md)
recorded one shared-memory group on every run. The 32³ driver
took 22.25 s on four ranks and 13.40 s on eight. Three checkpoint
saves took 1.29 s and 2.14 s respectively. The four-to-eight restart
also reproduced its previous records. These individual measurements
call for separate I/O timing on multiple nodes.

The [batched checkpoint comparison](../../benchmarks/cosmology/wind-mpi/owners/checkpoint/README.md)
repeated all four layouts with up to 32 adjacent pages per transfer.
The same three saves took 0.266 s and 0.422 s. The physical outputs,
checkpoint bytes and MPI traffic counters matched each earlier run,
including the restart from four to eight ranks. Each job still ran
in a single shared-memory group.

## Next milestones

1. **Test a resolved host.** Use a matched, asymmetric cosmological
   initial condition. Follow the same halo through time refinement and
   changes to mass resolution, softening, mesh size and opening angle.
   Record the competing seed minima and baryon, metal and feedback
   budgets. On the [repeating lattice](../../benchmarks/cosmology/seed-gap/README.md)
   the winning potential differed from its runner-up by one or two
   representable binary64 spacings. In a [serial control with one
   displaced particle](../../benchmarks/cosmology/seed-gap/asymmetric/README.md),
   both clocks chose the same seed and delivered the same total heat.
2. **Measure the restartable source run on a cluster.** Test the shared
   file on multiple nodes, including interrupted jobs and large uneven
   writer ranges. Measure strong and weak scaling, memory, load imbalance
   and time in exchange, gravity, mesh updates, sources and I/O.
   Test wind pairing on clustered meshes with extended chains of
   competing offers. Distributed cell refinement still needs rules
   for transferring and validating the per-cell wind reserves.
3. **Close the physical prerequisites.** Retain the [C1 halo count
   failure](../../benchmarks/cosmology/nonlinear-clock/softening/histories/closure.json)
   and complete the [gas and magnetic checks](../ROADMAP.md#c2--gas-and-magnetic-fields-in-an-expanding-box).
   The separate moving-mesh MHD path still has [replicated state](../M3_SPARSE_HALOS.md).
   Resolve heating, work, magnetic divergence and clock synchronization
   before adding that path to the source box.
4. **Validate the population.** A single designated aperture cannot
   represent a black-hole population. Extend the [offline group
   reader](../../benchmarks/cosmology/formation-history/groups/README.md)
   to distributed ownership and develop multiple sinks and mergers.
   Measure the [formation rates](../../benchmarks/cosmology/formation-history/README.md),
   stellar mass versus halo mass and baryon accounting at matched
   resolutions, followed by a matched zoom.

No roadmap box closes on the strength of the manufactured tests alone.
