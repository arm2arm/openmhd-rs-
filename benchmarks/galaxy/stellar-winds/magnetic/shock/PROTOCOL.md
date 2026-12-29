# Does the downstream pressure depend on the clock or on the return field?

Registered on 29 December 2026 UTC for #486, starting from `287b20140` on
the magnetic heating branch (#534). The [earlier measurements](../HEAT.md#tests-with-known-answers)
are known. The unheated shock loses accuracy with resolution, and the heated
shock still misses the downstream pressure by 3.70% at 384. This is a
short diagnostic of the carried-field model. Keep the existing failures,
defaults and limits. It does not evaluate the separate moving MHD solver.

## Fixed inputs

Use the existing test fixture in [heat/tests.rs](../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests.rs).
In dimensionless units with μ₀ = 1, γ = 5/3 and binary64 arithmetic, streams
with density 1, pressure 0.6 and normal velocities +1 and −1 collide at
the middle of a periodic box. Bz = 0.8 there. Seed Ay as the existing
continuous piecewise linear function. It changes slope a quarter of a box
away on either side. The fitted field near each reversal need not have
constant magnitude. The incoming fast characteristic travels at about
1 + √(γp + Bz²) = 2.28 in the incident gas, so these sites warrant a control.
This estimate does not describe the wave inside the shock.

The Voronoi mesh follows the gas. Repeat the same jittered 8³ tile (seed 11)
along x. The nominal spacing h is 6/N and both transverse widths are 8h.
This ladder changes transverse extent, so it is a test of this quasi-1D
fixture only. No refinement, cooling, entropy switch, stars or feedback.
Keep the fixture's negligible gravity constant of 10⁻¹², Courant number 0.3,
four gas substeps per gravity interval and maximum interval 0.05. Use
one process with four Rayon threads per run, BLAS and OpenMP at one.

## Cases and controls

Run the exact gas limit, conserved-energy sheet and original N = 96
regression as three independent REANA controls before the diagnostic
series. Check the nonzero-field jump against the mass, total-pressure
and total-energy flux conditions. Use one workflow per case and submit
all ready cases concurrently. Use one verified release test binary.

- Reference at N = 96, 192, 288 and 384. Keep the 6 × 8h × 8h box and
  the heating option. Repeat separately with force alone as a control.
- Halve only the Courant number to 0.15 with heat at N = 96, 192 and 384.
  This changes the adaptive clock and the timing of the cell sorts.
- With heat, retain the original clock rule and extend x from 6 to 9 at
  N = 96, 192 and 384. Use 3N/2 cells along x. The field reversals are
  now 2.25 from the centre. Spacing, transverse widths and the phase of
  the central tile are unchanged. This moves the outer velocity jump
  as well as the reversals and may affect the adaptive clock. It tests
  sensitivity to the periodic setup, not a single causal mechanism.

## Reductions fixed before the new runs

Use the first completed outer step at or after 0.3 and 0.45 for diagnostic
profiles without clipping the trajectory. The decision uses the exact
endpoint t = 0.6. For compression r, shock speed s = 1/(r−1) and downstream
pressure P, the expected state is (ρ, p, Bz) = (r, P, 0.8r). Use the existing
jump root and independently check the three fluxes. Report the signed
relative errors of the volume means over cells selected by centroid
distance from the midplane divided by st. The primary window is [0, 0.6),
as before. Also report [0, 0.3), [0.3, 0.6) and [0.6, 0.8) to separate
the stagnation region and the downstream shoulders. Record the mean absolute
errors and the signed departure of mean Bz from 0.8 times mean density.

- Require agreement of the original endpoint means with the rounded
  [archived rows](../heat/unit.txt) to 0.00005 at N ≥ 192. At N = 96
  preserve the original Rust assertions. Record any discrepancy.
- For each heated series call an observable decreasing only if the
  absolute primary error falls on every refinement. Use all registered
  resolutions of that series. Do not fit a smooth order at a shock.
- At N = 384 flag a clock or box effect on the primary pressure or
  field if the absolute shift from the heated reference reaches 0.005
  (half a percentage point). Compare that shift with the original
  error and report finer and coarser behaviour separately. Use the same
  scale to flag separation between the inner two disjoint windows.
  These are diagnostic flags, not new solver acceptance tolerances.
- Require positive density and pressure, finite measurements and no
  failed magnetic fit at recorded states. Track relative changes in mass,
  momentum (Euclidean norm divided by initial mass times unit speed)
  and gas plus owed plus magnetic energy. Use 10⁻¹⁰ for the endpoint
  budgets, with the energy criterion applying only with heat. Report the
  force-only defect. Report both ΣV V^(1/3) |div B| / ΣV |B| measures
  from [resolution.rs](../../../../../crates/galaxy-sim/src/magnetic/resolution.rs),
  the neighbour gradient trace and the signed area sum of arithmetic
  face fields divided by cell volume. These are measurements without
  a tolerance. This suite does not establish Galilean invariance or
  qualify strong-field applications.
