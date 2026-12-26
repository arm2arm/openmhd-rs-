# Local entropy still falls when the closing impulse balances work

**All twelve first steps failed the local entropy condition.** Both
[regression tests](PROTOCOL.md#controls) and the independent checks of
transport, energy, momentum and the corrected impulse passed. We stopped
before longer histories. The common 3D force, shock and later heating
remain unresolved.

## What changed in one step

The reflected impulses lowered the sum of absolute gravitational heat
residuals from 6.56 × 10⁻¹⁰–1.99 × 10⁻⁸ to at most 1.25 × 10⁻²¹.
Every case retained positive pressure. Both the central entropy ratio
and total thermal energy divided by its adiabatic lower bound were above
one. The smallest plane entropy divided by its initial value fell below
one by 1.94 × 10⁻⁵ to 1.33 × 10⁻³, exceeding the allowed 10⁻¹⁰.
A global energy check alone would miss this failure.

The 8³ adjustments amounted to 34–36% of the absolute closing impulse.
Even at 32³ they exceeded 3%. The symmetry construction does not give a
local 3D force law. It removes one source of thermal error and leaves a
separate problem in the transport step.

| Face update | N | Clock | Min K/K₀ | Central K/K₀ | Thermal ratio | Relative impulse change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| drift | 8 | 192 | 0.99976429 | 1.00386339 | 1.00228151 | 0.35638460 |
| drift | 8 | 384 | 0.99988330 | 1.00193057 | 1.00113865 | 0.35656450 |
| drift | 16 | 192 | 0.99867459 | 1.00323090 | 1.00105370 | 0.09198835 |
| drift | 16 | 384 | 0.99933849 | 1.00161610 | 1.00052525 | 0.09255499 |
| drift | 32 | 192 | 0.99951250 | 1.00142324 | 1.00027829 | 0.03398414 |
| drift | 32 | 384 | 0.99975847 | 1.00070919 | 1.00013820 | 0.03407774 |
| linear | 8 | 192 | 0.99947571 | 1.00319482 | 1.00186821 | 0.34472389 |
| linear | 8 | 384 | 0.99973890 | 1.00159281 | 1.00093018 | 0.34484682 |
| linear | 16 | 192 | 0.99985030 | 1.00201521 | 1.00081125 | 0.03731355 |
| linear | 16 | 384 | 0.99992542 | 1.00100622 | 1.00040335 | 0.03702793 |
| linear | 32 | 192 | 0.99996106 | 1.00058433 | 1.00016824 | 0.03042512 |
| linear | 32 | 384 | 0.99998060 | 1.00029154 | 1.00008374 | 0.03054933 |

## Replay

The [receipts](rows/provenance.json) give the exact release build and all
14 REANA commands. Each used four CPU threads and 10 GiB. Only the first
interval of each 192 or 384 step clock ran. Recompute the
[measured values](results.json) with `python3 -B check.py rows` from
this directory. A complete report and exit code 1 reproduce the physical
failure. An exception indicates an incomplete record or failure of a
separate accounting check.
