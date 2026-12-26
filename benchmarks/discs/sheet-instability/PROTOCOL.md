# Linear self-gravity of a rotating sheet

Frozen before execution on 26 December 2026 UTC. This is the M6a linear
comparison on the [affine Voronoi mesh](../magnetic-shear/README.md).
The [driver](../../../crates/mhd-vector-pot/examples/sheet-instability.rs)
evolves the full conservation laws. The [reduction](check.py) uses a
closed-form mode or a five-variable linear system.

## Physical problem

Use the razor-thin, unsmoothed kernel −2πG/|k| with the mean omitted,
as in [Riols & Latter (2016), Eq. 11 and Appendix A](https://arxiv.org/pdf/1605.01873).
Take the unperturbed surface density, rotation frequency Ω, epicyclic
frequency κ, adiabatic sound speed and magnetic permeability as one.
The time unit is 1/Ω and the length unit is the sound speed divided by Ω.
The domain is 2π × 2π with unit numerical depth, sliding radial images,
periodic y, v₀ = −1.5 x in y and no vertical dependence. The equation of
state is ideal, γ = 5/3, P₀ = 1/γ. Use G = 1/(πQ). Pressure and density
perturbations start equal, so they also stay equal in the continuum
linear problem. This is the *adiabatic* version of the isothermal test in
Appendix A1. No cooling, explicit transport, stratification, physical
dust or limiter is active.

Use binary64, N × N × 1 cells and unfiltered centred reconstruction.
The three-stage SSPRK step is 1/(4N). Sample the initial condition and
every 0.25 through the final time. Each case uses one rank and one Rayon
thread. In units of ε = 10⁻⁵, initialise surface density and pressure
perturbations as cos θ at the moving generators. All velocities below
are relative to the background shear, in units of ε. Start with zero
residual vector potential, cleaning scalar and vertical perturbation.

## Axisymmetric ladder

For θ = x, a mode with k = 1 satisfies

    ω² = κ² + c² k² − 2πG Σ₀ |k| = 2 − 2/Q.

For Q < 1 let s = √(−ω²), set u = −s sin x, v = 0.5 sin x and multiply
the initial four perturbations by exp(s t) for the reference. For Q > 1
choose ω > 0, u = ω cos x and v = 0.5 sin x. Translate all four initial
profiles by replacing x with x − ωt. This travelling choice separates
phase error from amplitude damping and gives at least one full oscillation.

| Case | Q | Initial mean field | End time |
| --- | ---: | --- | ---: |
| grow625 | 0.625 | zero | 2 |
| grow800 | 0.8 | zero | 2 |
| wave1250 | 1.25 | zero | 10 |
| wave2000 | 2 | zero | 10 |

Measure growth from log(final density amplitude / initial amplitude)
divided by elapsed time. Measure angular frequency by summing signed
phase increments of the complex density coefficient (cosine component
plus i times sine component) and dividing by elapsed time. Reject an
unresolved phase increment of magnitude ≥ π/2. For grow800 on N = 32
repeat with half steps and separately with vertical translation speed
0.25 applied to the mesh and gas.

## Leading waves

After the axisymmetric ladder passes, use the leading wave in
[Appendix A2](https://arxiv.org/pdf/1605.01873#page=16) with Q = 1.1358,
k = (−2 + 1.5t, 1) and θ = k·x. Use the actual generator coordinates
at each sample. The wave swings through kₓ = 0 at t = 4/3. Use
deterministic initial u = 0.5 sin θ, v = −0.25 sin θ and end time 3.
These amplitudes, grids, sample times and tolerances are project
choices. The two cases use the energy equation.

| Case | Mean Bₓ | Mean Bᵧ(t) |
| --- | ---: | ---: |
| swing | 0 | 0 |
| magnetic | 0.15 | 0.3 − 1.5t × 0.15 |

For density contrast D, pressure perturbation D and field perturbations
bₓ, bᵧ multiplying cos θ, and velocities U, V multiplying sin θ, define
H = (1 − 2/(Q|k|)) D and J = kₓ bᵧ − kᵧ bₓ. With B denoting the
winding mean, linearisation in this real basis gives

    D'  = −kₓ U − kᵧ V
    U'  = 2 V + kₓ H + Bᵧ J
    V'  = −U/2 + kᵧ H − Bₓ J
    bₓ' = kᵧ (Bᵧ U − Bₓ V)
    bᵧ' = −kₓ (Bᵧ U − Bₓ V) − 1.5 bₓ.

Integrate these equations independently with classical RK4 in Python
at steps 1/512 and 1/1024, starting from (1, 0.5, −0.25, 0, 0). Require
the two trajectories to agree within 10⁻⁹ absolute per coefficient and
|k·b| below 10⁻⁹ at every finer sample. Use the finer reference. The
five-variable solve evolves field components directly and never calls
the mesh, potential, face solver or FFT. For magnetic at N = 32 repeat
with an in-memory checkpoint round trip at t = 1.25, before the swing.

## Frozen comparison rules

1. Run each standard case at N = 16, 32, 64. Use both quadratures of
   density, u, v, pressure, bₓ and bᵧ. Subtract the time-dependent mean
   field and shear before projection. For each quantity f the coefficients
   are 2⟨f cos θ⟩/ε and 2⟨f sin θ⟩/ε. Across all times and all twelve
   coefficients E is the Euclidean norm of the differences divided by
   the Euclidean norm of the reference. Every ladder must satisfy
   E₁₆ > E₃₂ > E₆₄ > 0, log₂(E₁₆/E₆₄)/2 ≥ 1.5 and E₆₄ < 0.05.
   On the finest grid also require the norm outside these modes
   (including the vertical perturbations) below 0.05 of the same
   reference norm. Compute its square by subtracting the summed
   projection squares from 2⟨Σ f²⟩/ε² at each sample. This checks for
   power scattered into other modes, including the mean.
2. On N = 64 every axisymmetric rate or frequency must be within 1% of
   its analytic value. On grow800 at N = 32 the absolute change in
   growth rate must be < 0.002 with half steps and < 10⁻⁸ under the
   vertical boost. The magnetic restart must reproduce every sampled
   value and the final checkpoint digest exactly on the same executable.
3. At every stored epoch require finite measurements, positive pressure
   and density, absolute residuals below 10⁻⁹ in all five integrated
   budgets after orbital, boundary and gravity terms, cumulative net
   gravity impulse below 10⁻⁹ per component, and absolute gravity work
   residual below 10⁻⁸. The latter is ΔW + work − background work −
   explicit shear work, W = ΣmΦ/2. Require mean field error < 10⁻¹⁰
   and h max |∇·B| < 10⁻¹⁰ for the centred derivative interpolated
   across sliding rows. Report the independent h max |∇·B| from the
   sum of arithmetic face fields dotted into area vectors divided by
   volume. Here h = 2π/N. Both diagnostics are absolute. No division
   by the zero hydrodynamic field is used.
4. Reject incomplete or duplicate samples, wrong cases, inconsistent
   step counts and initial projections differing by more than 10⁻⁸
   absolute in ε units. Keep all failed runs. A failed axisymmetric
   prerequisite blocks the leading-wave jobs. No result here qualifies
   nonlinear saturation, fragmentation or convergence of dust layers.

## Execution

Run formatting and target Clippy checks, then build once on Linux under
Slurm with LTO disabled and 16 codegen units. Use
`cargo build --offline --locked --release -p mhd-vector-pot --example sheet-instability`.
Record the source revision and SHA-256 of the driver. Before numerical
jobs, verify the driver digest on REANA and run the reducer preflight
there with `python3 -B benchmarks/discs/sheet-instability/test_check.py`.
Require a successful preflight and the verified binary for every case.

Submit each row of
`python3 -B check.py list-axis` as a separate simultaneous workflow with
one CPU, 1 GiB and `RAYON_NUM_THREADS=1`. Each row gives the arguments
`CASE N VARIANT` to `sheet-instability`. Save stdout as
`ROWS/CASE-N-VARIANT.txt` alongside the workflow receipts. Run
`python3 -B check.py axis ROWS` to check the first 14 histories.
After a pass, submit the seven rows of `python3 -B check.py list-swing`
with the same executable and resources, then run
`python3 -B check.py all ROWS` on all 21 histories. Archive all source,
binary, row and receipt hashes and the verdict. This registration
contains no measured outcomes.
