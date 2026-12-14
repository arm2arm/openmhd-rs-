# Live refinement of the gas and particle-mesh grids

14 December 2026 UTC · [Gravity #15](https://github.com/arm2arm/openmhd-rs-/issues/15) · [Earlier wave](../README.md) · [Slab identity](../SWEEP.md)

The initial motion term of the linear trial changed sign between
eight and sixteen force nodes at eight gas cells per wavelength when
the source was an analytic cosine. Check the same comparison on live
trajectories. Preserve the reference and both trial methods. Record
all results even if the sign does not change.

## Factorial design

Hold the particle sampling fixed at 8³ live particles at positions
(i,j,k)/8 in the periodic unit cube, masses (1 + 0.25 cos(2πx))/512,
zero initial velocities. The same particles occupy every second node
on a 16³ mesh. Their CIC density can contain additional Fourier modes.
Measure this effect separately from the analytic cosine sampled on
the force mesh. Neither comparison is an extrapolation to a continuum
of collisionless matter.

Vary gas resolution (4³ or 8³) independently of the force mesh (8³
or 16³). Keep the [registered fluid state and units](../PLAN.md),
including the exact cell averages of the two sinusoidal modes at
each spatial resolution. For every grid pair compare stationary
and translating generators and spectral, constant and linear
cross forces. Keep both self forces spectral. Use binary64 and
synchronized kick–drift–kick with h = H and H/2 through 2H,
H = 1/256. Alternate gas layers use caps h and h/2. Stop each
refinement chain on its own first failure. Retain the joint
restart at H. Expect 24 independent first levels and up to 24
independently gated second levels.

## Required checks

- Gate evolutions on a clean locked release build, the cosmology and
  driver tests, then independent checks of the force replay against
  the old direct Fourier calculation and of the slab quadrature.
  Use four Rayon workers, one BLAS thread and 8 GiB per case.
  Prefer the two cluster nodes. Use one REANA job per case if the
  cluster is unavailable.
- Bind motion, force, both grid sizes and the clock to the restart.
  Reject incorrect particle counts. Keep the existing 4³ control
  and changing-contact restarts readable. Verify the common initial
  particle state for every case and the analytic gas state at its own
  resolution. Require exact native and continuation trace agreement.
- Independently recover the Fourier potential, particle diagonal,
  particle accelerations, gas volume averages, reaction, both kicks,
  every face transfer, gas pressure, work and total energy. Require
  positive thermodynamics and finite states. For N gas cells require
  four scheduler ticks, 3N periodic faces, 5N committed transfers and
  2N mixed commits per gravity interval. Check net force, the
  applicable adjoint identity, geometric closure, all five conserved
  quantities and the three [magnetic diagnostics](../README.md)
  to 1e−10 absolute. At each step require the independent swept
  volumes to recover the shape and motion terms to 1e−12 absolute.
  Stop a case if the periodic mass-weighted mean log(P/ρ^γ)
  decreases by more than 1e−10 in any interval.
- Compare initial RMS force errors against the same physical
  continuum mode. Record the initial motion rate for both the
  particle representation and analytic source. At the final time
  compare signed gas work, motion, flux, self and total energy terms,
  including the change under step halving. Treat the stationary cases
  as a zero-motion check. Retain a smaller timestep only as evidence.
  Do not adopt a rule from this short control or infer performance
  under flow-driven deformation, expansion or collapse.
