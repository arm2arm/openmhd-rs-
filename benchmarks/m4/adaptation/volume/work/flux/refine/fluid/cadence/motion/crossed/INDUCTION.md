# Isolating divergence in the crossed magnetic control

Use the [B timing arm](PLAN.md) and its original absolute 1e−10 threshold. This experiment diagnoses failures. It does not replace the original gate or qualify collapse.

The first array (6156) stopped all eight moving, equal-clock runs at the schedule check. Ordinary synchronized stepping reselects motion at each gas step. For those arms, select plane velocities immediately after the opening kick using the full force interval and hold them over both equal steps. Reject a shorter CFL interval or any change in the number of motion selections. This is a separate reference path. Keep the usual mixed-clock solver and the fixed controls unchanged.

The three-factor comparison uses fixed generators, plane advection or one capped Lloyd correction. In each geometry use either the original mixed caps (H/2 and H/4) or H/4 on every gas cell. Keep a single motion selection per H/2 for both moving schedules. Compare the live periodic spectral forces with two zero kicks over the same interval. Both have 512 gas cells and 512 particles. Retain all other physical initial conditions. Check the original two live mixed baselines against the earlier magnetic outputs and sample all four closing times, including the first at 1/512.

Run the 12 cases separately with four workers, one BLAS thread, 8 GiB and independent repeats. Require a release build, format, driver tests, strict lint and independent analysis controls before production of the cases. A failed clock, positivity, budget or geometric check stops interpretation of that arm. Keep failed magnetic measurements even when their diagnostics are exactly reproducible.

For each accepted window, compare a fresh topological quadratic shared-face curl of the stored vector potential plus the harmonic mean with the actual field. Record generator sites, centroids, volumes, potentials, fields, the three independent divergence rows, conservative integrals and pressure. Recover geometry, the linear area-weighted least-squares trace, arithmetic face divergence and limited face divergence independently on the product grid. Compare each cell and the original midpoint and final maxima. Measure volume-weighted signed cancellation independently of local absolute errors.

On the undeformed grid also supply exact cell averages of a continuum divergence-free field. Write θ = 2π(x+2y), s(t) = sin(t)/t, h = π/8 and a = 0.001 s(h) s(2h). Use B = (0.25, 0, 0) + a (2, −1, 0) cos θ at the cube centers. The centered trace on these averages is 8 a sin θ [sin(4h) − 2 sin(2h)]. This exercises the divergence measurements without any gravity, timestepping or reconstruction of B from A. Check both unlimited operators against the analytical difference symbol within 1e−12. Independently evaluate the actual normal face integrals of the continuous field, whose signed sum must vanish. Report all measurements, including the limited-face residual.

## Measurements on 20 December 2026

The revised controls at `f55be484` completed all 24 executions in
Slurm array 6185. Each pair of traces matched byte for byte. The
[independent replay](induction.py) on job 6210 found [zero of twelve](../../../../../../../../../../../tests/reference/m4_adaptation/6968b3bd5f/induction-report.json)
configurations within the registered magnetic limit at the first closing
time. All twelve remained above it through the fourth window.

| First close at 1/512 | Cell least squares | Arithmetic face | Limited face |
| --- | ---: | ---: | ---: |
| Fixed, equal steps, no gravity | 5.549e−8 | 5.549e−8 | 1.791e−7 |
| Fixed, mixed steps, no gravity | 5.562e−8 | 5.562e−8 | 1.779e−7 |
| Fixed, equal steps, live gravity | 1.726e−7 | 1.726e−7 | 5.871e−7 |
| Lloyd, mixed steps, live gravity | 1.583e−7 | 1.583e−7 | 5.647e−7 |

Entries are maximum absolute divergence in field per box length. The
largest difference between independent and native divergence was
1.49e−15 or less. Mean-field error was below 3.34e−16. Removing
motion, gravity and unequal clocks together still leaves a failure.

For the manufactured field the exact normal integrals closed to
1.88e−16. Applying the three cell-based diagnostics to its analytic
cell averages instead gave maxima of 0.002686, 0.002686 and 0.001736.
This isolates a discrete sampling effect. Its size in the evolved
solution still requires a resolution study. Preserve the three
operator measurements and the failed threshold in that comparison.
