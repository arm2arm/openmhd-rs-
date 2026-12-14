# Gas and particle gravity with independent grid refinement

14 December 2026 UTC · [Design](PLAN.md) · [Clock amendment](CLOCKS.md) · [Reproduction](REPRODUCE.md)

**All 48 trajectories passed the revised two-window schedule and restart
checks.** The independent replay covered 144 gravity intervals. Keep
the spectral reference. The original 12 failures of the 8³ gas schedule
remain in the first archive.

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

## Revised schedule with 512 particles

![Motion rates and gas work residuals on the two force grids](gravity-grid.png)

At H/2 with 8³ translating gas cells, doubling the force resolution
reduced the initial spectral gas force error from 5.194% to 0.730%.
The signed gas work residual increased from +0.3791 to +0.3927 in
10⁻⁶ energy units. The corresponding change in total energy went
from −0.5144 to −2.5499 in the same units. The smaller force error
alone gives no guarantee of better energy balance.

For linear reconstruction on the 16³ force grid, the smooth density
predicts an initial mesh work rate of −67.18 in 10⁻⁶ energy units per
unit time. The 512-particle sample gives +8.422. Increasing the sample
to 4,096 particles restores the predicted sign in the
[separate particle comparison](particles/README.md).

The maximum absolute discrepancy in the independent replay was
4.42e−14. The swept-volume check differed by at most 5.32e−18.
The minimum change in mass-weighted mean log(P/ρ^γ) was +2.38e−6.
The independent linear-fit, arithmetic face-mean and limited
face-reconstruction divergence maxima were 8.48e−18, 8.20e−18
and 1.23e−17. The last two use oriented face fluxes divided by
cell volume. The field was uniform and parallel to the motion.

[All measurements](../../../../../../../tests/reference/m4_face_work/a24a57ec4e/measurements.csv)
and [provenance](../../../../../../../tests/reference/m4_face_work/a24a57ec4e/checks.json)
include 42 trajectories from REANA and six from Slurm. Three additional
Slurm controls reproduced the original traces and reports byte for byte.
See [recovery and replay](REPRODUCE.md#recovery-on-slurm) for the
execution order. The next comparison needs motion selected by the gas.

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
