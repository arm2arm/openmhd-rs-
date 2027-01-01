# Real MPI checks of the [C II] source for #547

Registered from `05105456f` before compilation or any new case.
Retain the [earlier control failure](../DENSITY.md), source selection,
unit conventions, calibrated G3 threshold and [atomic domain](../../MODEL.md).
This is a numerical reproducibility and cost study within that domain.
It does not qualify enrichment chemistry, star-forming phases or scaling.

## Hardware and staging

Use a fresh, SHA-256 bound Linux build on REANA. Add a dedicated MPI
example using the existing MPI crate, with a direct development-only
dependency on the already locked galaxy-ism package. Require formatting,
Clippy with warnings denied and release compilation before any case.
Pin MPICH 5.0.3 and the build toolchain. Each MPI workflow uses a single
node, two or four ranks with one computational thread each, the same
CPU request and limit as ranks, and 4 GiB. Keep transfers, packing and
numerical reduction on REANA workers. Record program and checkpoint
hashes, rank counts, owned rows, maximum RSS, model preparation,
evolution, checkpoint costs and launcher wall time. These single runs
have no speedup threshold. Use an individual workflow for each case,
submit ready peers concurrently and stop after failed prerequisites.

## Controls before evolution

1. Make a fresh two-rank checkpoint at step zero using the generic
   opening-Z policy and the identical carbon table. In separate
   four-rank jobs reject one rank with the same generic policy but a
   different table (change an unused z node), one rank with the same
   raw table and a different policy, and one owner with one Z above
   0.003. Every rank must reject activation with no mutation of gas,
   sites, dark particles, forces, clocks or sources. A corrected input
   must then activate successfully.
2. On four ranks test the saved checkpoint with a single changed-table
   reader, a single changed-policy reader, direct cooling on all readers
   and, separately, a damaged identity byte. All ranks must reject each
   challenge and subsequently read the unmodified checkpoint, which
   must have identical bytes throughout. Require the exact same gas and
   dark rows, volumes, force fingerprints, clocks, source budgets and
   original identity after the valid read.
3. Prove paired direct and opt-in predictions agree exactly at zero
   tracer with two separate four-rank histories at z = 12. Set the neutral
   equivalent initial temperature to 15,000 K, above the carbon ceiling.
   Require positive direct cooling and identical hydrodynamic and gravity
   fingerprints, global budgets and physical rows at every reported step.
   Only the identity and consequent checkpoint encoding may differ.

## Matched evolving volumes

Use sixteen sites per axis per species. All 4,096 gas cells and 4,096
dark particles are split at initialization, with each rank owning
2,048 rows per species on two ranks and 1,024 on four. Require all
owners nonempty. Use the same periodic 0.005 Mpc/h cube, cosmic mean
density, shifted cubic lattices, moving gas, TreePM settings and zero UV
as the [matched 4³ and 8³ experiment](../PROTOCOL.md). Use shared clocks,
no winds and no black hole. The earlier optically thin column limits
apply because these integrations use the first four increments of that
same expansion, at fixed physical density normalization and abundance.

At each initial state (400 K at z = 12 and 110 K at z = 48) give every
cell mass fraction Z = 0.002. Compare four-rank direct primordial rates
with a passive tracer against the same initial gas, dark matter and
thermal energy with carbon exchange enabled. Advance to
aₖ = a₀(1 + 0.02 k/16) for k = 1…4. Save the two-rank carbon runs at
step 2. On four ranks read each and continue through step 4. In a separate
job give one reader of the live cooling checkpoint a different selection
rule at unchanged raw table identity. Require collective rejection and
then successful recovery from the unchanged file.

* Require byte-identical final native checkpoints at four writers for
  uninterrupted and resumed carbon histories. Require exact agreement
  of gas, dark, volume and force fingerprints, global budgets, clocks
  and model identities at all common steps, including the opening read.
  Keep any failure visible even if rounded physical totals agree.
* Require matching physical fingerprints and budgets across the pristine
  pair. Require exact matched initial rows for direct and enriched pairs.
  Verify header and page checksums and compare full native row payloads
  independently of their headers. Track both physical and geometry data.
* Compare 16³ carbon mean energy per kg, mean gas density, elapsed
  seconds and signed net radiative transfer per kg to each matched step
  of the [previous 8³, 16-step runs](../runs.json). Relative error ≤10⁻⁸
  in each. For the passive-metal direct comparator require change in
  a²u ≤10⁻⁸ relative and |radiative transfer| ≤10⁻⁸ of opening u.
  At step 4 require the cooling and heating signs separately and a
  signed carbon effect exceeding 10⁻⁵ of opening a²u in both cases.
* Require absolute gas, metal and dark mass discrepancies ≤10⁻¹⁰
  relative to the opening nonzero inventories, exactly zero metals in
  pristine gas, and closure of the a² energy ledger within 10⁻⁸ of the
  initial scaled energy. Require zero expected and drawn stellar mass,
  metal production, stars and supernova energy. Report costs for the
  paired direct and carbon paths. No change to prior limits.
