# Gas and particle gravity with independent grid refinement

14 December 2026 UTC · [Design](PLAN.md) · [Clock amendment](CLOCKS.md) · [Reproduction](REPRODUCE.md)

**The first series failed the 8³ gas clock requirement.** Keep the
spectral reference. The second series has passed its prerequisites.
Results of its live trajectories are pending.

The CSV column `mesh_motion` labels the generators as `fixed` or
`drift`. The separate `motion` column gives signed mesh work.

## What changed

The [earlier wave](../README.md) tied all three grids together at
four samples per side. Here all runs use the same 512 particles.
Stationary generators and generators translating along x at 1/8
start with the same physical state. The periodic unit cube uses
binary64 ideal MHD, γ = 5/3 and G = a = μ₀ = 1. The gas density
and longitudinal velocity start at cell averages of 1 + 0.12 sin(2πx)
and 1/8 − 0.06 sin(2πx). Pressure starts at one and the uniform
longitudinal field is 0.25. Particles start at rest with masses
(1 + 0.25 cos(2πx))/512. Neither grid adapts during a run.

The [first series](../../../../../../../tests/reference/m4_face_work/d3698ac43e/outcome.json)
used a gas window capped at the gravity interval. All 24 trajectories
on 4³ gas cells passed. At 8³ the CFL limit shortened the window.
All 12 first levels took five ticks instead of four and stopped
before refinement. Each had 4,352 face transfers per interval, 512
across unlike clocks. All 36 restarts matched. REANA reproduced
the 24 passes and required the original clock failure on the other
12. These outcomes remain separate from the results below.

The second series uses synchronized gravity kicks at h = H or H/2,
H = 1/256. Each interval contains two gas windows of h/2. Alternate
gas layers use steps of h/2 and h/4. Over eight ticks, N cells
account for 10N face transfers, including 4N between different
clocks. Restart at H and finish at 2H = 1/128. We checked the
native state and the continuation trace. The stability limit and
the physical stop criteria are unchanged.

## First control and scope

With 4³ gas cells on the translating spectral run at H/2, refining the
force mesh from 8³ to 16³ reduced the initial relative RMS gas force
error from 5.194% to 0.730%. The integrated gas work residual in the
particle potential increased from +34.620 to +36.017 in 10⁻⁶ code
energy units. These are first-series results. A better initial force
does not ensure better energy balance along the trajectory.

The [independent force prediction](FORCES.md) separates the first
and third harmonics. The [sampling calculation](SAMPLING.md) separates
the smooth mode from the extra modes of the aligned particle lattice.
Neither prediction describes late times or fluid-driven motion.

The [build records](../../../../../../../tests/reference/m4_face_work/d3698ac43e/builds.json)
link both releases to the REANA checks. The first release passed
51 cosmology and driver tests, the workspace passed 937 tests
with 10 ignored, and formatting and strict Clippy passed. The second
release passed 52 tests, including the live two-window control at
8³ gas and 16³ force resolution. All 12 independent checks of the
replay, source sampling and job schedule passed.
