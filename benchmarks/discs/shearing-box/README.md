# Gas disc box: results

Measured on 25 December 2026 with the tests in the [protocol](PROTOCOL.md).

**The box follows a gas disc with its own gravity.** It reproduces the orbit, waves
that the shear winds up, and the break-up of a heavy layer. There is no magnetic
field and no dust yet.

## A layer with its own gravity

A wave in a heavy layer (Q = 0.5) should grow by a factor of 45.6 until t = 4 / Ω.

| Cells per unit length | t = 1 | t = 2 | t = 3 | t = 4 | Largest error |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 6 | 1.98 | 5.69 | 15.4 | 39.2 | 14% |
| 9 | 1.90 | 5.71 | 15.8 | 41.5 | 9% |
| 12 | | 5.84 | 16.2 | 42.9 | 6% |
| Exact | 1.99 | 6.03 | 17.0 | 45.6 | |

The wave in a lighter layer (Q = 1) grows to 1.51 and comes back, as it should. The
largest error is 5% with 6 cells and 4% with 9 cells. The error hardly falls there.
The irregular cells make noise of about 1% of the density, against a wave of 3%. The
test does not separate the two.

A layer at rest keeps its profile to 2.0% with 6 cells and 1.1% with 9 cells.

## Orbit and gravity

| Test | Coarse | Fine |
| --- | ---: | ---: |
| Wave that the shear winds up, 16, 32 and 64 cells | 18% | 4%, then 0.9% |
| Gaussian layer, 16³ and 32³ grid | 0.6% | 0.2% |
| Wave in a layer, 16³ and 32³ grid | 7% | 1.4% |

Cooling with a fixed time β / Ω matches the exact decay of the heat to rounding errors.
The orbit test gives the same bits with 1, 2 and 5 processes.

## Limits

- The heavy layer breaks up too slowly at all three resolutions.
- Gas cannot leave the box at the top. The walls are closed.
- Magnetic fields need a vector potential that slides with the sides. That is not built.
