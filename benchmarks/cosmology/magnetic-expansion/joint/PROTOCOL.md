# Does a uniform guide field remain frozen with gravity and dark matter?

Registered on 27 December 2026 UTC as a C2 operator control. Combine
the [native magnetic source](../../../../crates/mhd-vector-pot/src/moving3/expansion.rs)
and a live gravity solve for both components. The [earlier strip](../RESULTS.md)
omits gravity. The [coupled box](../../coupled-box/README.md) requires
zero field. Preserve both experiments, including the strip refinement
failure. This control is independent of the nonlinear C1 comparison.

## Two homogeneous boxes

Use an Einstein–de Sitter background with G = H₀ = 1, unit comoving
periodic side, mean mass density 3/(8π), 16% gas and 84% dark matter.
Take 8³ fixed gas generators at half-index centres and 8³ equal mass
particles on the integer lattice. Use a single compensated TSC 32³
particle mesh and fully opened Gaussian-split TreePM short force with
θ = 0 and comoving spline softening 1/16. Include both species in
every field evaluation, including the gravitational potential. Keep
the measured pair potential energy U. Sampling a homogeneous lattice
can give nonzero U even when accelerations vanish by symmetry.

Use the [project variable conventions](../CONVENTIONS.md) in binary64,
γ = 5/3 and magnetic permeability one. Set q = a v_pec = 0 and take
P* = a⁵P = ρg 0.12²/γ with ρg the mean comoving gas density.
Let B₀ = √ρg/4. Use Bc = a²B = (0,B₀,0) in `guide` and zero in
`zero`. Initialize A* and φ* to zero and B* = √a Bc as a harmonic
field. The initial gas energy is P*/(γ−1) + a₀ |Bc|²/2. Keep the
stationary zero reference frame, Cartesian Drift HLLD, mesh-scaled
residual correction, topological curl and single total energy.
Exclude cooling, refinement, mesh motion and individual time steps.

Evolve from a₀ = 1/4 to 5/16 in 32 equal intervals of log a. For
each interval [a,b] kick both species using the common gravity field.
Apply the native expansion source to m = [2/(1/√a+1/√b)]², advance
the gas by Heun and drift the particles through Δτ = 2(1/√a−1/√b),
then apply the source from m to b. Recompute the field and kick
both species. Kick integrals are 2[(ab)^(1/4)−√a] and
2[√b−(ab)^(1/4)]. Use mean velocity for kinetic work at each kick.
Record the face mass transfers and work separately from the kick.
The zero-field face-work adjustment is excluded.

## Checks and reporting

Record one row at each boundary, a step budget for each interval,
and all 512 cells and 512 particles with their fields at both ends.
Include the three independent divergences from the least-squares
cell gradient trace, arithmetic face flux and limited reconstructed
face flux. Restart from the midpoint on the same binary. Require
matching native state digests at all 17 shared boundaries, including
the scale factor, both species and accumulated work.

The solution has constant ρc, P*, Bc and zero canonical velocities.
The expected final physical density, pressure and nonzero magnetic
field relative to the initial values are 0.512, 0.32768 and 0.64.
Require finite values, positive gas density and pressure, the exact
sample inventory and a positive CFL ratio at most one. Require
relative errors ≤ 10⁻¹⁰ in each component mass, density and pressure.
Use B₀ for both fields as the denominator of magnetic errors including
h max|div B*|/(√a B₀) with h = 1/8. Require errors ≤ 10⁻¹⁰ for
these quantities, source pressure and flux preservation, maximum speed,
maximum acceleration, total momentum and net force, with absolute
units for the latter four. Require clock errors ≤ 10⁻¹³ absolute.
Check the following budgets per step and cumulatively to 10⁻¹²
absolute. Retain the sum of absolute residuals separately. Total
unsigned mass transport and the largest A* and φ* are diagnostics.

* Recover U as half the sum of mass times potential of both species.
  Exclude the mesh diagonal from pair energy. Check the native gas
  and particle energy sums, mass transfers, midpoint kick work and
  cumulative signed work.
* Each source a → b contributes (b−a) ∫ |Bc|²/2 d³x. Check against
  the pre-source field to 10⁻¹⁰ relative for nonzero work. Compare
  cumulative work with
  (a−a₀)|Bc|²/2, also to 10⁻¹⁰ relative when nonzero.
* Retain the signed step defect
  Δ(E* + Tdm + aU) − (U_old + U_new)Δa/2 − ΔW_B.
  Here E* is the integrated gas energy and W_B is the expansion
  work on the field. Apply no energy repair.

A successful null checks the coupling and the homogeneous flux law.
Symmetry suppresses gravity, currents and peculiar motion. This
cannot quantify perturbed growth, establish a nonuniform gauge,
validate nonlinear motion or replace the matched AREPO comparison.

## Execution

Use one locked offline Linux release of expanding-guide and its test
harness with LTO off and 16 codegen units. Require formatting and strict
Clippy. On REANA run every exact Rust example test and every Joint
Python method separately. Stage joint.py and test_joint.py together.
After all controls pass run both boxes concurrently. Use one CPU
and thread per job, including OpenMP, Rayon and BLAS, 2 GiB for Rust
and 1 GiB for Python. Retain the executable and output digests, all
receipts and any failures. Reduce the archived streams separately.

```sh
./solver TEST --exact --nocapture
python3 -B test_joint.py Joint.test_NAME -v
./solver zero 32
./solver guide 32
python3 -B joint.py rows
```
