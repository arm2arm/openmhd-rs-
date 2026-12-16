# Resolve gas stepping and mesh motion at fixed gravity timing

15 December 2026 UTC · [Gravity #15](https://github.com/arm2arm/openmhd-rs-/issues/15) · [Earlier timing test](../PLAN.md)

The previous C − B difference changed hydro step sizes and the
number of motion predictions together. Insert D between the same
two schedules. Hold the force interval at H/2 in all three runs.
Keep the [plane wave and independent checks](../../PLAN.md), H = 1/256,
end at 2H and restart at H. Use binary64 in the periodic unit cube,
8³ gas cells, 16³ spectral nodes, 8³ or 16³ live particles, ideal gas
with γ = 5/3 and longitudinal mean field (0.25, 0, 0).
Use the original nondimensional units and fixed scale factor one.

| Arm | Driver suffix | Macro width | Slow and fast gas steps | Ticks per force interval | Motion selections per force interval |
|---|---|---|---|---:|---:|
| B | sub1 | H/2 | H/2, H/4 | 4 | 1 |
| D | hold2 | H/2 | H/4, H/8 | 8 | 1 |
| C | sub2 | H/4 | H/4, H/8 | 8 | 2 |

D keeps one affine path over the entire kick interval. Use bins
1 and 2 instead of 0 and 1, with no reset or new motion prediction
at the middle tick. C and D must commit the same numbers of cells
and faces at identical physical times. B and D must select identical
first velocities. Require exactly one motion restaging per macro
width for the two plane modes and none for rigid drift.

Repeat each schedule with three motions. Use prescribed drift at
1/8, advection by the mean normal gas velocity of each plane with
zero Lloyd iterations, and the same advection with one predictive
Lloyd correction at the original 0.1 sound speed cap. The plane
modes use the same fine face schedule. Check B and C for drift and
corrected motion against their archived physical histories.

Report D − B for gas refinement at fixed motion selection times
and C − D for more frequent restaging at fixed gas steps. Report
the latter for drift to detect macro boundary effects, and take its
difference between corrected and uncorrected plane motion. This
interaction includes the subsequent response of gas and gravity
to changed trajectories. It is not a local truncation error or a
claim that force sampling is converged.

Require a locked release build, driver and cosmology tests, moving
adaptation tests, strict driver lint and independent replay controls.
Run B first in each group and release C and D only after B passes.
Use separate four-worker jobs with 8 GiB each and one BLAS thread.
Repeat every run independently. Require exact trace and joint restart
agreement within one executable. Reject mismatched methods, schedules
or initial data. Require the previous force, volume, swept transport,
conservation, entropy and three independent divergence checks without
changing thresholds. Reconstruct the plane velocities from the
opening kick and verify displacements. In C use the saved final
velocity to reconstruct the intermediate displacement. Preserve any
failed decisions. This is a smooth wave with fixed connectivity.
