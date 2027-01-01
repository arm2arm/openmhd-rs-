# A midpoint improves velocity but costs work on the true shock layer

**Keep the internal node disabled.** The extra node reduces parent
velocity error by 0.049–0.329% and brings the midpoint kinetic
variance closer to the exact solution in 20 of 24 comparisons.
The [one-segment trial](../RESULTS.md) failed both of those tests
in all 24. However, the split raises total work error by
**0.97–2.59%** and parent density error by **0.0031–0.0188%** in
every comparison. Four variance failures remain. No comparison passes
all [registered requirements](PROTOCOL.md).

## Measured change

Each row covers both shock directions and both consecutive layer
crossings. The rate R gives dt = 1/(8NR). The windows start at
t = 1/16 and last 1/N. They sample equal crossing phases for different
lengths of physical time.

| N | R | Increase in total absolute work error | Accepted splits on true layer | Change in variance as percentage points of exact |
| ---: | ---: | ---: | ---: | ---: |
| 64 | 16 | 2.23–2.31% | 174 | +0.480 to +0.507 |
| 64 | 32 | 2.14–2.59% | 356 | +0.236 to +0.249 |
| 128 | 16 | 1.03–1.18% | 176 | −1.207 to +0.474 |
| 128 | 32 | 1.22–1.60% | 360 | −0.596 to +0.233 |
| 256 | 16 | 0.97–1.11% | 178 | +0.466 to +0.475 |
| 256 | 32 | 1.13–1.37% | 358 | +0.229 to +0.233 |

The two-volume predictor selects the swept intervals and supplies
only the previously limited requests for work. The [Rust kernel](node.rs)
divides the mass, width and heat of each swept parent equally.
The midpoint position and velocity start at their linear interpolants.
The cyclic mass matrix uses actual element masses. Each child has its
own secant and velocity-strain pressure. A requested work change adds
the same pressure increment on both children. That extra force cancels
at the midpoint. The solve creates no velocity jump by hand.

The [independent observer](observe.py) reproduced all earlier scores
and rejection counts exactly, including the failed one-segment
profiles. The 1,158 archived frames give 1,152 paired steps. No trial
endpoint was used as the next input.

* Of 1,152 steps, 38 violated the pressure bracket and one violated
  the thermal floor. Of the 1,113 solved endpoints, 312 failed the
  parent guard and both child profile guards. The remaining 801 passed.
  Every rejection retained the original solution on both sides.
* Of 2,304 directional step observations, the
  predictor proposed 2,292 true-layer splits and 28 additional splits
  one layer downstream. All 1,602 accepted splits were on the true
  interval. Of 540 requested true-layer work changes, 464 survived.
  All four additional work changes one layer downstream were rejected.

## What supplies the extra variance?

For endpoint velocities L and R and midpoint velocity C, the exact
relative kinetic energy per mass of the two linear elements is

    (R−L)²/24 + [C−(L+R)/2]²/24.

The first term belongs to motion of the outer nodes. The second
measures the midpoint's departure from linear interpolation. Direct
integration of the two child energies reproduces the expression
within 4.45 × 10⁻¹⁶. The second term contributes only **2.11–4.11%**
of the net gain in the 20 improved comparisons. Most of the gain
comes from changes in the outer velocities. At the finer timestep
the gains are about half as large. Both rates still worsen the
first crossing on both sides at N = 128.

The accepted solution carries 13.33–15.52% of the exact half-crossing
variance. The original history carries 14.54–15.01%. The predictor's
much larger variance remains a diagnostic. Its projected moments
are never assigned to the physical layers.

## Why the work gate fails

Absolute work error on the true interval rises 3.58–6.95%. The
other intervals improve by 0.16–0.77%. The following changes are
relative to the native score over the same measured mass
in each phase quarter.

| Quarter | Total work error change |
| ---: | ---: |
| 1 | 7.18–11.54% higher |
| 2 | 8.44–15.53% higher |
| 3 | 19.59–28.39% lower |
| 4 | Unchanged |

Without the final profile guard, total error increases by 3.12–5.74%.
The third-quarter improvement cannot compensate for the first half
of the crossing. The [full verdict](rows/verdict.json) retains both
versions and the errors inside and outside the true interval.

## Accuracy at the two spatial resolutions

The parent score uses the same mean state per original mass interval
as the earlier experiment. The child score also resolves the inserted
mass boundary. Both integrate absolute differences against the exact
shock over the union of the relevant mass intervals.

| Profile error | Recombined parents | Resolved children |
| --- | ---: | ---: |
| Density | 0.0031–0.0188% higher | 0.00030–0.00494% lower |
| Velocity | 0.049–0.329% lower | 9.42–11.19% lower |
| Specific internal energy | 0.044–0.090% lower | 0.046–0.108% lower |
| Pressure | 0.013–0.025% lower | 0.017–0.041% lower |

The child score benefits from resolving the two velocity means. Its
larger improvement does not carry over to the original parent score.
Both must pass, so the parent density increase remains a failure.

## Numerical checks and scope

The [independent audit](split.py) checked all solved endpoints before
any profile rejection. The largest initial moment discrepancy was
2.22 × 10⁻¹⁶. Maximum absolute child and parent thermal work errors
were 1.74 × 10⁻¹⁸ and 3.31 × 10⁻¹⁸ against 10⁻¹⁴. Both local energy
balances closed to 3.18 × 10⁻¹⁶, shared impulse and traction work to
4.40 × 10⁻¹⁶ and box energy to 4.45 × 10⁻¹⁶. All pressures, widths
and heats were positive. The largest thermal or entropy deficit
was 6.67 × 10⁻¹⁶ against 10⁻¹². At most ten Picard iterations were
needed. The peak velocity change at termination was 4.98 × 10⁻¹³
against 5 × 10⁻¹³ and reflection error was 1.10 × 10⁻¹¹ against 10⁻¹⁰.

A specific unresolved question is whether subdivision alone changes
the dissipative work too much. With linear compression, halving the
element halves the velocity difference while keeping its density.
The quadratic local pressure term before strain subtraction then
falls by a factor of four. The neighbouring strain subtraction can
change as well. This suggests checking the irreversible work under
pure subdivision before another shock experiment. The absolute
errors here do not identify the sign of the heat bias.

All 17 workflows ran on REANA. The full workspace test suite was
not run. See the [replay and receipts](REPLAY.md). This isolated
one-dimensional ideal-gas test has no gravity, expansion or magnetic
field. No solver defaults, production sources or limits changed.
