# Finer layers reduce early heating, but the jump remains unresolved

Doubling the layer count reduced the excess heat before the cold
fold from 8.95% to 2.49%. Both 128-layer clocks reached a = 0.625.
**None of 563 post-fold frames supported a common ideal jump.**
The entropy discrepancy looked smaller when each grid chose its
own flanks. That result reversed on the same physical intervals.

## Before the fold

At a = 0.3990756424 use the integrated heat in the reversible
trajectory as the denominator, retaining the actual gas compression
in each run. The [first release](through-98.json) pairs both models
at each clock and checks their identical initial records.

| Layers | Clock | Excess internal energy | Change in central density |
| ---: | ---: | ---: | ---: |
| 64 | 384 | 8.95000% | −8.91850% |
| 128 | 384 | 2.49363% | −2.79320% |
| 128 | 768 | 2.49365% | −2.79321% |

The compression-only pressure acts before any particle reversal.
Halving the step changes this early heat difference by less than
0.00002 percentage points at 128 layers. Refining the gas also
refines the dark matter and its represented field.

## Through the particle crossing

The [second release](through-128.json) reached a = 0.460504. Both
[full histories](through-192.json) reproduced their earlier accepted
states byte for byte. Interpolated central reversal occurred at
a = 0.43383406 and 0.43383399 on clocks 384 and 768. These labels
span half the initial separation of the 64-layer neighbours.

| Clock | Frames after a = 0.4 | Incompatible jump | Disjoint entropy | Disjoint entropy after reversal | Overlap |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 384 | 188 | 103 | 85 | 51 | 0 |
| 768 | 375 | 207 | 168 | 100 | 0 |

Counts agree on both sides. The fourth column counts candidates
that passed the pressure, density and velocity checks but failed
the common entropy test. The next column is a subset. At a = 0.625
the ratios of internal energy to adiabatic heat at the actual gas
density were 1.60119 and 1.60133. The earlier 64-layer result at
clock 384 was 1.76805. On the common 16 mass intervals, the maximum
absolute final density change was 0.05533 on doubling the grid at
clock 384 and 0.0001042 on doubling the clock at 128 layers.

## The sampling intervals change the comparison

The [fixed-interval reduction](WIDTHS.md) uses each moving flank of
the original 64-layer run as a physical interval. It integrates
mass, momentum and pressure there from the other trajectories.
Write the fractional shortfall as the smallest required entropy
ratio divided by the largest measured one, less one. Keep it
undefined if earlier tests exclude a joint jump.

For the first 60 common frames after the fold, through a = 0.460504,
the median shortfall on the right fell from 30.53% to 3.85% at
clock 384 when each grid selected its own peak and layers. All 60
differences had this sign. On common physical intervals, only 36
of these epochs still admitted a comparison. The other 24 comprised
19 with inseparable flanks and five with incompatible jumps.
At every one of the 36 comparable epochs, the 128-layer shortfall
exceeded the 64-layer value. The median paired increase was 14.77
percentage points. The fixed-interval median shortfall was 47.53%
using the mean pressure and density and 49.44% using the mass mean
of log entropy. Both clocks gave these values to displayed precision.

Across all 188 common post-fold epochs no later fixed case passed
the first screens. With the mean pressure and density, each side
had 129 inseparable cases, 23 incompatible jumps and 36 entropy
failures. Neither entropy convention yielded overlap. The original
grid mapped onto itself to within 2.00 × 10⁻¹⁵ in absolute value.
The [376 records](widths.json) keep both sides, the actual intervals
and the available comparison counts. A smaller gap measured on
different gas cannot establish convergence of a shock.

## Numerical checks and replay

The two long histories needed 5,522 and 10,694 iterations, with
peaks of 17 and 15 per step. The largest undamped changes stayed
below 5 × 10⁻¹³. Maximum absolute mechanical residuals stayed below
4.44 × 10⁻¹⁹ and the accumulated expansion residuals were
−4.36034 × 10⁻¹⁰ and −1.09008 × 10⁻¹⁰. The original 64-layer
[iteration stop](../RESULTS.md#the-final-group-stopped-at-the-iteration-limit)
remains a separate observation.

The [40 REANA records](rows/provenance.json) include 25 Rust controls,
seven reader controls and eight runs at `3744db2758`. The [seven
fixed-interval controls](width-controls/provenance.json) ran before
the retrospective reduction. With NumPy and one BLAS thread, from
this directory run

~~~sh
python3 -B refine.py rows --through 98
python3 -B refine.py rows --through 128
python3 -B refine.py rows --through 192
python3 -B widths.py rows --through 192
~~~

Together the first three commands replay 3,096 intervals including
prefixes. Use `--scalar` for direct Python integration instead of
the array evaluation. The fourth command needs only the standard
library. The [protocol](PROTOCOL.md) keeps the engineering checks
separate from the physical jump measurements.
