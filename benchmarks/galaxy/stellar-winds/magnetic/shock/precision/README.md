# How a distant field reversal changes a damped magnetic shock

**The original periodic setup accounts for much of the measured pressure
and field bias.** At N = 192, changing how the field turns around far
from the collision reduced the mean absolute cell error in pressure by
87% and in Bz by 93%. Gas, sites and solver were unchanged initially.
The mean absolute error in field per mass fell from 0.896% to 0.881%.
A separate error remains near the stagnation plane.

Both series in the box of width six satisfy the [registered](PROTOCOL.md)
strictly decreasing rule for the magnitude of signed pressure and Bz bias and
for their mean absolute cell errors over N = 96, 144, 192. These are
short, quasi-one-dimensional tests of the [carried-field damping
option](../../DAMPING.md). The earlier [undamped failures](../README.md)
remain on record. These runs do not establish an asymptotic order,
general strong-field accuracy or validation of a different MHD method.

![Bias and absolute errors in pressure and Bz](precision.png)

## Measured errors at t = 0.6

The two streams have ρ = 1, p = 0.6, normal velocities ±1 and incident
Bz = 0.8 near the collision. Use γ = 5/3, μ₀ = 1 and dimensionless
binary64 units. The [verified jump](rows/controls/balance.txt) predicts
ρ = 1.87534351, p = 1.93699641, Bz = 1.50027481 and shock speed
s = 1.14240866. Each row uses cell volumes in the inner 60% of the
shocked layer, |x| < 0.6 s t with x relative to the centre.
The nominal spacing is h = 6/N. Both transverse dimensions are 8h.
The wider box uses 3N/2 cells along x. Each width-six pair has
identical initial gas and mesh hashes.

For density, pressure and Bz each pair is **signed bias / mean
absolute cell error** in percent. The last three columns are mean
absolute errors alone. F = Bz/(0.8 ρ), K = p/ρ^γ and Π is the normal
momentum flux ρ vx² + p + |B|²/2 − Bx². Every quantity is compared
with its own exact downstream value, including F = 1.

| Return | N | ρ (%) | p (%) | Bz (%) | F (%) | K (%) | Π (%) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Abrupt | 96 | −2.896 / 3.056 | −4.023 / 4.038 | −2.101 / 2.171 | 1.381 | 2.167 | 3.970 |
| Abrupt | 144 | −1.972 / 2.277 | −2.742 / 2.788 | −1.485 / 1.637 | 1.045 | 1.691 | 2.840 |
| Abrupt | 192 | −1.423 / 1.821 | −1.955 / 2.072 | −1.081 / 1.277 | 0.896 | 1.466 | 2.137 |
| Rotating | 96 | −1.013 / 1.357 | −0.886 / 0.886 | −0.282 / 0.286 | 1.367 | 2.179 | 0.765 |
| Rotating | 144 | −0.564 / 0.995 | −0.422 / 0.425 | −0.105 / 0.130 | 1.026 | 1.685 | 0.344 |
| Rotating | 192 | −0.387 / 0.856 | −0.256 / 0.262 | −0.047 / 0.094 | 0.881 | 1.460 | 0.196 |
| Wider | 96 | −0.587 / 1.259 | −0.183 / 0.237 | +0.137 / 0.183 | 1.355 | 2.165 | 0.099 |
| Wider | 192 | −0.278 / 0.848 | −0.075 / 0.133 | +0.063 / 0.103 | 0.880 | 1.460 | 0.046 |

At N = 192 the rotating return shifts signed pressure and field biases
by +1.699 and +1.034 percentage points. Both exceed the 0.5-point
diagnostic flag. Moving the abrupt reversal farther away shifts
the same biases by +1.880 and +1.144 points. The signs of the Bz
bias even differ between widths. In the wider box the initial
stress error and early pressure response near the reversal match
the original N = 192 case to three decimal places. The endpoint
gas-pressure error in the shocked gas is only 0.133% in the wider
box. The two wider points check sensitivity at matched spacings.

## Where the difference enters

The abrupt fixture reverses Bz at |x| = 1.5 to make the vector
potential periodic. It has uniform magnetic pressure in the continuum.
A cell fit that spans the change of slope can yield a smaller field.
The [rotating control](PROTOCOL.md#inputs-and-controls) turns the field
continuously in the y–z plane at constant strength. Its vector potential
matches the original in |x| ≤ 1.125. The two turns contribute opposite
transverse fluxes. The wider control keeps the abrupt reversal and moves
it to |x| = 2.25, at the same spacing and central tile phase.

![The fitted return stress and early gas response differ while the core F errors remain similar](contrast.png)

The initial fitted magnetic normal-stress error and early gas-pressure
and speed errors use `abs(abs(x) − width/4) < 0.5` at the returns. Stress
and gas pressure use mean absolute errors. Speed uses RMS error in the
normal velocity relative to the incident speed. The shoulder spans
30–60% of the shock distance and the core spans 0–30%. Shoulder
columns show signed pressure bias at the first endpoints at or after
0.30 and 0.45, then at 0.60. Early t is the first accepted step endpoint at or after 0.125.
All errors are percentages.

| Return | N | Initial stress | Early t | Early p | Early speed | Shoulder 0.30 | 0.45 | 0.60 | Core F MAE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Abrupt | 96 | 14.487 | 0.13710 | 8.001 | 5.761 | −0.906 | +0.129 | −6.054 | 2.152 |
| Abrupt | 144 | 9.749 | 0.12659 | 7.131 | 4.346 | −0.002 | +0.119 | −4.352 | 1.587 |
| Abrupt | 192 | 7.243 | 0.12983 | 5.739 | 3.632 | −0.075 | +0.047 | −3.183 | 1.303 |
| Rotating | 96 | 4.514 | 0.13710 | 0.364 | 0.417 | −0.902 | −0.486 | −0.676 | 2.207 |
| Rotating | 144 | 2.076 | 0.12659 | 0.162 | 0.182 | −0.002 | −0.253 | −0.258 | 1.591 |
| Rotating | 192 | 1.185 | 0.12983 | 0.096 | 0.105 | −0.075 | −0.121 | −0.153 | 1.305 |
| Wider | 96 | 14.623 | 0.13710 | 8.033 | 5.798 | −0.906 | −0.002 | −0.089 | 2.200 |
| Wider | 192 | 7.243 | 0.12983 | 5.739 | 3.632 | −0.075 | +0.010 | −0.001 | 1.300 |

At N = 192 rotation reduced the early pressure error near the return
from 5.739% to 0.096%. At t ≈ 0.301 the shoulder pressure biases still agree to
the displayed precision. By t = 0.6 they differ by 3.03 points.
The pressure change is much smaller in the core (−0.683% versus
−0.365%). The return signal is consistent with the timing. A fast
disturbance in undisturbed upstream gas would approach the centre
at 1 + √(γp + B²) ≈ 2.281. It would meet the outward moving shock
at roughly 1.5/(2.281 + s) = 0.438 in the original box and at
0.657 in the wider box. This estimate does not describe transmission
through the shock. The rotating control changes the far field's
orientation and the wider box also moves the outer velocity jump.
The comparison cannot prove a unique cause.

Nearer the front, between 60% and 80% of the shock distance, all
three N = 192 cases have pressure bias −0.614% at t ≈ 0.301.
At t ≈ 0.455 the Bz biases in that region are −0.222%, −0.084%
and +0.008% for abrupt, rotating and wider returns respectively.
At t = 0.6 they are −0.205%, −0.047% and +0.011%. These are smaller
than the contrasts in the shoulder. The [difference
export](REPRODUCE.md#reduce-downloaded-evidence) gives all 495
comparisons, keeping the slightly different times of accepted steps.

## Remaining precision limit

The [startup and transport study](../core/README.md) follows up on
this limit. It found smaller core F errors with less initial jitter,
alongside a larger Bz error.

At N = 192 the mean absolute F error in the core is 1.303% with the
abrupt return, 1.305% with rotation and 1.300% in the wider box.
Core entropy-proxy errors are 2.163%, 2.166% and 2.159% respectively.
With rotation, the core Bz bias is only
−0.0002%, but its mean absolute cell error is 0.092%. The average
alone hides local structure. In the same cells the mean absolute
density error is 1.250%, much larger than the field error. Validate
the mass transport and magnetic update together before tuning damping.

For the next diagnostic, retain the original ladder as a regression.
Use the rotating and wider controls to isolate the central error.
On identical damped snapshots before the incoming disturbance reaches
the shock, replay one gas step with a passive F label, explicit
stretching and a separate accounting of the damping increment of the
potential. Compare changes in density, F and K at fixed gas motion.
The [older frozen study](../split/README.md) predates the damping
increment. This study changes only test fixtures and measurements.

## Guard and numerical checks

All four [controls](rows/controls/) passed before the eight
[independent REANA runs](rows/standard/). All eight reached t = 0.6 on
one binary from `c4b955e6a`. The guard stayed enabled and never stopped a run.
The conditional weaker-field runs were unnecessary. The maximum sampled
magnetic to gas pressure ratio was 0.75876, below the guard at 1.
The smallest sampled density and gas pressure were 0.33513 and
0.12131. No steps were retried, no fits failed and no linear
substitutions occurred.

Across all 40 snapshots the largest absolute fractional changes
in mass and energy were 1.27 × 10⁻¹⁴ and 8.66 × 10⁻¹⁴. The largest
momentum change in units of initial mass times incident speed was
1.91 × 10⁻¹⁵. The N = 96 original case reproduces the [existing
damped measurement](../integration/rows/damped.txt) within the
registered 0.00005 tolerance on all three signed biases.

The maximum volume-weighted relative divergence was 0.0027821 by
neighbour fit and 0.0052042 by arithmetic face flux. At N = 192
the endpoint fit / face pairs were 0.001487 / 0.002505 for the
abrupt return, 0.001027 / 0.002494 for rotation and
0.001004 / 0.001705 in the wider box. The corresponding downstream
transverse RMS speeds were 0.116%, 0.117% and 0.117% of the incident
speed. Changing the return has a much smaller effect on transverse
motion than on pressure.

The [reproduction guide](REPRODUCE.md) describes the raw data, units,
independent divergence measures, exact source and replay commands.
