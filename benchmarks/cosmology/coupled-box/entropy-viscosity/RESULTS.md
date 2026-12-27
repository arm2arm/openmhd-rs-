# Conservative heat exchange in one layer step

All twelve trials passed the [first-step checks](PROTOCOL.md) on REANA.
Every [paired baseline](../paired-impulse/RESULTS.md) still fails the
local entropy limit. A new, explicitly dissipative exchange moved
momentum and energy across adjacent planes. It kept the mass fluxes,
dark matter and integrated work of the baseline. The independent
[reader](check_viscosity.py) recovered each transfer from the original
[Heun endpoint](../entropy-faces/RESULTS.md), including the closing
gravitational impulse and its work.

The table reports actual heat gain divided by the summed pre-exchange
thermal deficits, and by the thermal energy immediately before viscosity.
The last two columns give minimum and central K/K₀ after the closing
kick. C is the number of log(a) intervals in the original history. Only
the first interval ran, so the two clocks stop at different times.

| Flux | N | C | Heat / deficit | Heat / thermal | Peak Δq magnitude | Min K/K₀ | Central K/K₀ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Drift | 8 | 192 | 2.688 | 1.38661e-04 | 3.64450e-06 | 1.00023570 | 1.00386339 |
| Drift | 8 | 384 | 2.687 | 6.89033e-05 | 1.80726e-06 | 1.00011670 | 1.00193057 |
| Drift | 16 | 192 | 3.858 | 1.13971e-03 | 1.22188e-04 | 1.00004373 | 1.00435013 |
| Drift | 16 | 384 | 3.864 | 5.71170e-04 | 6.11989e-05 | 1.00002177 | 1.00217719 |
| Drift | 32 | 192 | 3.392 | 2.83572e-04 | 5.24759e-05 | 1.00000405 | 1.00146430 |
| Drift | 32 | 384 | 3.394 | 1.40395e-04 | 2.60698e-05 | 1.00000202 | 1.00072824 |
| Linear | 8 | 192 | 2.378 | 1.86928e-04 | 4.18462e-06 | 1.00032645 | 1.00319482 |
| Linear | 8 | 384 | 2.378 | 9.32809e-05 | 2.09059e-06 | 1.00016238 | 1.00159281 |
| Linear | 16 | 192 | 2.356 | 6.84422e-05 | 1.07946e-05 | 1.00003655 | 1.00201521 |
| Linear | 16 | 384 | 2.374 | 3.48216e-05 | 5.38806e-06 | 1.00001759 | 1.00100696 |
| Linear | 32 | 192 | 2.776 | 2.83847e-05 | 3.02942e-06 | 1.00000238 | 1.00058433 |
| Linear | 32 | 384 | 2.768 | 1.40282e-05 | 1.48743e-06 | 1.00000111 | 1.00029154 |

Viscosity used at most 0.0630% of the incoming kinetic energy. The
largest coefficient sum divided by plane mass was 0.04485 or less,
below the bound of 0.5. This left substantial room in the heat supply
condition. It also dissipated more than twice the minimum needed in
every case. A neighbor of a deficient plane can heat up even when its
own deficit is zero.

Halving the log interval roughly halved the energy converted on the
first step. At fixed clock the limited-linear gain per thermal energy
decreased on both refinements. Drift peaked at 16³. This is insufficient
evidence of convergence at a common physical time. The central rise
includes both the preceding fluid transport and the new exchange.
The diagnostic cannot restart and has no default effect. A controlled
smooth-flow convergence test must distinguish added viscosity from
the pre-existing averaging error before a longer shock run.

## Replay

The [receipts](rows/provenance.json) cover eight Rust tests, five
synthetic reader tests and twelve independent layer workflows. The
Rust executables share revision `4dc796b0fb`. The [full report](results.json)
includes signed-work checks through the accounting verdict, heat totals,
velocity changes, coefficients and SHA-256 digests of each CSV and ledger.
From this directory run

```sh
python3 -B check_viscosity.py rows > /tmp/entropy-viscosity.json
cmp results.json /tmp/entropy-viscosity.json
```
