# Pressure response near the Picard stop

At the last accepted step of the stopped run, the pressure part
of the iteration had a spectral radius of 0.5174. The finer clock
gave 0.2418 at the same epoch. A larger magnitude means that the
most persistent pressure error would decay more slowly under
the local linear approximation. The calculation holds the
gravitational loads fixed. It cannot determine convergence of the
coupled iteration at the rejected step.

## Matched closing states

The [six series](modes.json) cover every accepted step of the
[final group](../RESULTS.md#the-final-group-stopped-at-the-iteration-limit).
These rows use the last scale factor available on both clocks.
The reversible column uses only the derivative of the adiabatic
term at the same recorded widths. The total includes the quadratic
pressure. The two spectral radii are not additive.

| Layers | Clock | Step | Iterations | Reversible | Total |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 192 | 192 | 10 | 0.00243 | 0.14934 |
| 16 | 384 | 384 | 8 | 0.00061 | 0.07380 |
| 32 | 192 | 192 | 16 | 0.03187 | 0.27470 |
| 32 | 384 | 384 | 11 | 0.00802 | 0.13199 |
| 64 | 192 | 172 | 32 | 0.13133 | 0.51742 |
| 64 | 384 | 344 | 15 | 0.03308 | 0.24177 |

On 64 layers with the 192 clock, the total rose from 0.24957 at
step 128 to 0.43949 at 160 and 0.51742 at 172. At step 172
the least gas width was 0.00152650. The matched finer run gave
0.00152652. The peak pressures were 0.00072356 and 0.00072360.
The finer series reached its maximum pressure response of 0.26602
at step 377. The final accepted change on the coarser clock was
3.58 × 10⁻¹³ before the next solve stopped.

## Replay

All eleven [slope and spectrum controls](controls/provenance.json)
passed on REANA. The largest relative eigenvector residual was
below 4.65 × 10⁻¹³ for the [scaled cyclic pencil](PROTOCOL.md).
Run `python3 -B pressure_modes.py` from this directory. The script
verifies the receipt, original terminal error or completion marker,
the measured widths, stored loads and clocks. It never advances
a particle or reconstructs a missing iterate.
