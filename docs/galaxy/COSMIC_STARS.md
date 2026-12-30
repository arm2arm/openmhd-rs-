# Star formation in the expanding gas box

Star formation is opt-in and nonmagnetic. The file-based driver supports
a single process or [rank-owned sources](COSMIC_MPI.md), with
a choice of gravity clocks and an optional central sink.
Use the existing `gas` and `dark` modes for the source-free controls.
The [G3 one-cell results](../../benchmarks/g3/one-zone/README.md) and
[nonradiative boxes](../../benchmarks/cosmology/gas-box/README.md) have separate
validation records. Neither establishes the accuracy of this coupling.

## Radiation and cooling in cosmological runs

| Model | What sets the thermal evolution |
| --- | --- |
| C1 dark matter | No gas. |
| C2 non-radiative gas and dark matter | Expansion, gravity and hydrodynamics. Radiative source terms are disabled. |
| C3 `stars-zero-uv` | Primordial hydrogen and helium in ionization equilibrium, direct atomic rate fits and Compton exchange with the evolving microwave background. Stellar and black hole feedback depend on the enabled sources. |

The [source step](../../crates/galaxy-sim/src/cosmic/stars.rs)
sets the six external UV rates to zero at every redshift. The
[atomic coefficients](../../crates/galaxy-ism/src/rates.rs) are functions
of temperature. Metals are transported and produced, but their abundance
does not yet change the cooling rate. The [FG20 reader](../../crates/galaxy-ism/src/photo.rs)
accepts a separate table of photoionization and photoheating rates.
The cosmological runs do not load it.

The [UV background issue](https://github.com/arm2arm/openmhd-rs-/issues/546)
must cover the interval from the initial redshift to the first
supported table epoch. The [registered table](COOLING_RATES_SPEC.md#6-selected-fg20-history-bytes-interpretation-and-license-audit)
only covers 0 ≤ log₁₀(1 + z) ≤ 0.970. An initial z = 63 lies outside
that range. The [cooling table issue](https://github.com/arm2arm/openmhd-rs-/issues/547)
must state which radiative terms the tables include and test the
temperature evolution under the same background. These are open
[C3 tasks](https://github.com/arm2arm/openmhd-rs-/milestone/2).

## Measure completed source runs

The [formation history](../../benchmarks/cosmology/formation-history/README.md)
reports the mass processed, prompt return, expected locked mass,
actual stellar births and black hole accretion per year and comoving
Mpc³. It reads birth shards from every writer layout. The
[group catalogue](../../benchmarks/cosmology/formation-history/groups/README.md)
uses the current positions in a synchronized MPI checkpoint. It assigns
gas, stars and the sink to periodic dark matter groups and records
unresolved and unassociated mass. All six early source checkpoints
had zero groups of 64 dark particles or more.

## Start from a non-radiative gas snapshot

The [MPI driver](COSMIC_MPI.md#start-with-an-evolved-halo) can start
stellar sources on an evolved C2 gas and dark matter state. The gas
already carries entropy and an energy correction. The importer keeps
both and checks the geometry reconstructed from the generator sites.
The [two selected haloes](../../benchmarks/cosmology/formation-history/host/PROTOCOL.md)
come from different epochs of the same periodic 64³ parent run.
This procedure omits all cooling, star formation and feedback before
the chosen epoch. It cannot provide a cosmic star formation history
from the initial perturbations.

## Rank-owned thermal source

The separate [MPI control](../../benchmarks/cosmology/stellar-mpi/README.md)
uses `Universe::enable_divided_stars(config)` on an initial `Universe::divided`
box. Every rank then calls `step` together. The global budgets include all
cells. `expected_by_cell` holds just the owned cells in `Gas::own()` order.
`stars()` holds only the local particles. Use `sources().unwrap().star_count()`
for the global count. Star IDs follow the same birth order as in the serial
box. The nth star, counted from zero, belongs to rank n modulo the rank count.

The original thermal control uses a common gravity clock. Subsequent
controls add [one central black hole](../../benchmarks/cosmology/live-k08-mpi/README.md)
with `enable_divided_k08` and [dark gravitational substeps](../../benchmarks/cosmology/stars-clocks/README.md)
with `step_dark_blocks`. The [active sink test](../../benchmarks/cosmology/active-k08-clocks/README.md)
combines those options. The [joint particle clock](../../benchmarks/cosmology/particle-blocks/README.md)
uses `step_particle_blocks` to include all existing stars and the sink
in short-range gravity. Births, gas transfers and feedback always occur
at synchronized outer boundaries. The [distributed restart](COSMIC_MPI.md#distributed-checkpoint)
resumes at a common endpoint with a different number of ranks.
[Paired winds](COSMIC_MPI.md#paired-stellar-winds) now run on cell
owners. Sorting during evolution, splitting, merging and magnetic
fields remain unsupported in this path.

### Threaded cooling and births

The independent cell calculations use the existing Rayon team in
batches of at most 1,024 cells per rank. Set `RAYON_NUM_THREADS`
to the number of workers allocated per process. The caller applies
the results in gas order, including the first error, stellar IDs,
wind credits and running totals. MPI calls stay on the calling thread.
The [thread controls](../../benchmarks/cosmology/source-profile/README.md#rayon-within-each-mpi-process)
reproduced fractional births, a failed trial and a retry at one and
four workers. A separate three-rank reader with two workers per rank
reproduced the one-worker checkpoint and histories after restart.

## Running a case

The following single-process example is a short REANA test. The 4³ gas
cells start with 60% of their mass in clouds, 0.1% passive metals and live,
offset dark matter at a = 0.01. The mean mass matches the background. The
prepared clouds at this epoch are artificial.

```sh
cargo run --release --locked -p galaxy-sim --example cosmic-box -- \
  stars-zero-uv --dense 4 0.0100001 1 dense-out 0.678 1e-12 17
```

For the 128³ input catalogue, replace `--dense 4` by `START.csv GROUP` as
in [the gas box](../../crates/galaxy-sim/examples/cosmic-box.rs). That path
starts at a = 1/64 with no clouds or stars. A coarse box may form none.
The remaining arguments are end scale factor (at most one), wall hours,
output directory, dimensionless h, target particle mass in 10¹⁰ solar
masses/h, and an unsigned 64-bit seed. Its little-endian bytes start the
32-byte G3 key, with the remaining bytes zero. The tiny example target
forces draws when the expected mass exceeds the target. It is not a
recommended stellar mass resolution.

For MPI use [the two-command example](COSMIC_MPI.md#run-and-resume-on-a-different-rank-count).
The divided driver can [read the cold input by byte range](../../benchmarks/cosmology/source-catalogue/README.md).
Append `--dark-blocks ETA MAX_BIN` to MPI runs for adaptive
dark–dark gravity or `--particle-blocks ETA MAX_BIN` to include pairs
with existing stars and the optional black hole. Select at most one
flag. Omitting both gives the shared gravity clock.

For [kinetic feedback](KINETIC_WINDS.md) add both options
`--wind-fraction 0.25 --wind-loading 2` in a fresh directory.
An undivided box requires a shared clock. A [divided box](COSMIC_MPI.md#paired-stellar-winds)
also accepts either block clock.
These example settings reserve 25% of the smooth supernova energy. G3 uses
the reduced thermal energy for cooling, pressure and the threshold. Only
cells with a new positive smooth source can contribute their reserve to
a pair at this step. Both neighbours continue to interact with the gas.

To include one central black hole, append
`--k08-bh SEED_A DARK_INDEX RADIUS_KPC_H`. See [the K08 source and
restart rules](COSMIC_BLACK_HOLE.md) before choosing the dark tracer and
stellar aperture. K08 can accompany winds in both the serial and MPI modes.

## Source and clock

The first-order split applies [G3's finite source and random star
law](../../benchmarks/g3/one-zone/PROTOCOL.md#amendment-1-24-december-2026-star-particles-and-cold-gas)
after the closing gravity kick. The fixed physical threshold uses G3's
ionized 10⁴ K convention calibrated at z = 0. The primordial H/He rates use
the endpoint microwave background at z = 1/a − 1 and **zero ultraviolet
radiation at every redshift**. The cold extension to 0.01 K is enabled.
Temperatures above 10⁸ K (10¹⁰ K with K08) or out-of-range metal fractions (outside 0–2%)
can reject the step. There is no molecular or metal cooling, self-shielding,
delayed return or magnetic field.

For Mpc/h, 10¹⁰ solar masses/h and km/s, the SI conversion factors are
L = 1000 × `system::LENGTH` / h, M = `system::MASS` / h and V = 1000.
This uses the nominal solar GM and SI G of the galaxy solver while retaining
the gas box's historical gravity constant in its own units. Each source sees
the physical volume (aL)³ times the comoving volume, mass M times the stored
mass, and thermal energy MV²/a² times the stored heat. Velocity u represents
peculiar velocity Vu/a. Physical seconds elapsed since enabling sources
accumulate from (L/V) ∫ d ln(a)/H(a) using eight-point Gauss–Legendre
quadrature. The source duration excludes any rejected trials.

The gas advects metal and cold masses. Smooth formation, immediate recycling,
supernova heating and newly produced metals follow the integrated G3 solution.
Only a sampled birth removes mass. It inherits the endpoint cell velocity and
wrapped centroid, taking proportional metals and heat. The gas retains the
deferred work tracer and resets entropy to its updated heat. The entire
trial, including the refreshed TreePM field and hydro step limit, commits
together. Stars participate in all subsequent kicks, drifts and gravity
solves. Rebuilding the mesh for rollback and measuring binding energy before
and after births make this a small-box implementation.

## Records and restart

- `sources.tsv` gives the expected **locked** SFR in solar masses per physical
  year, expected and drawn masses per step and instantaneous gas inventories.
  From `formed` on, the columns are cumulative. Mass is in box units, stellar
  momentum is the sum of peculiar birth momenta in box mass × km/s and
  energies are in box mass × (km/s)². The final two columns sum the signed
  scaled changes a² (supernovae + heating − cooling − stellar heat) and
  a (W after transfers − W before transfers). Subtract both when comparing
  thermal + kinetic + deferred work + `released` with its initial value.
  When enabled, also subtract `scaled_wind` from `winds.tsv` and
  `scaled_exchange` from `holes.tsv`.
- Serial `births.tsv` or divided `births-rank-NNNNNN.tsv` gives each star's
  ID, parent, step, activation epoch, elapsed
  seconds, mass, metal mass, removed heat, comoving position and velocity u.
  Gas, dark matter and stars occupy consecutive disjoint ranges of namespace
  zero. Each cell keeps its original index during evolution. The accepted
  step number and cell ID key each draw. Combine all writer files in step
  and ID order, including ranks that no longer participate after a restart.
- `Universe::sources()` exposes both budgets and `expected_by_cell` in box
  mass units, including cells that drew no particle. This is the mass used
  for per-cell credit.
- With winds, `winds.tsv` records the fraction, target loading, cumulative
  earned and spent energy, current reserve in joules, event count and total
  mass kicked in kg. Only spending changes the gas kinetic energy. For the
  scaled energy check subtract `scaled_wind` as well as the two source
  changes above. It accumulates a² times each debit divided by MV² at the
  epoch of the kick, even if some energy was reserved at an earlier epoch.
  An event mass is independent of whether the gas ever leaves a galaxy.
- Distributed wind runs use `C3part03` for all clocks. The writer
  adds the local unspent joules to each gas record and the global
  wind budgets to the header. All readers must specify the original
  wind controls and next clock. Only rank zero writes `winds.tsv`.
- Thermal MPI runs use `C3part02` with `--particle-blocks` and `C3part01`
  otherwise for `restart.bin` and all epoch files, including one-rank
  runs. Repeat with the same arguments and directory
  to continue. Only the end time, wall budget and rank count need vary.
  One-rank MPI can also resume older undivided files.
- Serial runs use the SHA-256 checked `C3star01` format for stars alone,
  `C3wind01` with winds or `C3k08v01`
  with a BH and optional winds. Both wind modes preserve cell reserves and
  cumulative debits. Repeat the command with the same settings and directory
  to resume, optionally increasing the end epoch. The reader checks the
  cosmology, accuracy, seed, units, target mass and calibration. It restores
  the two budgets, per-cell expectations, counters, gas and both particle
  catalogues, then rebuilds geometry and gravity at the common endpoint.
  Legacy source-free files keep their own format. Histories append, so use
  a fresh output directory for an independent run.

The [integration tests](../../crates/galaxy-sim/tests/cosmic_stars.rs) cover
the physical-unit reference, sampled and unsampled transfers, gravity,
rollback, replay, unsupported inputs, driver output and work in physical
units. The ten source cases passed separately on REANA at `9b90566a`.
The dense fixture exercises the interface. A resolved galaxy-formation
comparison still requires the [C1 and C2 checks](../ROADMAP.md#c3--galaxy-formation-in-large-scale-structure).
