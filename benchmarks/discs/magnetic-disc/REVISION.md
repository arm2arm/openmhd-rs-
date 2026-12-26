# Follow-up to the first short nonlinear pilots

Registered on 26 December before testing the second discretisation. Keep
the [protocol](PROTOCOL.md), cases, perturbations and limits unchanged.
Version 1 (41a4584c) passed the Fourier, energy, restart and linear
controls. Both N = 12 magnetic seeds failed primitive recovery at about
t = 7.69. Both N = 16 seeds stopped too, at t = 9.53 and 9.94. The
nonmagnetic control finished t = 10. Only a small fraction of the
magnetic energy was in modes varying in y when these runs stopped.
Do not start their longer integrations.

In version 2 test an additional numerical flux of thermal energy from
higher to lower pressure on a shared face. Use 1/4 of the maximum
signal speed times the thermal energy density jump times
|P_left − P_right| / (P_left + P_right) from the two cell averages.
It vanishes at pressure balance and is quadratic in small differences.
This is a numerical regularisation. It conserves total energy across
each interface and supplies no positivity guarantee. Keep rejecting
invalid states without floors. Also pair conjugate Fourier modes at
the radial Nyquist frequency and reset the adaptive step proposal
at each output tick, including after a restart.

Repeat the prerequisite controls and short pilots. The long interval
stays conditional on passing the short pilots. Report stopped cases
even if a later method succeeds.

## Third discretisation

Registered before running version 3. In version 2 (21f6e72d) the coarse
minimum pressure at t = 7.5 rose from 0.048 to 0.61, while the minimum
density fell from about 0.40 to 0.045. Both seeds then stopped with
negative density at about t = 7.6. A pressure-only transfer does not
protect the mass update. Keep these results, including the finer pilots
still running at registration.

Replace that extra scalar heat flux with a conservative blend of the
limited high-order flux and a first-order local Lax–Friedrichs flux
from cell averages in the peculiar frame. Blend **all** gas fluxes
and the face electromotive term with the same weight. Use the larger
relative jump in pressure or density, scaled to reach full weight at
a factor of two contrast and squared below that. Exactly uniform
pressure and density leave the high-order method intact. Check
conservation across a jump, uniform flow, the direction of diffusive
mass transfer and all existing prerequisites before the same short
runs. Rerun the same two seeds and hydrodynamic control. Leave all
physical parameters and limits unchanged.

## Protecting smooth self-gravitating waves

Version 3 (c2658bf0) stopped at the work and heat preflight. The
positive cooling and positive gravitational work assertion failed.
Diffusing mass in a smooth density wave can move it uphill in the
potential even at rest. Do not run that version's channel or pilots.

In version 4 keep the paired flux blend for sharp features, with a
dead band for adjacent states that differ by at most 25% of the smaller
value. In terms of the relative jump s = |a − b| / (a + b), use
clamp((s − 1/9) / (1/3 − 1/9), 0, 1) squared. The amplitude of the
smooth gravity test is 10% and the factor of two fallback is unchanged.
Measure cooling and work separately before their joint assertion. Keep
the original tests, inputs, thresholds and stop rules.

## Heat accounting and the fifth discretisation

Registered before the repeat. Preserve the [fourth result](SATURATION.md)
and all limits in the [original protocol](PROTOCOL.md). Use two separate
changes so that a smaller accounting error can be distinguished from a
change in transport.

1. Sum the losses within each cooling half step by compensated summation
   and then add the box loss once. Sum each conserved component with
   compensation as well. Keep the cooling law and every cell update.
   Compare the old accumulation and the revised one with exact uniform
   cooling over eight decay times, with initial thermal energy 768 and
   16³ cells. Require unchanged cell energies and absolute errors below
   1e−11 in integrated heat and in the revised budget. After the controls,
   repeat the worst fourth-version energy case (16, seed 29) through 10
   and 60 with this change alone. Compare all cell records at both
   endpoints and the physical samples with the archive. This is an
   isolated test of accounting, with no new saturation verdict.
2. The former potential filter damps the primary channel at a rate
   proportional to the maximum signal speed, which rises during breakup.
   A fixed resolved wavelength sees a leading rate proportional to h³.
   Test whether keeping the short-wave damping and suppressing its effect
   on resolved modes reduces the grid dependence. Replace L² by
   (I − Sx Sy Sz)L², with L the same dimensionless face Laplacian.
   Each S averages neighbours and centre with weights (1,2,1)/4.
   Interpolate radial neighbours at fixed physical y. The multiplier
   of each average lies in [0,1] and the stencils commute. Along z the
   damping becomes 0.16 c_max sin⁶(kh/2)/h, unchanged at the alternating
   mode. Test the rate at modes 0, 1, 4 and 8 of 16 to 1e−6. Keep the
   gas flux, cooling law, initial data, time rule and limiter unchanged.

Repeat the controls, then the five short pilots. Extend only after they
pass. Use the same reducer, window and two-seed grid comparisons. Archive
any failed tests. The energy residual after all source terms and the
separate gravity work identity are distinct diagnostics.

## Separate planar and vertical differences

Registered before version 6. The two coarse extensions of version 5
have finished. Their late to early Maxwell stress ratios are 0.195 and
0.405, below 0.5. Seed 11 also misses the energy ratio. At the endpoint
98.4% and 87.3% of the fluctuation energy lies in modes independent of
height, compared with 16.4% and 22.7% in version 4. These are fractions
of the squared amplitudes of the vertically averaged field after removing
the imposed flux. They describe the two endpoints, not the cause of the
stress decline. Keep the finer extensions and heat comparison running.

In the periodic box return to fourth differences, separating the planar
and vertical graph Laplacians H and Z. Compare H² + Z² with the original
(H + Z)². This restores the original damping on all modes independent
of height and on the vertical channel, while removing the extra mixed
damping 2HZ on three-dimensional perturbations. Both terms have
nonnegative Fourier symbols. The change has no fitted coefficient.
Keep 0.01 times the maximum signal speed divided by the smallest spacing.
Leave the tested reflecting-wall discretisation and heat accounting intact.

Test the initial rate on a 16³ regular lattice at modes (0,0,0),
(0,0,1), (0,0,4), (0,0,8), (2,1,0), (1,2,3) and (4,0,4). The factor
multiplying the common rate must be (sₓ + sᵧ)² + s_z² with
sᵢ = 4 sin²(π mᵢ/16). Check the reflected operator separately using
odd vertical sine modes 1, 2, 8 and 16 over the column, including the
boundary cell. Its factor is 16 sin⁶(π m/32). Require absolute rate
errors below 1e−6. Repeat all prerequisite tests, then the five pilots,
then the five extensions only if the pilots pass. Preserve the same
inputs, step rule, four blocks and original reducer including both seed
and resolution comparisons. No limit changes.

## Fit the electromotive term to the induction flux

Registered before version 7. The sixth version (be1451ec) produces a
second burst for N = 12, seed 29. At Ωt = 55 the accumulated energy in
the first 60 samples of the second half already exceeds twice that of
all 80 samples of the first half. Even a vanishing field over the last
five time units could no longer meet the upper limit. Retain the full
histories. Changing magnetic dissipation alone has not established
stationary transport.

Return to the fourth version's periodic bilaplacian and retain the
corrected heat sum. Change how the vector potential uses the induction
flux. The one-dimensional Riemann problem gives only the two tangential
components of u × B at a face. Its normal component was completed using
an intermediate state and entered the cell average alongside measured
components. Instead, in the regularised periodic disc fit one vector to
all the tangential measurements by area-distance weighted least squares.
This tests a change in induction independently of the filter trials.

With outward unit normal n and induction flux F in the peculiar frame,
the datum is n × F. The normal equations have matrix Σ w(I − nnᵀ)
with w = area × distance / (2dV). In three dimensions Σ w nnᵀ = I/3
on this lattice, by the divergence theorem and face symmetry. Multiply
the weighted sum of the tangential data by 3/2. For the sheet multiply
by diag(2,2,1). Apply the same rule to the two fluxes in the existing
shock blend. Keep the fluid flux, wall treatment, unregularised solver,
gravity, cooling and step rule unchanged.

Test the uniform peculiar electromotive term including the gauge term
at nine shear offsets in both dimensions, and the upwind reconstruction
of a vertically advected transverse field for both velocity signs.
Require absolute derivative errors below 1e−8. For the same seven
periodic modes as above use a discrete gradient potential, so there is
no induction, and require the filter factor (sₓ + sᵧ + s_z)² to the
same rate tolerance of 1e−6. Repeat the wall test and all prerequisites.
Use the same pilots, extensions and reducer without changing parameters,
limits or the definition of the averaging window. Do not select or drop
a seed, run or interval in response to its measured stress.

## Periodic reference with the corrected heat sum

Registered before the integrated reference run. The seventh method
(22cb6fc6) fails the time comparison at N = 12 with seed 29. Its late
to early ratios are 3.673 for E and 5.611 for Maxwell stress. Retain
that experiment and finish its other histories. All three changes to
the magnetic update lost time stability in at least one case. There
is no basis for adopting one as a cure for the grid discrepancy.

Keep the fourth periodic discretisation, with only the heat and totals
correction of 0bd1ac94, alongside the tested vertical wall solver.
The periodic test of advection along z now checks the original completed
EMF. Both x faces and both y faces see the local value, and the two
z faces take the upwind traces. The weights on this orthogonal mesh
are 1/6 per face. Keep the 1e−8 derivative limit. The earlier fit
and its separate two-direction control remain at 22cb6fc6.

Repeat all ten source tests, the MPI restart and the six linear
controls. If they pass, repeat all five pilots with one integrated
executable. Require equality of every physical sample and every final
cell with the original periodic method. Only the integrated heat and
the five budget residuals may differ in the printed samples. Require
the same absolute 1e−9 budget limit. Only then extend all five through
Ωt = 60. Repeat these comparisons over the full histories, including
the other fine-grid run that failed its budget. Replay the original
four-block verdict without modification. The two grid comparisons
are expected to remain failed. This checks accounting and integration
of the two boundary treatments. It is not a new transport model or
an independent ensemble. Recheck all 17 wall cases, the six wall
controls and MPI restart against the original wall build.
