# Black holes in galaxies: results

Black holes in the galaxy program now swallow gas, heat the gas around them and merge. All quick tests of the
[protocol](PROTOCOL.md) pass. **The heated bubble on 32³ cells fails its limit.** A finer run is on its way, and the long galaxy runs wait for it.

## Stage 1: parts

| Test | Result | Limit | |
| --- | --- | --- | --- |
| Density, speed of sound and velocity around a hole | ≤ 1e-10 | 1e-10 | pass |
| Eddington luminosity for 10⁸ M☉ | within 1% | 1% of 1.26 × 10⁴⁶ erg/s | pass |
| Growth at the Bondi rate, by a factor of 2 | error 1.7e-3, order 0.99 | 1%, order ≥ 0.9 | pass |
| Growth at the Eddington rate, by a factor of 2 | error 6.0e-4, order 1.00 | 1%, order ≥ 0.9 | pass |
| Mass, momentum, metals and energy, two holes that share cells | ≤ 1e-12 | 1e-12 | pass |
| No cell loses more than half its mass | holds | exact | pass |
| Rule for mergers of holes | holds | exact | pass |
| Restart; 1 and 4 threads | identical | identical | pass |
| A galaxy without holes, 10 million years | identical to the program before | identical | pass |
| **Shock radius around a steady source, 32³ cells** | **exponent 0.554** | 0.6 ± 0.03 | **fail** |
| The same on 64³ cells, amendment 1 | running | 0.6 ± 0.03, error ≤ 0.6 times | open |

**The failed bubble.** The radius is 3 to 10% larger than the exact one in the fitted interval. The front lies 0.4 to 0.6 cells too far out,
more at the start than at the end, so the growth looks too slow. The energy is right: 0.3500 after a time of 0.35 at a rate of one. The smeared shock of a coarse mesh would do this. The run on 64³ cells tests that.

| Time | Radius | Exact radius | Too far out, in cells |
| ---: | ---: | ---: | ---: |
| 0.075 | 0.2043 | 0.1860 | 0.59 |
| 0.150 | 0.2993 | 0.2819 | 0.56 |
| 0.225 | 0.3735 | 0.3596 | 0.45 |
| 0.300 | 0.4399 | 0.4273 | 0.40 |

## A first look at a galaxy

One galaxy at level 1 with a hole of 10⁷ M☉, for 20 million years. This is a check of the program and not Stage 2.

- The hole gains 0.9% of its mass, nearly all in the first 5 million years. Then its own heat keeps the gas away.
- It stays within 0.06 kpc of the centre of the bulge.
- Cooling now covers gas above 10⁸ K (amendment 2). The model refuses 7 cell steps instead of 44,697. The mass of the hole
  changes by less than 0.003%.

## Repeat

```sh
cargo test --release -p galaxy-sim --test holes
cargo test --release -p galaxy-sim --test holes steady_heating -- --include-ignored --nocapture
cargo run --release -p galaxy-sim --example galaxy -- alone 1 0.02 1 FOLDER 1e7
```

The second command takes close to an hour and ends with the failure above.
