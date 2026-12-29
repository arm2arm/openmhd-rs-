# Does volume gravity remain reciprocal while gas cells deform and the box expands?

Registered 27 December 2026 UTC for C2. The [earlier odd-lattice
control](../../m4/adaptation/volume/work/TREEPM_KICKS.md) used prescribed
translation at a = 1. Its mechanical kick account closed while binding
and mechanical work disagreed. Here the fluid determines the motion
of product planes. Measure both errors again with Gaussian long and
short forces on live gas and particles, first at fixed scale and then
in an expanding background. The gas and particles share a clock.

## Two seeds

Use binary64 in a periodic cube of unit comoving side length, G = 1,
mass M = 3/(8π), gas fraction 0.16, ideal gas γ = 5/3 and no cooling.
Use a³ρ, q = a v_pec, a⁵P and dτ = dt/a² throughout. Set the mean
field, vector potential, cleaning scalar and reconstructed magnetic
field to zero. Retain the same mass and comoving state at both starts.

Use 3³ equal cubic gas volumes with coordinates (j + 1/2)/3 and
3³ equal-mass particles at j/3 in each direction, j = 0,1,2. Keep the
two ID inventories distinct. The homogeneous case has f = 1 and q = 0
for both components. The offset case uses s = sin(π/3)/(π/3) and

    f = 1 + 0.08 s cos(2πx)
    q_gas = (−0.06 s sin(2πx), 0, 0)
    x_dm ← x_dm − 0.06 sin(2πx_dm − 1)/(2π) modulo one.

Evaluate the gas fields at the initial cell centres. In both cases
the comoving gas density is 0.16 M f and pressure is
0.16 M (0.25²/γ) f^γ. Particle momenta start at zero. The initial
gas pressure is a prescribed function of the cell density. Neither
initial condition is a growing-mode solution. Keep the same 27 gas
owners, with no split, merge or imposed bulk translation. Use
`MeshMotion3::Planes` with zero Lloyd iterations and no speed cap.

## Force and clock

At both ends of each step rebuild the volume-integrated CIC map on
the actual Voronoi cells and current particle positions. Use the
[instantaneous TreePM reference](../../m4/adaptation/volume/work/TREEPM_REMAP.md)
with Gaussian length 1.5 PM cells, cutoff eight Gaussian lengths,
comoving spline softening 0.005 and fully opened point pairs. Keep
the gas self interaction. Remove only the particle diagonal from
the PM binding. Include gas–gas, gas–particle and particle–particle
short terms once each with base gas quadrature. Limit each boundary
to 1,000,000 CIC candidates and 500,000,000 charged short evaluations.
Use a hydro image budget of 100,000. Record resources, work and
peak memory. Changing PM side from 30 to 33 also changes the split
and cutoff. It cannot isolate a pure cell sampling error.

Compare two and four synchronized steps to a total drift of 1/1024.
At fixed a = 1 use equal step widths D and kicks K₀ = K₁ = D/2.
For expansion use Einstein–de Sitter with H₀ = Ωm = 1, a = 1/4 to
(2 − 1/2048)⁻² in equal log intervals. For each interval [a,b]
obtain the factors from `FlatLambdaCdm::step_factors`. Compare with
the analytic forms at m = √(ab)

    D = 2(1/√a − 1/√b)
    K₀ = 2(√m − √a)
    K₁ = 2(√b − √m).

Apply the same opening impulse per unit acceleration to both species.
Drift particles with half-kicked q and advance gas by D. Evaluate
the fresh field before the closing kicks. The moving gas integrator
applies a half drift for each source update, so scale its supplied
acceleration by 2Kᵢ/D. Use unscaled fields for forces and binding.
Keep trial particles private until a gas step succeeds.

## Measurements and decisions

Require all states and diagnostics finite, positive density and
pressure, zero magnetic quantities, complete synchronized samples
and gas and particle ID inventories. At every boundary require
net force and |U − Σ mΦ/2| within 2 × 10⁻¹¹ in box units. Require
geometric conservation within 10⁻¹², fractional mass errors in each
species and absolute combined momentum drift within 10⁻¹⁰. Bound
accumulated absolute kick-work and gas face mass reconstruction
errors by 10⁻¹⁰. At every step require |ΔE_gas − W_gas| and
|ΔK_dm − W_dm| within 10⁻¹⁰. Use the corrected mass transfers
at moving faces.
Record the transport work from the time-centred drop in aΦ separately.

Measure Δ(E_gas + K_dm + aU) − (U₀ + U₁)Δa/2 at each step. Require
the sum to agree with the corresponding endpoint balance within
10⁻¹¹. Keep this signed defect, local entropy changes and the mismatch
between transported work and impulses visible. Do not repair energy.
Closure of the arithmetic ledger alone cannot qualify heating.

In the uniform controls require maximum speed and acceleration and
relative density and pressure drift within 10⁻¹⁰. In each offset
case require initial gas force magnitude, maximum relative volume
change and accumulated unsigned face mass transport each above 10⁻¹⁰.
Measure the opposite particle force and the fundamental density
components for both species, integrating over each gas cell in x.
Report signed changes in the force, mode, pressure and energy records
under the separate step and mesh changes where available.

For each four-step offset run on 30³, restore the midpoint with the
native gas checkpoint and ordered particle data. Require identical
subsequent numerical records and final bytes. Repeat the final force
evaluation on the same volumes with gas quadrature refinement one.
Keep the same work caps. An allocation or work-limit rejection leaves refinement
unmeasured and must be reported separately. Both produce the
same allocation error in the depth-one reference. Otherwise report species
force differences and mass-weighted RMS changes. This comparison
does not set an accuracy tolerance. Retain every earlier resolution,
shock, entropy and work failure. No adaptive or matched collapse
run follows from this short control.

## Execution

Require a locked offline Linux release with LTO off and 16 codegen
units, formatting and strict Clippy. Run every test of the
[example](../../../crates/cosmology/examples/volume-expansion.rs)
individually as `./solver tests::NAME --exact --nocapture`. Stage
review.py and test_review.py together, running each method separately
as `python3 -B test_review.py Review.test_NAME -v`. Require all tests
before the first evolution. Use one concurrent REANA workflow per
ready case, one CPU, one Rayon and OpenMP/BLAS thread, 2 GiB for Rust
and 1 GiB for Python. Use the same executable in every evolution.

For REGIME = static then expanding, first require the uniform control.
Then run the three offset cases concurrently. Require all static
controls before releasing the expanding cases.

```sh
timeout 900 ./solver REGIME uniform 30 2
timeout 900 ./solver REGIME offset 30 2
timeout 900 ./solver REGIME offset 30 4 --restart --refine
timeout 900 ./solver REGIME offset 33 4
```

Archive stdout and exit status, revision, receipt and hashes. Use
`python3 -B review.py rows --through STAGE` after each group with
STAGE in order static-uniform, static, expanding-uniform, expanding.
A failed prerequisite stops the sequence. Retain the original
records in any subsequent investigation.

The separate reader checks absolute arithmetic agreement to 10⁻¹⁴
for times, expansion factors and analytic clock integrals, 10⁻¹¹
for geometry, drift and repeated derived quantities, 2 × 10⁻¹¹
for force and potential identities, and 10⁻¹⁰ relative for recovered
gas pressure. Use the base masses in the paired force RMS by ID.
Full restart bytes and zero vector potential, cleaning scalar and
field are native checks. Recompute the zero-field pressure and
verify the associated digest records independently from stdout.
