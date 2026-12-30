# Rank-owned [C II] in an expanding cube

The [MPI driver](../../../../../../apps/openmhd-mpi/examples/cosmic-carbon-mpi.rs)
uses the same [thermal selection](../README.md) as the live serial
experiment. It constructs 4,096 gas cells and 4,096 dark particles in a
periodic comoving cube of side 0.005 Mpc/h. Each rank initializes only
its assigned rows. A two-rank job owns 2,048 rows of each species per
rank, a four-rank job 1,024. The moving Voronoi mesh also needs copies
of neighbouring cells. Four ranks place the gas across four complete
pieces of 1,024 cells used by the production partitioner.

The periodic lattice, background, zero ionizing UV, evolving CMB and
source physics follow the [registered plan](PROTOCOL.md). Use uniform
gas at the cosmic mean with a fixed initial tracer Z = 0.002. At the
same opening energy the direct primordial comparator transports that
tracer passively. In the line experiment Z is entirely carbon-12 held
singly ionized. No code change to the solver or calibration was needed.

## Distinguishing table and selection

In tabulated jobs all owners independently regenerate the 237,744-node
table. The line source selects direct rates at Z = 0 and checks ordinary atomic
gas at positive Z. The generic table source always uses opening Z.
Both use identical raw table bytes in the unperturbed tests. Their
different checkpoint policies must remain distinguishable.

| Identity | SHA-256 |
| --- | --- |
| Raw table | `042cba67ab7251bfc25340e2e50f224fd92b9f18d0f3a924897d3558eced309f` |
| Generic opening abundance | `2a63e672ca35c19b1affb665bc1684b34870b07f82e43b24f29cbc84aa92ce22` |
| Direct at Z = 0 and ordinary C⁺ otherwise | `e3214675018ad866c22f5386e3e46c5e976454b2ce8e4685113655599120153b` |

The on-disk framing remains `C3tab001` for both. It stores the distinct
32-byte policy digest. `C3tab002` in the human-readable receipt denotes
the carbon selection rule. The different-table control changes one
unused redshift knot from 0.5 to 0.51 within the same generic policy.

## What is compared

The [worker](worker.py) launches MPICH 5.0.3 with one numerical thread
per rank, checks the process IDs and ownership counts and independently
parses the native 691,200-byte file. It verifies the 2,048-byte header
and all 32 pages of 256 rows each. Page digests include the header
digest and absolute byte offset. Separate SHA-256 values cover the
entire physical gas and dark row streams without page digests, so the
same state can be compared under different writer counts and policies.

At every reported step the owners also fingerprint ID-tagged gas, dark,
volume and acceleration records. They sum eight 32-bit words from
each row hash using bounded 64-bit integer reductions. These are
diagnostics, distinct from the final native checkpoint comparison.
Source totals and last-step budgets include elapsed physical seconds,
gross cooling and heating, scaled thermal work, all G3 transfers and
stellar momentum. Diagnostic gas, carbon, scaled thermal energy, volume
and dark inventories are summed in global ID order.

## Collective rejection

The four ranks rejected a different table, an identical table with a
different policy and a single cell above Z = 0.003 on the last gas
owner. Each case preserved gas, sites, gravity, dark particles and the
opening clock, then activated successfully with corrected inputs.

The four independent reader challenges used a two-writer generic
checkpoint at step zero. In separate workflows a single reader
supplied a different table, a single reader requested the alternative
policy, all readers requested the direct solver, or the first identity
byte of a separate file was flipped. The damaged copy deliberately
failed its header checksum. The other three inputs retained valid
checksums and exercised the physics selection. Every challenge failed
collectively and the valid file then resumed with matching gas, dark
matter, volumes, accelerations and budgets. The source file digest
remained unchanged.

On the live two-rank cooling checkpoint after step 2, one of four
readers requested generic opening-Z selection with the same raw table.
The four ranks collectively rejected the mismatch, then recovered
the complete step-2 state with the correct selection.

## Measured thermal response and restart

The [first ten controls](controls-results.json) passed before the
enriched runs started. At zero tracer the two four-rank runs agreed
exactly in gas, dark matter, volumes, gravity, clocks and source budgets
at all five snapshots. The 15,000 K gas cooled. The physical gas and
dark rows matched byte for byte even though the policies had different
checkpoint headers.

All [19 cases](runs.json) passed the [full comparison](full-results.json).
Four equal increments in a increased the scale factor by 0.5%.
Positive radiative loss means energy left the gas. The last column
is the difference between the direct and carbon final scaled thermal
energies divided by the common initial scaled thermal energy.

| Initial gas | Elapsed seconds | Direct loss (J/kg) | C⁺ loss (J/kg) | Final C⁺ u (J/kg) | Relative difference in a²u |
| --- | ---: | ---: | ---: | ---: | ---: |
| 400 K at z = 12 | 8.87003 × 10¹³ | 1.79 × 10⁻¹⁶⁵ | 5,494.918 | 4,008,974 | 0.00136367 |
| 110 K at z = 48 | 1.21276 × 10¹³ | 0 | −1,997.123 | 1,105,963 | −0.00180230 |

The hotter CMB at z = 48 heats the gas radiatively while expansion
still reduces its thermal energy overall. Across the four matched
steps the largest relative discrepancy from the [8³ histories](../runs.json)
in mean energy, mean density, radiative loss or elapsed time was
1.44 × 10⁻¹³ against 10⁻⁸. The measured gas, carbon and dark inventories
remained constant. The largest residual between the change in scaled
thermal energy and the integrated scaled source was 1.30 × 10⁻¹³ of
the initial energy against 10⁻⁸. All stellar transfers were zero.

The two-rank trajectories and the uninterrupted four-rank trajectories
agreed at steps 0 through 2. Loading each two-writer file on four ranks
and advancing to step 4 recovered all corresponding fingerprints and
budgets exactly, including the first state after the read. The final
691,200-byte checkpoints matched the uninterrupted files byte for byte.

| Final checkpoint | SHA-256 for both paths |
| --- | --- |
| Cooling | `8780d96d504f371d6b48a9d1754af64f00bd3c5f7417e0d5564f8c9dafaa3d8b` |
| Radiative heating | `066627d8a310fe5cc1dced1d688f5bae6b2cfe7d15f651e1de9212ad5028739e` |

## Cost and scope

Each row is one four-rank run. Times are seconds. Model generation,
the sum of calls to the stepper and the final write are maxima over
ranks measured separately. Launcher time includes initialization,
diagnostics and MPI shutdown. Memory is the largest process high-water
mark in decimal MB.

| Gas and source | Model | Four steps | Write | Launcher | Peak MB |
| --- | ---: | ---: | ---: | ---: | ---: |
| 400 K direct | <0.001 | 0.680 | 0.0085 | 0.978 | 30.92 |
| 400 K C⁺ | 0.132 | 0.665 | 0.0110 | 1.110 | 41.03 |
| 110 K direct | <0.001 | 0.661 | 0.0083 | 0.961 | 32.59 |
| 110 K C⁺ | 0.124 | 0.658 | 0.0076 | 1.078 | 40.47 |

The 19 launches consumed 54.57 rank-seconds in total, excluding the
build, worker preparation, compression and reductions. Peak per-rank
memory across all cases was 46,370,816 bytes. The workflow requested
and specified a limit of one CPU per rank, but the cgroup reported
`max 100000`. The driver verified one numerical thread per rank.
These single observations on one node do not establish scaling or a
speedup. The same shared clock and uniform gas were used throughout.
This study does not validate structured flows, multi-node communication,
general metal chemistry, ionizing UV, star-forming phases, winds or
black holes. The [previous density-control failure](../DENSITY.md)
remains recorded. No production settings or limits changed.

## Build and evidence

The build at `90808c1e0` passed MPI workspace formatting, strict Clippy
for this example, release compilation and dynamic MPI linkage. The
Linux solver SHA-256 was
`4d34e07ca6ca2b9fffd15c222e2544857e6fc8e07114abf5c9fc4f479ae843c8`.
All runs used the pinned MPICH 5.0.3 wheel
`6d92a4fc3783b23b661edb0237da274bf7818287c81cde6a24184113d6278b1c`.
The [replay instructions](REPLAY.md) include source staging and
the commands for both reductions. The full workspace test suite was
outside this targeted MPI study.
