# A single black hole in an expanding gas box

The [protocol](PROTOCOL.md) covers the optional [K08 source](../../../docs/galaxy/COSMIC_BLACK_HOLE.md).
These are short numerical controls on synthetic gas. They do not measure
the response of a resolved galaxy to AGN feedback.

## Growth and conservation

For a uniform, replenished bath the exact Eddington solution after 0.2
e-folding times is M₀ exp(0.2). The explicit update underestimates that
mass by progressively smaller amounts.

| Steps | Relative mass deficit | Previous error / error |
| ---: | ---: | ---: |
| 8 | 2.45607817 × 10⁻³ | — |
| 16 | 1.23891194 × 10⁻³ | 1.982 |
| 32 | 6.22214324 × 10⁻⁴ | 1.991 |

The factors satisfy the first-order interval [1.9, 2.1). The uniform
1 and 50 km/s tests exercised Eddington- and Bondi-limited accretion,
respectively. Both passed the registered transfer and boost checks.
The depleted-gas test reduced seed and active mass transfers. Its heat
followed the mass actually transferred. The periodic host test excluded
a distant star and latched at the stellar-mass threshold without heating
the gas in that interval.

## Coupled steps

The 4³ dense fixture has live gas, dark matter, stellar births, wind
credit and one black hole. Its radius of 245 physical kpc/h is deliberately
large. The table shows the measured stellar mass inside that aperture,
the hole mass, and active accretion and heat in the last step. Mass is in
10¹⁰ solar masses/h and heat in those mass units times (km/s)².

| Scale factor | Enclosed stars | Hole | Accreted | Heat |
| ---: | ---: | ---: | ---: | ---: |
| 0.010100 | 7.018154 | 0.002000000000 | 0 | 0 |
| 0.010101 | 7.088183 | 0.002000115946 | 1.15946303 × 10⁻⁷ | 52.103670 |
| 0.010102 | 7.158199 | 0.002000231905 | 1.15958765 × 10⁻⁷ | 52.109270 |

At 0.010100 the seed came from gas. Its host already qualified. Replays
from the pending, newly active and growing states preserved checkpoint
bytes and forces. Rebuilding the collisionless catalogue with stars and
the hole as additional dark particles reproduced the forces and energies.
In a separate 1 kpc/h aperture test the hole stayed frozen while moving
under gravity. Driver output, restart rejection and rollback also passed.

## Execution

**25/25 passed on the final source snapshot.** The [case record](checks.json)
lists five source tests, five coupled tests, ten stellar regressions and five
source-free regressions. Each workflow receipt matched the compiled binary
and reported a successful exit. Each output named the requested exact test
and reported one pass. The archive used the Cargo files, toolchain,
`apps` and `crates` at `4dfb0568` with the changed solver, driver and
test files listed by hash in that record.

On 26 December 2026 the first eight K08 checks and fifteen short regression
controls passed in separate REANA workflows. The source archive SHA-256
was `62d9c03f2ffe84a7f73f903277b93efd5648f093d04b74ed8532c78fc194fdd3`.
Two further tests were then added without changing the solver or limits.

Both additional controls passed. Across the periodic boundary the seed
formed at the lower potential sampled by the lighter neighbour, away
from the supplied dark tracer. At a = 0.8 the physical duration of an
active step satisfied the registered upper limit of 0.05 Eddington times.

The release build used Rust 1.101.0, the locked workspace and LTO off.
Each exact case requested one CPU and 4 GiB, with one thread each for
Rust tests, Rayon, OpenMP and OpenBLAS. The observed CPU cgroup reported
`max 100000`, so the receipt cannot establish a one-core quota. The tests
ran on REANA. The full workspace test suite, long 32³ collapse, halo
zoom, galaxy comparison and distributed stellar/BH runs are outside
these checks. Earlier C1, C2 and isolated feedback failures stand.
