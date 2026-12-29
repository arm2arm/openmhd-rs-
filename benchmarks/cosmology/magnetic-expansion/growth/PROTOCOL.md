# Growing compression across a transverse field

Registered on 27 December 2026 UTC, before running the perturbed
histories. C2 needs a check with a live density perturbation in
addition to the [uniform boxes](../joint/RESULTS.md). Use the warm
mode of the [coupled box](../../coupled-box/README.md) with a paired
initial transverse field. Keep the failed [wave refinement](../RESULTS.md)
and the [hydrodynamic energy tests](../../coupled-box/README.md) separate.

## Initial state and evolution

Use the [joint integrator, units and force split](../joint/PROTOCOL.md)
on a periodic unit cube, Einstein–de Sitter expansion, G = H₀ = 1,
γ = 5/3, comoving total mean density 3/(8π), 16% gas and 84% dark
matter. Use N³ fixed gas sites at half indices, N³ equal-mass particles
at integer indices before displacement, a (4N)³ compensated TSC mesh,
θ = 0 and spline softening 1/16 at both resolutions. Use binary64,
magnetic permeability one, the stationary reference frame and the
same Cartesian Drift HLLD and topological curl. Retain the native
source around the Heun step, both gravity kicks and midpoint restart.
Apply no face-work correction, cooling, mesh motion or subcycling.

Write ρg for the mean comoving gas density, k = 2π, ε = 10⁻³,
S = sin(π/N)/(π/N), c* = 0.12 and F = 1 + εS cos(kx).
At a₀ = 1/4 take gas density ρg F, canonical velocity
qₓ = −√a₀ εS sin(kx)/k and P* = ρg c*² F^γ / γ. The cell window
applies to the density and velocity perturbations. Evaluate the
isentropic pressure from the cell density. Displace particles by
s = −ε sin(kx)/k at the unperturbed x and give them qₓ = √a₀ s.
All transverse velocities vanish. Set A* = φ* = 0 and B* = √a Bc.
Begin with uniform Bc = (0,B₀,0), for B₀ = 0 or √ρg/4. Include
the harmonic magnetic energy in the gas total. End at a = 5/16 in
32 or 64 equal intervals of ln a, retaining all CFL bounds.

## Independent linear prediction

In the continuum limit the transverse flux per comoving gas mass
is advected. A uniform initial field on a perturbed gas gives
δBc,y / B₀ = ε(Dg − 1) cos(kx) to first order. Write primes for
derivatives in ln a and define J = 1.5 (0.16 Dg + 0.84 Dd).
Integrate from Dg = Dg′ = Dd = Dd′ = 1 with classical RK4.

    Dg″ + Dg′/2 = J − k² [c*² Dg/a + B₀² (Dg − 1)/ρg]
    Dd″ + Dd′/2 = J

The magnetic coefficient follows from Bphys = Bc/a² and
ρphys = ρc/a³. The Alfvén speed squared scales as 1/a and
(aH)² = 1/a. The independent solution models the continuum limit.
Report the measured initial amplitudes separately to retain the
gas window and particle sampling. Require agreement of the 256-
and 512-step references to 10⁻¹¹. Check pressureless growing
solutions against a/a₀ and the unmagnetized warm endpoint against
the archived independent [DOP853 solution](../../../../tests/reference/c2_coupled_box/7cb8b2f6f0/report.json)
to 10⁻¹¹.

## Measurements and decisions

At every boundary measure cosine and positive-sine coefficients for
harmonics 1, 2 and 3. Use twice the mass-weighted mean of the basis
for each species at actual positions. For gas qₓ, Bc,y and P* use
twice the volume integral after subtracting their uniform values.
Treat each pair as cosine plus i times sine. Record the signed
evolution and the higher modes. For each species use the ratio of
the final fundamental to its own initial coefficient. Retain the
existing absolute relative growth error limit < 0.02, absolute
phase shift < 0.02 radians, and absolute relative change in final
amplitude on clock doubling < 0.001, for both fields at each N.
Compare the magnetic change divided by B₀ times the initial gas
mode to Dg − 1 and to the measured gas growth minus one. Record
the phase, second and third harmonics, guide contrast and induction
discrepancies as diagnostics. Omit the division in zero field.

Require finite histories, exact inventories and restarts, positive
density and pressure, and 0 < CFL ratio ≤ 1. Use the joint clock
tolerance 10⁻¹³. Check the initial states to 10⁻¹⁰ and reproduce
the recorded reductions from all owners at both ends to 10⁻¹²
absolute. Keep the 10⁻¹⁰ bounds on relative species masses,
mean comoving field, h max|div B*|/(√a √ρg/4) for all three
operators (h = 1/N), source pressure and flux preservation, total
momentum and net force. Use √ρg/4 even in the zero-field case.
Record each half-source contribution (b−a) ∫ |B*|²/(2a) d³x
for a → b with the immediate pre-source field. Verify the step
and accumulated work identities to 10⁻¹² absolute and require
the sums of absolute face mass and kick discrepancies below 10⁻¹⁰.
Retain the signed defect Δ(E* + Tdm + aU) − (U_old + U_new)Δa/2
− ΔW_B, its absolute sum and the mismatch of mass transport work
with gas kicks. Gravity can do real work on this perturbation.
Do not impose a homogeneous energy or speed bound on the solution.

## Execution

Use one locked offline Linux release with LTO off and 16 codegen
units. Require formatting and strict Clippy. Run each exact
expanding-guide test and each Growth test independently on REANA.
Stage growth.py, test_growth.py and joint.py together. After all
controls pass, replay both homogeneous boxes. Require their original
physical records and exact restart equality within this build.
Run the four N = 8 peers together and release the four N = 16 peers
only after the preceding checks pass. Use one CPU and thread per
case including OpenMP, Rayon and BLAS, 2 GiB for Rust, 1 GiB for
Python. Retain every command, digest, failure and raw stream.

~~~sh
./solver TEST --exact --nocapture
python3 -B test_growth.py Growth.test_NAME -v
./solver zero 32
./solver guide 32
./solver warm-zero N STEPS
./solver warm-guide N STEPS
python3 -B growth.py rows --through null
python3 -B growth.py rows --through 8
python3 -B growth.py rows --through 16
~~~

This tests small-amplitude coupled growth and induction on fixed
cells. It cannot establish shock fidelity, nonlinear collapse,
arbitrary moving-mesh gauges or agreement with AREPO.
