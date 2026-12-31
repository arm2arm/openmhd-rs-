# A live accreting black hole with stars and multilevel dark gravity

**One undivided process and four MPI ranks produced identical particle
and force fingerprints** on each of the three clock choices. The box
formed 1,672 stars, assembled one gas-funded seed and deposited thermal
feedback on both subsequent steps. A four-rank run with two rejected
trials reproduced the uninterrupted adaptive run.

**The clock choice changed which site was seeded.** The shared and
adaptive steps picked locations 30.6186 comoving Mpc/h apart in the
periodic cube. At a fixed clock, changing rank count left the site
unchanged. This is a material limitation of the experiment.

## Three accepted endpoints

The [registered case](PROTOCOL.md) starts at a = 0.01 with 16³ moving
Voronoi gas cells and 16³ dark particles in a periodic 50 Mpc/h cube.
Gas starts with 60% of its mass in clouds. There are no stars or holes
at the start. The thermal G3 recipe uses zero UV. The preselected
aperture has a 245 physical kpc/h radius. This is a manufactured,
nonmagnetic test of coupling. Its early cloud abundance and stellar
formation rates have no population interpretation.

| Scale factor | Stars | Expected SFR (M☉/yr) | Stellar mass in aperture | Hole mass | Mass accreted this step | Heat this step |
|---:|---:|---:|---:|---:|---:|---:|
| 0.010100 | 1,646 | 4,539,574 | 21.18999 | 0.00200000000 | 0 | 0 |
| 0.010101 | 1,660 | 4,529,806 | 21.35258 | 0.00200006435 | 6.43477 × 10⁻⁸ | 28.91640 |
| 0.010102 | 1,672 | 4,528,931 | 21.48806 | 0.00200012870 | 6.43529 × 10⁻⁸ | 28.91876 |

These are the mixed-clock values. [Expected SFR](../../../crates/galaxy-sim/src/cosmic/stars.rs)
measures the expected mass locked into stars across the whole box per
physical year during that interval. The star count records the actual
random draws. Masses are in 10¹⁰ M☉/h and heat in that mass unit times
(km/s)². Assembly at the first endpoint supplied
2 × 10⁷ M☉/h from gas. New stars inside the aperture already exceeded
the 1.2 × 10¹⁰ M☉/h threshold. The next two intervals accreted a total
of 1,287.006 M☉/h at the Eddington limit. Heat agreed with
0.005 × accreted mass × c² within 2.46 × 10⁻¹⁶ relative. See the
[unit conversions and orbit](../../../docs/galaxy/COSMIC_BLACK_HOLE.md)
and [coupled step](../../../docs/galaxy/COSMIC_MPI.md).

## The effect of the clock

The shared and bin-zero runs produced the same recorded states on
each layout. In the adaptive runs, 3,072 dark particles used half
steps and 1,024 used quarter steps in each interval. The short pairs
followed the faster member with 1,781,760 and 2,826,240 scheduled half
kicks in the two bins. The mesh force, stars, sink, and gas coupling
remained on synchronized outer boundaries. Gas retained its Courant
schedule. The [driver](../../../apps/openmhd-mpi/examples/cosmic_stars/active.rs)
checks the opening kick and drift for previously formed stars and the
hole, the growth rate, positivity and the lack of heat during assembly.

| Seed position (comoving Mpc/h) | x | y | z |
|---|---:|---:|---:|
| Shared or bin zero | 7.031328 | 0.781220 | 19.531270 |
| Adaptive dark steps | 32.031328 | 13.281220 | 7.031270 |

The separation vector spans (8, 4, −4) lattice spacings. The initial
dark perturbation repeats every four columns. The [aperture audit](../seed-gap/README.md)
recovered all 3,859 eligible potential samples on each trajectory before
stellar or sink insertion. The winner led the runner-up by two binary64
spacings with the shared step and one with adaptive steps. The positions
above represent a choice between nearly equivalent minima at birth.
In a [second serial comparison](../seed-gap/asymmetric/README.md) we
displaced one dark particle in the initial conditions. Both clocks
selected gas ID 2 at exactly the same position. The next potential
was higher by 18.02% of the absolute minimum. The final sink positions
differed by 2.30 × 10⁻¹⁴ comoving Mpc/h, and the total accreted mass
and heat were identical. This isolates the sensitivity to symmetry
in these two inputs. A resolved halo and time refinement are still
needed before interpreting a selected minimum as a physical nucleus.

## Measured checks

Across the [seven jobs](runs.json) of `3b82cb88c` the maximum relative
baryon mass drift was 2.25 × 10⁻¹⁴ or less, including stars and the hole.
The largest enrichment-adjusted metal drift was 7.76 × 10⁻¹⁴ or less.
The largest relative drift in a momentum component was 2.25 × 10⁻¹³
or less. The registered bound was 10⁻¹¹. The [results](results.json)
include all comparison maxima, bin counts and rejected-step checks.
MPICH ran distinct processes in the same REANA job. The containers
reported one available processor despite the requests. No speed or
multi-node performance is inferred.

The [source controls](SOURCE_CHECKS.md) found a rounding edge case at
the activation threshold and made rejected direct calls atomic. The
[three repeated runs](repeat.json) at `9503c795d` include that repair and
[collective gravity checks](../gravity-guards/README.md). Every field,
force, transfer, clock and published budget repeated. Rounding the serial
aperture mass once increased its three reported values by 1.56, 1.63 and
1.71 × 10⁻¹³ in box mass units. The revised serial and MPI sink records
agree exactly, including the host masses.

After [validating the dark particles returned to each owner](../gravity-guards/README.md#dark-drift-returns),
we repeated the one-rank, four-rank and four-rank retry cases on the
source of `75bcbf332`. All 30 state, clock and hole records matched the
previous runs byte for byte. Both malformed-message controls passed.

The [35 separate test receipts](controls.json) cover 18 regressions at
`2e7dd9823`, one 4³ active checkpoint and bin-zero control at `32c1cccfe`,
and 16 source and checkpoint controls at `d90ce33cc`. During submission
one input upload stalled. We restaged the missing executable part in
the original workflow and verified its input bytes before starting it.

## Reproduce the comparison

Use Python 3.10 or later and the repository root. The reader verifies
the receipts before comparing the data. In one MPICH run two completion
messages interrupted the final JSON line. The reader verifies all
process IDs, removes only those completion messages, then parses the
original data. All output bytes are preserved.

```sh
d=benchmarks/cosmology/active-k08-clocks
python3 -B "$d/replay.py" | cmp - "$d/results.json"
```

For new executions follow the [build and staging instructions](../stellar-mpi/README.md#reproduction)
at the exact source in each receipt. The box driver is the
`cosmic-stars-mpi` example. Stage the executable as `solver`, the MPICH
5.0.3 runtime as `mpi.tar` and [the case launcher](case.py). The case
names are `shared1`, `zero1`, `mixed1`, `shared4`, `zero4`, `mixed4` and
`retry4`. Use the recorded argument vectors, resources and order in
[separate REANA workflows](../../../docs/REANA.md). Keep new outputs
separate from the recorded results.
