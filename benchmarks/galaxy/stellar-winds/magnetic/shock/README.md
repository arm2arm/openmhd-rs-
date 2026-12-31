# Convergence of the carried magnetic shock

Measured at `9cbae8879` before damping was added. The [merged interface
checks](integration/README.md) cover damping at one resolution. The
[guarded damping study](precision/README.md) measures signed bias and
absolute cell errors at N = 96, 144 and 192 and checks sensitivity to
the distant field reversal. The [shock startup comparison](core/README.md)
then tests motion and initial site offsets while separating mass
exchange, changing cell volumes and the direct damping increment.
The [first crossing study](crossing/README.md) repeats the comparison
on three new meshes, follows common cell IDs and measures the effect
of sharing magnetic heat while the shock forms.
The [entropy comparison](entropy/README.md) separates advection
through faces from changes in the gas update and checks a
zero-field control against its own planar shock solution.
The [moving-cell comparison](planar/README.md) locates the gas-only
density shortfall and tests conservative initialization, aligned faces
and an exact first pressure impulse.
The [boundary mass comparison](exchange/README.md) tracks the central
outflow and the compensating error during recovery. It tests the
Riemann solver and spatial reconstruction at fixed motion.
The [one-sided comparison](front/README.md) isolates the excess
pressure on the inner side of still-upstream faces and shows where
a pressure-only change would overcorrect.
The [pressure comparison](pressure/README.md) separates the first
accepted update, time prediction and slope refresh. It tests why
even the exact cell pressure leaves the outer face too hot.
The [joint reconstruction](subcell/README.md) infers two shock
fronts from the incoming gas. Its [live trials](subcell/live/README.md)
pass the two-spacing entropy limits on six tiles while increasing
pressure error on the quieter mesh.

The [heating option](../HEAT.md) conserves energy in this collision.
**Without damping, downstream pressure and magnetic field fail to converge.**
This is the carried-field model in `galaxy-sim`. Its Riemann solver
uses the gas alone. These results do not qualify it for strong shocks
or test the separate vector-potential MHD solver.

The [protocol](PROTOCOL.md) fixed the comparisons before the runs.
Two streams of density 1 and pressure 0.6 meet at unit speed with
γ = 5/3 and tangential Bz = 0.8. The sites follow the gas with centroid
steering. The field is the curl of a [quadratic fit](../../../../../crates/galaxy-sim/src/magnetic/carried.rs)
to the potential over two rings of neighbours. The perpendicular
[jump conditions](rows/jump.txt) give downstream density
r = 1.87534351, pressure P = 1.93699641, Bz = 0.8r and shock speed
s = 1.14240866. At t = 0.6 we select cells with centroids less than
0.6st from the midplane. N sets the nominal spacing h = 6/N. Both
transverse sizes are 8h, so this is a quasi-one-dimensional fixture.

![Pressure and field bias above, absolute errors below, for four collision series](shock.png)

The table gives signed pressure / Bz biases in percent, relative to the
jump conditions. The standard periodic box has length 6 and Courant factor 0.30. The
clock control uses 0.15. The longer box has length 9 and uses 3N/2
cells along x to keep h unchanged. Dashes mark cases outside the plan.

| N | Force alone | Heat | Heat, half Courant | Heat, longer box |
| ---: | ---: | ---: | ---: | ---: |
| 96 | −4.726 / −1.830 | −4.265 / −2.006 | −4.250 / −1.987 | −0.402 / +0.242 |
| 192 | −1.208 / −1.052 | −2.383 / −1.182 | −2.311 / −1.223 | −0.564 / −0.037 |
| 288 | +5.393 / −1.893 | −2.639 / −1.734 | — | — |
| 384 | +17.912 / −2.840 | −3.609 / −2.015 | −3.645 / −2.056 | −2.696 / −1.347 |

The box affects all three matched resolutions. At N = 96 the longer
box shifts pressure by +3.863 percentage points and Bz by +2.249.
At N = 192 the shifts are +1.819 and +1.144. At N = 384 the shifts
of +0.914 and +0.669 still exceed the 0.5-point diagnostic flag and
remove 25% and 33% of the respective absolute biases. The longer
box itself fails both monotonicity tests.

Halving the Courant factor changes pressure by +0.015 and +0.072
points at N = 96 and 192 and changes Bz by +0.019 and −0.041 points.
At N = 384 this change increases the number of outer steps from 169
to 334, but shifts the biases by only −0.036 and −0.041 points. These
are about 1% and 2% of the original biases and trigger neither flag.
Changing the box has a much larger effect on the means.

**Only the density bias decreases in magnitude on every refinement
of each heated series.** At N = 384 the mean absolute cell errors in
pressure and Bz are 10.76% and 9.23% with heat, 10.82% and 9.24% with
half the Courant factor and 10.61% and 8.92% in the longer box.

## A late pressure change in the shoulder

The field reverses sign so the transverse vector potential can be periodic.
An exact reversal at constant |B| has no magnetic pressure jump. A fit
spanning it can return a weak field.

As a timing estimate, a small disturbance in the incident gas travels toward
the midplane at 1 + √(γp + B²) ≈ 2.281. This follows by differentiating
total pressure for perpendicular, frozen-in compression at unit density.
The outward shock would meet a signal from distance d at
t₁ = d/(2.281 + s). For the original reversal at d = 1.5 this gives
t₁ ≈ 0.438. For the distant reversal at 2.25 it gives 0.657, after the
measurement. The original outer velocity jump at d = 3 gives 0.876.

At downstream fast speed c₂ = √((γP + (0.8r)²)/r) ≈ 1.709 through resting
gas, the transmitted signal would be at st₁ − c₂(t − t₁). In the original
box it would reach 0.6st by t ≈ 0.522 and 0.3st by t ≈ 0.609. These
times suggest a mechanism without identifying it uniquely. The longer
box also moves the outer velocity jump and can alter the clock.

At N = 96 the pressure biases in the original and longer boxes are
−0.38% and −0.42% near t = 0.45, before that estimated arrival. At
t = 0.6 they are −4.26% and −0.40%. The difference falls mainly in
the shoulder, 30–60% of the shock distance. Widening the box raises
shoulder pressure by 6.18, 3.14 and 2.11 points at N = 96, 192 and 384.
In the core (0–30%) the shifts are +1.46, +0.50 and −0.28 points.

## Large errors before the expected arrival

Bias is ⟨q/qₑ − 1⟩. The mean absolute cell error is ⟨|q/qₑ − 1|⟩.
Here qₑ is the exact downstream state and brackets denote volume weighting.
The second measure prevents cancellation between over- and undershoots.
For example, the longer box at N = 192 has a Bz bias of −0.037%
but a 2.775% mean absolute field error.

The heated reference at the first completed outer step past t = 0.45
already shows growing absolute errors. Only the t = 0.6 endpoints are
exactly aligned.

| N | Actual time | Pressure bias (%) | Pressure absolute (%) | Bz bias (%) | Bz absolute (%) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 96 | 0.46511 | −0.384 | 0.863 | +0.318 | 0.785 |
| 192 | 0.45394 | −0.341 | 1.609 | +0.077 | 1.549 |
| 288 | 0.45163 | −0.592 | 3.630 | −0.334 | 3.437 |
| 384 | 0.45119 | −1.204 | 7.942 | −1.177 | 6.964 |

At N = 384 near t = 0.45 the mean absolute errors in the core are
11.50% in pressure and 9.78% in Bz. In the outer 60–80% band they
are 0.45% and 0.58%. Even in the longer box the primary window has
8.16% and 6.97% absolute errors at this time. The late change in
the shoulder cannot account for this growth near the centre.

## Energy, magnetic diagnostics and sampling

At N = 384 the force-only model gains 7.112% in total energy and
overpredicts pressure by 17.912%. Heating limits the energy change
to −3.8 × 10⁻¹⁵ in the same box. Its mean absolute Bz error is 9.226%,
close to the 9.058% with force alone. Recovering the lost energy
therefore does not fix the field.

The total includes gas energy, energy still owed to the gas and the
energy of the fitted field. The last column
compares signed biases in the core (0–30% of the shock distance)
and shoulder (30–60%). Absolute shifts of at least 0.5 points flag
sensitivity to that choice of window.

| Series at N = 384 | Outer steps | ΔE/E | Gradient | Faces | Core − shoulder, pressure / Bz (points) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Force alone | 171 | +7.112e-02 | 0.01927 | 0.01886 | +12.245 / −7.001 |
| Heat | 169 | -3.775e-15 | 0.02003 | 0.01969 | −0.300 / +1.792 |
| Heat, half Courant | 334 | -9.437e-15 | 0.02042 | 0.01988 | −0.362 / +0.932 |
| Heat, longer box | 169 | +2.087e-14 | 0.01334 | 0.01322 | −2.689 / +1.182 |

The [two divergence operators](../../../../../crates/galaxy-sim/src/magnetic/resolution.rs)
are the trace of the fitted neighbour gradient and the sum of signed
arithmetic face fluxes divided by cell volume. Each column gives
ΣV V^(1/3) |div B| / ΣV |B| over its entire box. Both increase from
N = 96 to 384 in the heated reference (0.00430 → 0.02003 and
0.00644 → 0.01969). A longer box includes additional undisturbed gas,
so a lower global ratio need not mean a better local field.

All four independent controls and fourteen profile workflows completed
on REANA. Over the 42 recorded states the minimum density and pressure
were 0.3229 and 0.1164. No field fit failed. The maximum endpoint
errors in mass, normalized momentum and heated energy were
2.842e-14, 1.092e-15 and 8.638e-14. All met the 10⁻¹⁰ budgets.

## Six archive comparisons failed

[The original rows](../heat/unit.txt) are rounded to four decimal places
as fractions. The [registered limit](PROTOCOL.md) was 0.00005, or 0.005
percentage points. **Six of eighteen** N ≥ 192 comparisons fall outside
that interval. Both N = 192 rows, force alone at N = 288 and every
density value agree. The N = 96 runs satisfy the original Rust assertions.

| Series | N | Pressure, archived → new (%) | Bz, archived → new (%) |
| --- | ---: | ---: | ---: |
| Heat | 288 | −2.62 → −2.63933 | −1.77 → −1.73437 |
| Force alone | 384 | +18.01 → +17.91238 | −2.94 → −2.84018 |
| Heat | 384 | −3.70 → −3.60933 | −1.90 → −2.01529 |

The high-resolution failure persists, with the largest archive discrepancy
in heated Bz at N = 384 (0.11529 points). The historical table lacks a
binary checksum and intermediate states. The magnetic source files are
identical between its revision and the parent of this study. These data
cannot isolate the cause of the mismatch. All new comparisons and the
plot use one measured executable. [Replay instructions](REPRODUCE.md)
include a separate archive check that exits 1 and a receipt check that
can pass independently.

## Follow-up

The [substep measurements](stages/README.md) now separate the immediate
changes in the central layer during kicks, transport and heat settlement.
The [frozen-state replays](frozen/README.md) compare magnetic transport
with a passive tracer and trace energy redistribution cell by cell.
The [crossed fits](split/README.md) isolate how the fitted curl changes
with potential samples and geometry in one step. All three studies
retain the archive discrepancies above.

Locating the first difference from the archived shock still requires
a matched replay of the original executable.
