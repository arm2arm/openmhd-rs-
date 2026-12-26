# Vertical drift and prescribed dust support

M6b controls registered before execution. The [four tests](../../../crates/galaxy-sim/tests/dust_support.rs)
exercise the existing [disc integrator](../../../crates/galaxy-sim/src/disc.rs)
and [pressureless dust fluid](../../../crates/galaxy-sim/src/dust.rs).
All initial data and limits below are project choices. The reference
equations specialize [Rendon Restrepo et al. (2025), §§2.2–2.4, Eqs. 3–10](https://arxiv.org/pdf/2503.13136#page=3)
to a horizontally uniform column without self-gravity.

## Model and boundaries

Use binary64. The time, length and density units are Ω⁻¹, c_g/Ω and the
gas midplane density, with Ω = c_g = ρ_g(0) = 1. The stellar acceleration
is F_z = −z. Let D be a prescribed diffusivity in units of c_g²/Ω, τ the
stopping time and ε = ρ_d/ρ_g. For low loading and small stopping time,
the leading drift relative to the gas is w = τ F_z. The vertical dust
flux in stationary gas and the supported column satisfy

    F_d = ρ_d w − D ρ_g ∂z ε
    ∂z ln ρ_g = −z / C²
    ∂z ln ε = −τ(z) z / D                 (D > 0, F_d = 0).

For prescribed support set α_z = D Ω / c_g² and C² = (1 + α_z)c_g².
This uses a scalar effective pressure for the vertically varying gas.
Horizontal gradients vanish in the reference. The code evolves both
fluids with drag recoil and finite inertia, so these leading-order
profiles are approximate targets of the evolution. The test measures
neither turbulent stresses nor a diffusion coefficient.

Start with 4 × 4 × N cubic Voronoi cells, N = 24 and 48, of side 4/N.
The horizontal extent changes with N. Both runs sample one vertical
profile, with reflecting walls at z = ±2, periodic y and sliding radial
images. The stored coordinate is z + 2. Use gas-following mesh motion,
q = 3/2, orbital velocity −q Ω x along y for both species, x measured
from box centre, and no initial radial or gas vertical velocity. Sample
at centroids and multiply densities by the actual volumes. Use γ = 5/3
with the isothermal reset p = C² ρ_g after each hydrodynamic step.
The dust has no pressure. Set the Courant factor to 0.3, the orbital
step parameter to 0.05 and the inactive gravity fall parameter to 0.05.
There are no magnetic fields or self-gravity in these tests.

For every evolution require positive time increments up to the exact
endpoint, positive gas density and pressure, nonnegative dust mass and
finite velocities at the endpoint. Each species' absolute fractional
mass change must be below 10⁻¹⁰. Record step count, largest step and
the two mass errors in that order on each `ADVANCE` line. Use the
whole-column height H² = Σ m_d z² / Σ m_d throughout, including the
walls and without fitting a midplane or profile normalization.

## Frozen controls

### `terminal_drift`

Start from vertical rest with C² = 1, ρ_g = exp(−z²/2),
ρ_d = 10⁻⁵ exp[−(z/0.65)²/2], τ = 0.01 and D = 0. Evolve to t = 0.25,
or 25 stopping times. The terminal solution gives w₀ = −0.01 z and
H(t)/H(0) = exp(−0.01 t). The comparison allows the initial relaxation
from rest. The [earlier controls](../dust/README.md) include a separate
finite-inertia oscillator.

For |z| ≤ 1.5, excluding the reflecting boundary layers, require positive
Σ m_d w w₀ and measure [Σ m_d (w − w₀)² / Σ m_d w₀²]¹ᐟ² with w taken
from the two actual velocities. Require this error below 0.12 and 0.06
at N = 24 and 48 respectively. The whole column must contract and its
height ratio must differ from the terminal prediction by less than
0.002 and 0.001 respectively. Each `TERMINAL` line records N, drift
error, measured and predicted height ratios and largest step.

### `constant_support` and `epstein_support`

Use D = 0.02, C² = 1.02, τ₀ = 0.02, ε₀ = 10⁻⁵, a = z²/(2 C²),
ρ_g = exp(−a) and ρ_d = ε ρ_g. Start the dust with w = −τ(z) z.

| Case | τ(z) | ε/ε₀ |
| --- | --- | --- |
| Constant | τ₀ | exp[−τ₀ z²/(2D)] |
| Epstein | τ₀ / ρ_g | exp[−(τ₀ C²/D)(exp(a) − 1)] |

The Epstein coefficient passed to the solver is τ₀ C. Its local rate
uses the gas density and the isothermal speed C. This keeps the
specified stopping time at the midplane.

Evolve to t = 0.5. Pair each column with an identical initial state in
which only dust diffusion is disabled, keeping the gas pressure law
fixed. On the supported run measure Σ |mᵢ − Vᵢ ρ_ref(zᵢ)| / Σ mᵢ for
each species at the final centroids. Both errors and |H(t)/H(0) − 1|
must be below 0.025 for N = 24 and 0.0125 for N = 48. With diffusion
off the column must contract and the height ratio must fall more than
0.003 below its supported counterpart. Each `SUPPORT` line records
the law, N, gas and dust errors, then the two height ratios in order
of enabled and disabled diffusion.

### `ratio_diffusion`

Isolate the diffusive face flux on a fixed 4 × 4 × 16 grid of spacing
h = 0.25 with the same walls, Ω and γ. Set q = 0 and disable the vertical
tide and cooling. Start at rest with p = 1, ρ_g = 1 + 0.2 z,
ε = 10⁻⁵(1 + b z), τ = 0.1 and D = 0.04. Run both b = 0 and b = 0.1.
Uniform concentration must give zero flux even in stratified gas.
For one step of Δt = 0.001, predict the density from the analytic flux
F(z) = −D ρ_g(z) 10⁻⁵ b at interior faces and zero at the walls.

    ρ_d,new = ρ_d,old + (Δt/h) [F(z − h/2) − F(z + h/2)]

Require one accepted step and peak absolute relative dust density error
below 10⁻¹¹. Each `RATIO` line records b and the peak error.

## Execution and scope

Build the locked release target on the project Linux build host with
`cargo test --release --locked -p galaxy-sim --test dust_support --no-run`.
Verify the exported executable by SHA-256 on REANA. Run the four exact
test names in independent workflows there, each with `--exact --nocapture`,
one CPU, `RAYON_NUM_THREADS=1`, no nested thread teams, 2 GiB and a
15 minute wall limit. Keep the revision, build identity, executable hash,
command, exit status and full log of each case, including failures.

These short controls leave self-gravitating vertical evolution, resolved
turbulent support and box-size convergence open. The
[joint gravity controls](../joint-gravity/PROTOCOL.md) address the
gravitational field separately. The [cooling disc study](../dust-layers/README.md)
still fails the height and energy checks. The isothermal reset here
exchanges heat with a reservoir and supplies no independent energy gate.
