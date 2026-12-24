# Cooling, star formation and feedback in one gas cell

Registered on 24 December 2026, before the first run of the new code.

## Purpose

This is the first executable part of galaxy stage G3. One gas cell of fixed
volume cools, forms cold clouds and stars, and is heated by supernovae. It has no
neighbours, gravity or flow. The equations and their sources are in
[COOLING_RATES_SPEC.md](../../../docs/galaxy/COOLING_RATES_SPEC.md) and
[ISM_STAR_FORMATION_SPEC.md](../../../docs/galaxy/ISM_STAR_FORMATION_SPEC.md).
The new crate is `crates/galaxy-ism`.

A pass qualifies the local physics only. It doesn't qualify a galaxy, a
cosmological box, or the coupling to the moving-mesh solver.

## Checks and limits

The limits are those of the two specifications. None is relaxed.

| Check | Specification case | Limit |
| --- | --- | --- |
| 10 cooling and 7 ionization coefficients at 7 temperatures | `CR-C01` | `1e-10` relative |
| Ion fractions at 5 densities and 7 temperatures, no ultraviolet background | `CR-C02`, zero background | nuclei and charge `1e-12`; energy to temperature and back `1e-10` |
| The same with a synthetic ultraviolet background | addition | as above |
| Exchange with the microwave background | `CR-C05` | `1e-12` between unit systems; exact zero and sign |
| Ultraviolet table parser and interpolation | `CR-C04-SYN`, `-MALFORM`, `-EDGE` | exact nodes; `1e-12` between nodes; typed errors |
| Published source equations (1)–(10) | `ism-algebra` | `1e-12` |
| Equilibrium cold fraction, Eq. (18) and with full rates | `ism-equilibrium-threshold` | residual `1e-12`; energy jump at the threshold `1e-8` |
| Relaxation of the hot gas | `IS-O01` | finest error `1e-3`, order at least 0.9 |
| Clouds and hot gas, condensing | `IS-O02` | finest error `1e-3`, order at least 0.9, ledgers `1e-10` |
| Clouds and hot gas below 10⁵ K | `IS-O03` | as above |
| Clouds and hot gas, heated | `IS-O04-SYN` | as above |
| Star formation ends when the density falls below the threshold | `IS-O06` | event time within `1e-3` of the first step |
| Constant and exponential cooling | `IS-L01` | exact discrete solution `1e-10`; exponential finest error `1e-3`, order at least 0.9 |
| Approach to a thermal equilibrium | `IS-L02` | no crossing; finest error `1e-3`, order at least 0.9 |
| Metals of a closed box | `IS-METAL` | `1e-10`; typed range errors |

The reference values come from `oracle.py`. It is written separately from the
Rust code and uses 80-digit arithmetic for the coefficients and ion fractions.

## Differences from the specification

These choices are fixed here, before any result.

1. **Root search.** The specification asks for a proof, by interval arithmetic,
   that every root was found. This version searches the registered grid nodes for
   sign changes and refines each one. It can miss two roots inside one grid
   interval. Its name is `scanned-root-inventory-v1`. The electron density is not
   affected, because its equation has one root.
2. **Time reference.** The reference histories use double precision with an
   adaptive implicit method of order five and a check with an explicit method of
   order eight, instead of 80 digits. The two must agree to `1e-8`.
3. **Where the checks run.** They take seconds and run as unit tests in CI.
4. **Ultraviolet background.** The selected table of Faucher-Giguère (2020) has no
   verified licence for redistribution. The code reads it from a private file and
   checks its hash. CI uses a synthetic table.

## Not covered

Random star particles, galactic winds, delayed mass return, metal cooling,
self-shielding, black holes, and every coupled run.

## Amendment 1, 24 December 2026: star particles and cold gas

Written before the code it describes and before any result of it.

**Star particles, `smooth-regulation-random-stars-v1`.** The first version turns
every step into its own packet of stars. A galaxy would need too many particles.
The published model draws star particles at random, Eq. (39). This variant keeps
the smooth solution for cooling, evaporation, supernova heating and new metals.
Only the locked mass `L` of a step is treated at random:

- It stays in the cell as cloud mass until a star particle is drawn.
- The particle has the mass `m = max(min(target, half the gas), L)` and appears
  with the probability `L / m`. The mean locked mass is therefore exactly `L`,
  and no probability is cut off.
- The particle takes gas from both phases in proportion, with its metals. The
  phases keep their specific energies.
- The random number comes from SHA-256 of the seed, the cell identity and the
  step counter, as in the specification. It doesn't depend on the order of cells,
  threads or processes.

The specification proposes another variant, in which each random event also
carries its own supernova energy. It limits a particle to about a thousandth of a
cell near the threshold and is not practical for galaxies.

| Check | Limit |
| --- | --- |
| Random numbers equal those of an independent program | exact bits |
| `10^6` draws with probabilities 0.01 and 0.1: mean and variance | 5 standard errors; 2% |
| Mass and metals of gas plus stars in every step | `1e-10` |
| 256 cells over 100 million years: mean stellar mass against the smooth solution | 5 standard errors plus 1% |
| Half and a quarter of the particle mass: variance of the stellar mass | falls each time |
| Same seed in another order of cells | exact bits |

**Cold gas, `kwh96-extended-cold-v1`.** Gas in an expanding universe cools below
1,000 K before the first stars. An option evaluates the same formulas down to
0.01 K. Collisions with electrons then vanish, and only recombination, heating by
the background and the exchange with the microwave background remain. This is an
extrapolation of the recombination fits, not a new measurement, and there are no
molecules. The default interval doesn't change.

| Check | Limit |
| --- | --- |
| Energy grows with temperature from 0.01 K to 1e8 K, with and without a background | every interval of a 256-per-decade grid |
| Energy to temperature and back | `1e-10` |
| Neutral gas without a background exchanges no energy at 10 K | exact zero |
| Results at and above 1,000 K equal those of the default | exact bits |

