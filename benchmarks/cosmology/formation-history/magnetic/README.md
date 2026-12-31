# Magnetic gas, stars and one black hole in an expanding MPI box

31 December 2026 UTC. This experiment asks two different questions.
Can the MPI source driver evolve all components together and change
rank count without changing the solution? How much does tabulating
primordial cooling change that solution for a weak magnetic seed?

The driver is `cosmic-box-mpi`, built from
`854d6ffe27fcbd0396327680b526f232f0494408`. All results below use the
same MPICH executable and one Rayon thread per rank. Independent cases,
including transfers and rejection tests, ran in separate REANA workflows.
The [method and file formats](../../../../docs/galaxy/COSMIC_MPI.md#magnetic-field-with-live-sources)
describe the carried field in `galaxy-sim`. The core `mhd-vector-pot`
wave and shock tests use a different numerical update.

## What advances together

The periodic, binary64 calculation has fixed gas count on a moving
Voronoi mesh, γ = 5/3 and a 50 comoving Mpc/h side with h = 0.678.
The field starts along +z. Its quoted strength is comoving a²B in h G.
The potential, magnetic forces and heat exchange evolve with the gas.
Short-range particle gravity can subcycle. Long-range gravity, gas,
magnetic evolution and source transfers synchronize at outer boundaries.
At fixed volume, stars and the sink take mass while the gas retains
its field and magnetic energy. This is an experimental choice about
unresolved flux transport. See the [predeclared checks](PROTOCOL.md).

The new `C3part04` checkpoint stores the field, its energy accounts,
the seed and the clock with the owner pages and stellar source state.
It can be read with a different MPI layout. Preserve the accompanying
histories and snapshots. Gas-only checkpoints still use their original
formats.

## Does changing ranks change the dense control?

**All 11 comparisons matched exactly.** The [19 small jobs](cases.json)
include 14 accepted evolutions and five intentional refusals. The
[comparison](comparison.json) checks physical rows in ID order,
source ledgers, births, winds, sink, clock decisions and sampled fields
as applicable. Timing is excluded. It covers one, two and uneven
three-rank layouts, same-rank restart, two-to-three restart, and
explicit zero field against the hydro driver. For a zero field the
normalized divergences are undefined. Changed seed, omitted field,
changed clock, a damaged field page and an altered magnetic sample
each stopped the restart without changing the accepted history.

The [dense setup](MPI.md) is deliberately artificial. It uses 16³ gas
cells and as many dark particles, zero UV, a 10⁻¹² h G seed and wind
loading 10⁸ to exercise feedback in just two intervals. It produced
8,192 stellar particles and 4,093 wind events. The black hole began
at 0.002 and accreted 1.15946 × 10⁻⁷ in mass units of 10¹⁰ M☉/h.
The second interval gave two half steps to eight dark particles and
six stars. The sink stayed on the outer step. Across the accepted
runs, the largest relative baryon and metal budget errors were
2.46 × 10⁻¹⁴ and 9.25 × 10⁻¹⁴ or smaller. This control demonstrates
active feedback under forced conditions. It cannot predict a physical
star formation or black hole growth rate.

## Matched redshift-four parents

The [32³](RADIATION.md) and [64³](RESOLUTION.md) experiments use
[non-radiative parents with common large-scale phases](../../cooling-tables/coupled/parents/PROVENANCE.md).
Each parent has one dark particle per gas cell. At a = 0.2 we added
a uniform 10⁻¹⁴ h G field. We compared zero UV, direct H/He rates with
public synthetic UV, and the same UV with the [fine H/He grid](../../cooling-tables/coupled/VOLUME.md).
The gas initially contained no metals. The runs transport newly
produced metals but evaluate primordial rates. All three include the
microwave background. The zero-UV control still radiates.

The runs span 57.93 Myr to a = 0.205. The two resolutions use 8 and
16 MPI ranks respectively, a gravity accuracy parameter of 0.001 and
a maximum block depth of eight. Seed sites are spatially close.
Membership of the same halo has not been established.

On the 32³ parent, the [eight-rank direct run](radiation.json)
and its eight-to-four continuation gave identical physical rows,
magnetic diagnostics and source table. The first job advanced four
intervals. The continuation advanced five more. See the [64³ rank
comparison protocol](RANKS.md), the [temperature calculation](temperature/PROTOCOL.md)
and the [separate time-limit regression](OUTPUT.md).
