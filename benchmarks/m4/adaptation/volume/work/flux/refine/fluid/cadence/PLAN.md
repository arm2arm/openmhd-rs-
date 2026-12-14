# Gravity refinement at fixed gas and mesh update times

14 December 2026 UTC · [Gravity #15](https://github.com/arm2arm/openmhd-rs-/issues/15)

In the [earlier wave](../README.md), halving the force interval also
halved the gas window and doubled the number of plane speed selections.
Keep the [registered physics and checks](../PLAN.md), H = 1/256,
end time 2H, joint restart at H, binary64 and periodic unit cube.
Use 8³ gas cells, 16³ spectral force nodes and either 8³ or 16³ live
particles. Cross each sampling with prescribed drift and gas-selected
plane motion. Keep the existing Lloyd parameters and stability check.

| Schedule | Force interval | Gas window | Windows over 2H | Gravity intervals |
|---|---:|---:|---:|---:|
| A, level 1 with `-sub2` | H | H/2 | 4 | 2 |
| B, level 2 with `-sub1` | H/2 | H/2 | 4 | 4 |
| C, level 2 with `-sub2` | H/2 | H/4 | 8 | 4 |

B − A measures the effect of refining gravity at fixed gas and plane
update times. The velocities and resulting paths can still change.
C − B holds gravity fixed and changes gas timestepping and plane
selection together. It cannot isolate Lloyd regularization alone.
Report signed gas work residuals and total energy changes under all
three schedules, including any sign reversal or increase. Retain the
control with translating sites. Do not select a new default.

Require a locked release build, driver and cosmology tests, moving
adaptation tests, strict driver lint and independent replay controls.
Run one four-worker, 8 GiB job per case, single-threaded BLAS. Stop
each chain on failure. Start B and C only after A passes for the same
motion and particle grid. Use the same executable. Require A and C
to reproduce the earlier independent measurements and initial states.
Check matching initial states across all three runs in each group.

For B verify one complete four-tick mixed window per force interval.
Retain all tick, face, conservation, work, entropy, field and exact
restart gates. For fluid motion independently derive the one plane
speed from the kicked gas, then check the recorded closing velocity
and displacement of every plane. Require nonuniform widths and a speed
change from the incoming stage. Check the actual swept volumes.
Compare independent reruns for deterministic histories. This short
wave cannot qualify general moving-mesh self-gravity or collapse.
