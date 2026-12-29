# The tree opening angle hardly changes the trajectories

**27 December 2026, for [#66](https://github.com/arm2arm/openmhd-rs-/issues/66).**
All 16 registered runs of the [protocol](PROTOCOL.md) finished and all 27
late checks passed, with momentum drift below 3 × 10⁻¹⁸. Over the late window
from a = 1 to 1.0048 the errors fall strictly as the angle tightens, in
position and velocity and on both clocks.

Differences from the fully opened tree after 123 steps:

| θ | Position RMS / ε | Largest displacement (Mpc/h) | Velocity RMS, relative | Halo counts changed | Same-group pairs gained |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.70 | 3.94 × 10⁻⁴ | 3.1 × 10⁻⁴ | 3.0 × 10⁻⁴ | 0 | 584 of 12.1 million |
| 0.50 | 7.77 × 10⁻⁵ | 4.3 × 10⁻⁵ | 6.0 × 10⁻⁵ | 0 | 0 |
| 0.30 | 3.67 × 10⁻⁶ | 2.7 × 10⁻⁶ | 2.8 × 10⁻⁶ | 0 | 0 |
| 0.15 | 4.05 × 10⁻⁸ | 5.0 × 10⁻⁸ | 2.9 × 10⁻⁸ | 0 | 0 |

The fully opened tree agrees with the direct buckets to rounding. Halving the
time step changes positions by at most 5.7 × 10⁻⁶ ε RMS at every angle, against
a limit of 2.08 × 10⁻³. The response to the angle differs between the two
clocks by 1–4% of itself. At θ = 0.70 the gain of 584 pairs is a single
particle joining one group.

At a = 1/64 no angle moved any particle at all: the walk accepted no group,
so this start tests nothing about the angle.

## Scope

The window covers 0.48% of growth in a, starts from an evolved state, and has
no GADGET-4 endpoint. It does not show that the angle is converged over a full
history. The matched histories use direct buckets, without a tree
approximation, so the opening angle cannot explain their
[gap to GADGET-4](../../HISTORY.md).

[early.json](early.json) and [late.json](late.json) are the unchanged output
of `measure.py`, see [replay](PROTOCOL.md#replaying-a-completed-stage).
