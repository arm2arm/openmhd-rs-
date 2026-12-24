# Cooling, star formation and feedback in one gas cell: results

24 December 2026. All checks of [PROTOCOL.md](PROTOCOL.md) pass. They cover the
local physics in a cell of fixed volume, without neighbours, gravity or flow.
No galaxy or cosmological run uses this code yet.

## What the code does

`crates/galaxy-ism` contains:

- cooling of hydrogen and helium in ionization equilibrium (Katz, Weinberg &
  Hernquist 1996), with an ultraviolet and a microwave background;
- the two-phase gas of Springel & Hernquist (2003): cold clouds inside hot gas;
- stars that form from the clouds, with 10% of their mass returned at once;
- supernovae that heat the hot gas and evaporate clouds;
- metals as a passive tracer.

Supernova energy enters the gas once, through the published equations. Mass,
metals and energy are conserved to `1e-10` in every step of every test.

## Accuracy

Each history uses five time steps, each half as long as the one before. Heating
towards an equilibrium uses six, as registered. The limit for the finest step is
`1e-3`, and for the order 0.9.

| Case | Finest error | Order |
| --- | --- | --- |
| Hot gas relaxes under supernova heating (`IS-O01`) | 7.2e-4 | 0.996 |
| Hot gas condenses into clouds (`IS-O02`) | 1.5e-5 | 1.000 |
| Clouds inside gas of 20,000 K (`IS-O03`) | 2.3e-4 | 0.999 |
| Clouds inside heated gas (`IS-O04-SYN`) | 2.7e-7 | 1.000 |
| Exponential cooling (`IS-L01`) | 7.2e-4 | 0.996 |
| Cooling to an equilibrium (`IS-L02`) | 6.5e-4 | 0.996 |
| Heating to an equilibrium (`IS-L02`) | 5.9e-4 | 0.998 |

| Other check | Result | Limit |
| --- | --- | --- |
| Cooling and ionization coefficients | 5.0e-14 | 1e-10 |
| Ion densities | 5.0e-14 | 1e-10 |
| Gross cooling and heating | 1.0e-15 | 1e-10 |
| Temperature recovered from the energy | 1.1e-15 | 1e-10 |
| Time at which star formation ends (`IS-O06`) | 3.9e-6 of the first step | 1e-3 |

As a check of the whole cycle, hot gas at ten times the threshold density starts
at a million kelvin. It cools, forms clouds and settles at the published
equilibrium energy to 0.7%. After 100 million years, 11% of its mass is in stars.

## Density above which stars form

The model derives this threshold from its other parameters. The result depends
strongly on one convention: whether gas of 10,000 K, where the two regimes meet,
counts as neutral or as ionized.

| Convention | No ultraviolet background | Background of today | Background at redshift 2 |
| --- | --- | --- | --- |
| Neutral, as in our specification | 0.662 | 0.664 | 0.724 |
| Ionized | 0.130 | 0.131 | 0.156 |

Values are hydrogen nuclei per cubic centimetre. The ionized convention
reproduces the 0.13 cm⁻³ that
[Vogelsberger et al. (2013)](https://arxiv.org/abs/1305.2913) adopt for this
model, with a star formation time of 2.2 instead of our 2.1 thousand million
years. The code offers both and keeps the neutral one as the default, because the
specification registered it. **The choice must be fixed before the first galaxy.**
The ionized convention is recommended.

The columns with a background use the table of Faucher-Giguère (2020). It isn't
in this repository because its licence for redistribution is not verified.

## Cost

One step of one cell takes 10 to 30 microseconds on one core of an Apple laptop.
Each step solves for the temperature and ion densities several times. A table of
rates can reduce this later.

## Reproduce

```sh
cargo test -p galaxy-ism -- --nocapture
cargo run --release -p galaxy-ism --example effective_equation_of_state [FG20_TABLE [REDSHIFT]]
python3 benchmarks/g3/one-zone/oracle.py OUTPUT_DIRECTORY   # needs mpmath, NumPy and SciPy
```

The reference values are in [reference/](reference/).

## Limits

- The search for roots samples a grid. It does not prove that no root was missed.
- Gas below 1,000 K or above 100 million K is refused. Gas in an expanding
  universe becomes colder than this, so a cosmological run needs an extension.
- Each step forms its own packet of stars. A galaxy needs the random star
  particles of the published model, which are not implemented.
- There are no galactic winds, metal cooling, self-shielding or black holes.
