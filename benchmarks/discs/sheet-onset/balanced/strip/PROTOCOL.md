# Radial resolution of the contracting sheet

Registered on 27 December 2026 UTC. The [pressure-supported experiment](../TRAJECTORIES.md)
stops at Ωt = 18. Its radial controls develop a narrow ridge. Check
whether the radial width and mass concentration converge at fixed
physical support before spending more cooling times on this grid.
This comparison is restricted to the axisymmetric control.

## Geometry and equations

Use the same hydrodynamic seed, β = 20 cooling, explicit transport,
sheet gravity, orbital shear, regularized affine moving cells, γ = 2 or
5/3, and binary64 arithmetic as in the [balanced histories](../RESULTS.md).
Retain radial sliding images, periodic azimuth and the SSPRK stage
account with permanent dyadic CFL halvings. Keep Lx = 8 and use Ly = 1/4,
so that 128 × 4, 192 × 6 and 256 × 8 cells have equal radial and
azimuthal spacing. For ky = 0 the Fourier sheet response per area
depends on kx alone. An azimuthally constant initial condition admits
this restriction. Do not copy columns or remove transverse modes.
No azimuthally varying wave or magnetized run is authorized by this
comparison.

## Source and geometry controls

Use a separate `strip GAS axis CAP 18 NX` entry in the existing
[sheet driver](../../../../../crates/mhd-vector-pot/examples/sheet-onset.rs).
Reject all other strip endpoints, grid sizes or modes. Preserve
the original square histories. Normalize exchanges by the actual area
and column means by the number of azimuthal cells. Verify the header
and parameters, dimensions, transverse variance for a rectangular
fixture, coincident masses and momenta at t = 0, and a short matched
128 × 128 versus 128 × 4 evolution for both gases. Require equal
accepted steps and rejected counts, restart identity within each
geometry and differences in samples and cell integrals at most
10⁻¹⁰ times max(1, |reference|). Include the original example tests.
Use the same locked release build (LTO off, 16 codegen units), formatting
and strict Clippy. Run each test as its own REANA workflow with one CPU,
2 GiB and one thread including Rayon, BLAS, OpenMP and Rust tests.

## Release order

Require all 12 balanced histories through 18, all source controls and
independent reader controls before strip trajectories. Use one CPU,
one thread and 2 GiB per history, one GiB per reader control. Run
independent cases concurrently with a 5,400 second limit per history.

1. Reproduce the four registered 128² radial controls on 128 × 4.
   Use both starting caps (1/256 and 1/512) and both gases. Require
   the same accepted clock, the original numerical tests at 32 and 64
   samples per unit and the original integrated work closure limits.
   Compare the physical samples and per-unit powers to 10⁻⁸ times
   max(1, |reference|). Compare each conserved cell integral per unit
   area at 6, 12 and 18 to that tolerance across repeated rows.
   Require azimuthal density RMS below 10⁻⁸ at all stress samples.
2. Only if the square comparison passes, repeat both caps and gases
   on both finer grids. Apply the same structural, transverse and
   numerical checks. Keep every failure. Stop at 18 in every case.

Compare peak surface density, physical half-peak and half-contrast
widths, mass in contiguous bands of widths 1/8, 1/4 and 1/2, peculiar
velocities, pressure and profiles restricted to 64 radial bins.
Report both grid differences and both caps, together with the signed
energy and stage contributions. No order of convergence or physical
acceptance threshold is assigned to this comparison. An unresolved
radial ridge precludes interpreting that control as spatially converged.
Full two-dimensional histories, domain-size checks and stationarity
over cooling times remain independent requirements.
