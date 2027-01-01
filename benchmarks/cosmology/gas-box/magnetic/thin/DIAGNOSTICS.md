# Thin gas in the shared-clock box, diagnostic registration 1

1 January 2027, before reducing any snapshots in this investigation.
The [original comparison](../README.md) already failed at 64³ in
the first two bins (1.72 and 1.55 against 1.25) and at 100–320
(2.04 against 2). Keep all thirteen results and all six internal
results, including both histories. No changes to the [protocol](../PROTOCOL.md),
the 50 comoving Mpc/h periodic adiabatic box, seed or references.
Use the serial gas-magnetic solver, γ = 5/3, f64, shared clock,
angled mesh and 1e-14 h gauss comoving along z.

* Original run directory identifies 070a8699854e8406ba2ce37d71cec5f8dca0d10f.
  Logs 614071/614072 give executable SHA-256
  6e557fbd3548fa15a4c96ac26cef5fcd8b5225716b634f8ad77d0b40c16e24c0.
  Log 614073 is a zero-step restart. Verify histories and the initial
  catalogue before using the archive. Keep the two original AREPO runs.
* Reference rows through e87c5587f180a8dd23389665dc34ff4ca86c60ab,
  investigation starts at 25c466285035d64c9b2282d6bdf58d132b077ba0.
  PR 574 at 32b78822a6ed67429ea654217b56455b6fdd4faa overlaps
  cosmic-box, cosmic.rs, carried.rs and damping, force and heat.
  Its divided stencils and ghost offsets leave the serial two-ring fit,
  Heun map and uniform-field increment algebra unchanged. Record the
  integrated main before measuring a candidate.
* Compare the 32³ initial state and every available matched epoch.
  Use the AREPO dark lattice, periodic centred differences, positive
  determinant and percentiles of frozen.py. Match by ID and requested
  epoch, record actual scale factors. In each of the three bins below
  the mean use the original mass median and exact half-decade edges.
  Show raw counts and empty bins. Mark the first resolved departure
  where at least 20 samples in each of native, frozen and AREPO give a
  factor above 1.25 against frozen. Also report the earliest differences
  without that cutoff. This locator is diagnostic only. The continuum
  identity is exact before shell crossing. The centred stencil, common
  gas and dark flow and bin-wise comparison are approximations.
* Separate expansion and units by checking the stored uniform component
  divided by √a against the seed, the initial output, and volume energy
  against the account. Verify file binding. Separate comparison from
  evolution by replaying the published endpoints with field.py and by
  recording unweighted gas medians as a sensitivity check only.
* Separate reconstruction from accumulated transport by holding native
  A and gas fixed. Reconstruct the local curl plus the same mean by
  periodic least-squares on the nearest 32 centres, including the centre,
  quadratic basis, weights 1/(1+r²/h²) in the residual, h = V^(1/3).
  Compare the mean alone, the full published field, and this local curl.
  As a spatial check use a synthetic periodic sinusoidal potential at
  the same centres and measure the recovery of its analytic derivative.
  No such estimate replaces a field used for acceptance. Check affine
  deformation and uniform expansion separately before attributing a
  discrepancy to the update. A static refit cannot undo transport error.
* Pilot only, one process, one BLAS thread. Archive reduction estimate
  1–3 minutes, cap 8 minutes at 4 CPUs and 8 GiB. Historical 48-thread
  costs 664 s and 7787 s inform later bounds. Check queue and report
  cumulative allocated core-hours. No 128³ execution or change to the
  separate mhd-vector-pot question.
