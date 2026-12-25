# Dust in the disc box: results

Measured on 25 December 2026 with the tests in the [protocol](PROTOCOL.md).

**Dust drifts, settles and pushes back on the gas as theory says**, for grains that
follow the gas closely up to grains that need a few orbits' angle to stop.

| Test | Coarse | Fine |
| --- | ---: | ---: |
| Sound wave, stopping time 1e-4: density of the gas | 4.8% | 1.0% |
| Sound wave, stopping time 0.1: density of the gas | 3.1% | 0.7% |
| Sound wave, stopping time 3: density of the dust | 12% | 4.9% |
| Orbit with drag, worst cell | 4.2% | 1.9% |
| Height after settling, stopping time 1, at t = 1 | 0.6618 | 0.6601 (exact 0.6597) |
| Height with diffusion | 0.583 | 0.580 (exact 0.577) |
| Heavy layer at rest: gas, dust | 1.2%, 1.3% | 1.1%, 0.7% |

The coarse and fine runs have 16 and 32 cells for the wave, 8 and 16 per unit length for
the orbit and settling, 32 and 64 levels with diffusion, and 30 and 60 for the heavy
layer. The error of the gas in the heavy layer hardly falls with finer cells. I have not
found out why.

Uniform drift decays exactly, also when the step is 500 times the stopping time. Total
momentum and energy change by less than 1e-10.

## Where the fluid fails

A fluid has one velocity at each place. Grains that stop slowly reach the middle plane
from above and below at the same time and should pass each other. With a stopping time of
5 / Ω the layer stays thin instead: its height at t = 2 is 0.04 of the first one, and
0.26 is right. Use the dust only for stopping times below about 1 / Ω.
