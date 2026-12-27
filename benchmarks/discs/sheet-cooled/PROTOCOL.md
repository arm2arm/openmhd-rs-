# Does a cooling sheet amplify a resolved radial perturbation?

Registered before the first run. The [contact ladder](../sheet-balance/RESULTS.md#contact-cooling-time-ladder)
had Q near one at its endpoint, with nearly all late shear work from
explicit viscosity. The [adiabatic linear comparison](../sheet-instability/PROTOCOL.md)
omitted cooling and physical transport. Here an independent linear calculation
tests both terms with gravity on. A homogeneous solution tests how a purely
viscous stress can reproduce the equilibrium α.

This is a new bounded initial-value problem. It does not continue the
earlier histories or change their verdicts. The seed, Q and measurement
times are project choices. Neither the published turbulent preparation
nor saturation, shocks, fragmentation or magnetic transport is tested.

## Physical and numerical choices

Use the [contact flux](../sheet-balance/CONTACT.md) and
[stress conventions](../sheet-stress/PROTOCOL.md) unchanged. The periodic
affine Voronoi sheet has sliding radial images, L = 8 in both directions
and unit depth. Use binary64 and the previous code units, mean surface
density, Ω and epicyclic frequency one, S = 1.5, G = 0.2, β = 20,
ν = 0.001 and thermal conductivity χ = 0.06. The two gases have γ = 2
(`g2`) and 5/3 (`g53`). The 2D self-potential is −2πGΣₖ/|k| with
no mean. The field, potentials, vertical boost and resistivity are zero.
Use the production SSPRK step, both half cooling substeps, all transport
and CFL checks and `step_contact` at every step. The small perturbation
should never activate the steep-jump part of the blend. The face trace
clamp stays enabled. No floors or changes of solver or clock on rejection.

Take Q₀ = 1.05 and p₀ = (Q₀πG)²/γ. Use k = 4π/L = π/2 (radial label
two), with x measured from the box centre. The original seed labels
(−2,1) and (1,1) only generate radial multiples of three by continuum
mode coupling. Here the near-marginal mode is seeded explicitly. In the
adiabatic, frozen-background approximation its squared frequency is
1 + γp k² − 2πGk. Report its zero crossing as context only. Diffusion
and cooling preclude treating this proxy as a measured growth rate.

At cell centres take

    Σ = 1 + ε D cos(kx),        pressure = p + ε P cos(kx),
    uₓ = ε U sin(kx),           uᵧ = ε V sin(kx),       u_z = 0.

Velocities are peculiar to (0,−Sx,0). At t = 0 set (D,U,V,P) =
(1,0,(2−S)/k,γp₀). This is an initially adiabatic compression with
zero linear perturbation of potential vorticity. A constant growth
exponent is not assumed.

| MODE | N | ε | Δt | End Ωt | Initial mean pressure |
| --- | --- | --- | --- | --- | --- |
| null | 32 | 0 | 1/128 | 6 | p₀ |
| fixed | 32 | 0 | 1/128 | 1 | discrete p★ below |
| wave | 16, 32, 64 | 10⁻⁵ | 1/128 | 6 | p₀ |
| half | 32 | 10⁻⁵ | 1/256 | 6 | p₀ |
| weak | 32 | 5 × 10⁻⁶ | 1/128 | 6 | p₀ |

## Independent continuum calculation

The homogeneous pressure satisfies p′ = (γ−1)νS² − p/β. Use the exact
continuum solution with p∞ = (γ−1)βνS² for the perturbation equations.
The [Newtonian stress and heat flux](../../../crates/mhd-vector-pot/src/shearing/transport.rs)
use the full shear and temperature pressure/Σ. To first order, the
cosine coefficients of Πxx, Πxy and Π:∇v are respectively
4νkU/3, ν(kV−SD) and ν(S²D−2SkV). The temperature amplitude is P−pD.
With the pressure work from −γp div u, the independent system is

    D′ = −k U
    U′ = 2 V + k P − 2πG D − (4/3) ν k² U
    V′ = −(2−S) U + ν S k D − ν k² V
    P′ = −γ p k U − P/β + (γ−1)[ν(S² D − 2 S k V) − χ k² (P − p D)].

Integrate with classical RK4 at 512 and 1024 steps per unit time.
Require all four coefficients to agree within 10⁻⁹ absolute at every
sample and use the finer result. Independently check the Jacobian by
centred differences of nonlinear primitive forces. Require initial
decompression, final D > 1, and passage from positive to negative
frozen adiabatic frequency squared over the six units of time.

For the homogeneous controls use the exact *discrete* pressure. With
z = Δt/β, F = z/[2 sinh(z/2)], p★ = p∞ F and pᵢ the initial pressure,

    p_split(t) = p★ + (pᵢ − p★) exp(−t/β).

Indeed the two half losses enclose a constant pressure increment
(γ−1)νS²Δt. For either null, Viscous = νS, cumulative heat per area
is νS²t and cumulative cooling is νS²t − (p_split−pᵢ)/(γ−1).
The fixed null has α = α_eq/F and α_eq = 4/[9 γ(γ−1)β] with no wave,
gravity stress or Reynolds transport. Its Q is below one. This exact
unperturbed solution is a short null control, not a stability claim.

## Measurements and decisions

Sample initially and every 1/16. Use both signed quadratures, twice the
area mean against cos(kx) and sin(kx), for Σ−1, uₓ, uᵧ and pressure−p_split.
Divide by ε for perturbed runs. Keep absolute units for both nulls.
The outside norm is the square root of twice the area mean squared
residual after the projection, including vertical speed with the same
normalization. Reconstruct the last coefficients and norm independently
from all lab-frame cell integrals, within 10⁻⁸ absolute. Verify the
initial coefficients and outside norm to 10⁻⁸ as well.

At every sample require finite data, exact epoch and step, positive
pressure and density, both global max/min ratios below 1.25, zero
magnetic diagnostics, mean density within 10⁻¹⁰ of one, peak absolute
conservation error and net gravity impulse per area below 10⁻¹⁰ and
absolute gravity work error per area below 10⁻⁵. Check the stress
normalization, zero initial cooling and dissipated heat, increasing
cooling and nondecreasing viscous heat. Recompute the earlier energy
account for each unit interval and the full interval by trapezoidal
integration. Keep |C_law/C − 1| < 0.001 and |storage+C−S T̄|/C < 0.1.
Report Q, pressure, the individual stresses, both α measures and
the storage, shear and cooling terms. For both homogeneous runs
require all analytic state, temperature-derived Q, heat, loss, stress,
α and mode predictions above within 10⁻¹⁰ absolute at every time.

For each γ define E as the Euclidean difference of the eight signed
coefficients over all epochs divided by the combined reference norm.
Use that same denominator for the outside norm over time. Retain the
[linear ladder](../sheet-instability/PROTOCOL.md) rules E₁₆ > E₃₂ > E₆₄ > 0,
log₂(E₁₆/E₆₄)/2 ≥ 1.5, E₆₄ < 0.05 and outside fraction < 0.05 on
the finest grid. Require initial decompression and net amplification
on the finest grid and relative error of its signed final D below
5%. Require the differences of the two 32² variants from the standard
32² trajectory, normalized by the continuum norm, each below 0.002.
Report the time of minimum D, final D and all failed checks. These are
linear response checks. No stationarity threshold is applied.

## Execution and release order

1. Require the previous instability, transport, stress and contact
   controls and [full 20-unit review](../sheet-balance/CONTACT_LADDER.md)
   with all nine controls. From `../sheet-balance` reproduce the saved
   review with `python3 -B duration.py ladder --through 20`.
2. Format and apply strict Clippy to the example and test harness. Build
   the locked offline Linux release with LTO off and 16 codegen units,
   using `cargo build --offline --locked --release -p mhd-vector-pot --example sheet-cooled`
   and `cargo test --no-run --offline --locked --release -p mhd-vector-pot --example sheet-cooled`.
   Before numerical jobs require each exact Rust test from this harness
   in its own REANA workflow with `--exact --nocapture`.

   * `tests::registered_cases_and_invalid_arguments`
   * `tests::axisymmetric_projection_keeps_the_signed_seed`
   * `tests::fixed_laminar_step_balances_cooling`

   Run each Python control separately on REANA with `check.py` and
   `test_cooled.py` in the same directory and
   `python3 -B -m unittest -v test_cooled.CooledTests.test_NAME`.
   Use NAME = `laminar_split`, `flux_jacobian`, `reference_refinement_and_onset`
   or `rejects_corruption`. No third-party Python packages are needed.
3. Use one CPU, one Rayon thread, single-threaded BLAS and OpenMP, 2 GiB
   per Rust workflow and 1 GiB for Python. Use one concurrent REANA
   workflow per ready case. On one identical solver binary first run
   the four homogeneous cases, with NAME = `g2` or `g53`, using
   `timeout 900 ./solver NAME N MODE`. Save `rows/NAME-N-MODE.txt`
   and `rows/provenance.json` in the previous ladder receipt format.
   Require `python3 -B check.py rows --nulls` to pass.
4. Only then release the ten perturbations from the table in parallel.
   Run `python3 -B check.py rows` for JSON on stdout and require exit
   status zero. Retain failed outputs and halt on failed prerequisites.
   No longer run or change to a previous gate is released.
