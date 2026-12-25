# Black holes in galaxies: results

Black holes in the galaxy program now swallow gas, heat the gas around them and merge. All quick tests of the
[protocol](PROTOCOL.md) pass. The heated bubble fails its limit on 32³ cells and **passes on 64³ cells**. The long galaxy runs with holes waited for this
and have started.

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
| **The same on 64³ cells**, amendment 1 | exponent 0.585, error 0.45 times | 0.6 ± 0.03, error ≤ 0.6 times | pass |

**The failed bubble.** The radius is 3 to 10% larger than the exact one in the fitted interval. The front lies 0.4 to 0.6 cells too far out,
more at the start than at the end, so the growth looks too slow. The energy is right: 0.3500 after a time of 0.35 at a rate of one. The smeared shock of a coarse mesh would do this. The run on 64³ cells confirms it.

| Time | Radius | Exact radius | Too far out, in cells |
| ---: | ---: | ---: | ---: |
| 0.075 | 0.2043 | 0.1860 | 0.59 |
| 0.150 | 0.2993 | 0.2819 | 0.56 |
| 0.225 | 0.3735 | 0.3596 | 0.45 |
| 0.300 | 0.4399 | 0.4273 | 0.40 |

**The finer bubble.** Both meshes ran again with the steady source of amendment 4. The 32³ bubble still fails its own limit, with an
exponent of 0.557.

<!-- replay: python3 bubble.py verdict -->

| | 32³ | 64³ | Limit for 64³ | |
| --- | ---: | ---: | --- | --- |
| Exponent | 0.557 | 0.585 | 0.6 ± 0.03 | pass |
| Largest distance from the exact radius | 0.0184 | 0.0082 | 0.0110 (0.6 times 32³) | pass |

The fit uses the ten radii between 0.18 and 0.45. Each run stops at the first radius beyond 0.45.

<!-- replay: python3 bubble.py radii -->

| Time | Exact radius | 32³ | 64³ | 32³ too far out | 64³ too far out |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.075 | 0.1860 | 0.2044 | 0.1939 | 9.9% | 4.2% |
| 0.125 | 0.2527 | 0.2705 | 0.2602 | 7.1% | 3.0% |
| 0.175 | 0.3092 | 0.3245 | 0.3171 | 4.9% | 2.5% |
| 0.225 | 0.3596 | 0.3739 | 0.3676 | 4.0% | 2.2% |
| 0.275 | 0.4056 | 0.4209 | 0.4138 | 3.8% | 2.0% |
| 0.325 | 0.4483 | 0.4631 | 0.4567 | 3.3% | 1.9% |

- Half the cell size leaves less than half the distance. The front still lies outside the exact radius at every time, so the exponent stays a little
  below 0.6.
- The energy supplied is 0.3250 after a time of 0.325 at a rate of one. The swallowed gas took 1.3 × 10⁻³ of energy along, which is 0.4% of the
  supply (limit 1%).
- All radii are in [bubble.tsv](bubble.tsv). The 64³ run took 8.6 hours on one node with 96 cores.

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

The second command takes close to an hour and ends with the failure above. The finer bubble needs a cluster node:

```sh
cargo test --release -p galaxy-sim --test holes a_finer_mesh -- --include-ignored --nocapture
```
