# Stress, cooling and mean Q in a razor-thin sheet

Pre-execution registration for the [M6a stress diagnostic](../../../crates/mhd-vector-pot/src/shearing/stress.rs).
The three [controls](../../../crates/mhd-vector-pot/tests/sheet_stress.rs)
have analytic references. The [hydrodynamic pilot](../../../crates/mhd-vector-pot/examples/sheet-stress.rs)
ends at Ωt = 2, one tenth of a cooling time. **Saturation remains open.**
[Riols & Latter (2016), §3.1 and Fig. 1](https://arxiv.org/pdf/1605.01873#page=5)
ran their nonfragmenting states to at least 600 Ω⁻¹. Their turbulent
preparation, large box, resolution, fragmentation comparisons and
magnetised series require separate registrations.

## Observables

Use [§§2.1–2.2, Eqs. 5–10](https://arxiv.org/pdf/1605.01873#page=3).
Lengths are in initial nominal sound heights, times in Ω⁻¹, Ω = 1,
unperturbed surface density and magnetic permeability are one. Use
binary64, the ideal-gas law P = (γ − 1) U of §2.1 and c² = γ P / Σ.
This fixes U = P / (γ − 1) where the internal-energy expression in §2.2
conflicts with §2.1. All runs use G = 0.2, S = 1.5 Ω, unit numerical
depth, no vertical variation, sliding x images and periodic y. Apply
the unsmoothed [sheet kernel](../../../crates/mhd-vector-pot/src/shearing/gravity.rs)
on the [affine Voronoi mesh](../magnetic-shear/README.md).

Let brackets denote the area mean. The cells have equal area. Subtract
the grid velocity (0, −S x, W) from each gas velocity to obtain u.
Use the full field B including the winding mean. With the centred
derivatives D used by the [transport operator](../sheet-transport/PROTOCOL.md),
the outward fluxes in surface pressure units are

    R = ⟨Σ uₓ uᵧ⟩
    M = −⟨Bₓ Bᵧ⟩
    V = ⟨Σ ν (S − Dₓ uᵧ − Dᵧ uₓ)⟩
    Gxy = π G Σ_{k ≠ 0} |Σₖ|² kₓ kᵧ / |k|³
    T = R + M + V + Gxy
    α = 2 T / (3 γ ⟨P⟩)
    Q = Ω ⟨sqrt(γ P / Σ)⟩ / (π G ⟨Σ⟩).

The sign of V follows the outgoing flux. For a force +div Π in
momentum, that flux is −Πxy. The code differentiates the full velocity
as in the [laminar heating test](../sheet-transport/RESULTS.md), so
V = Σ ν S in uniform shear. Eq. 6 uses the perturbation u and Eq. 9
prints +Πxy. We keep V separate to expose the convention in comparisons.

The gravity sum includes both conjugates, with Fourier coefficients
normalized by the number of cells. Each potential mode decays away
from the sheet as exp(−|k| |z|). Integrating its squared amplitude over
z supplies the extra 1/|k| in the stress. Equivalently, differentiating
the potential energy with respect to time at fixed row masses gives
S times area times Gxy, since dkₓ/dt = S kᵧ. Sample the solver's
instantaneous shear power and divide by S and area. This retains its
radial band folding, zero derivative at the radial Nyquist boundary
and omission of the mean and y Nyquist modes.

Write an overbar for a trapezoidal time average on successive actual
sample times, including both window endpoints. Report each mean flux,
mean pressure, Q and α, and the distinct pressure-weighted coefficient
2 T̄ / (3 γ P̄). The latter is the coefficient that enters the steady
energy balance. The thermal decay time is β / Ω. Per unit area define

    E = ⟨Σ |u|² / 2 + |B|² / 2 + P/(γ − 1) + Σ Φ/2⟩
    C = Δ(cumulative cooling / area) / Δt
    C_law = Ω P̄ / [(γ − 1) β]
    residual = ΔE/Δt + C − S T̄.

For stationary energy and matching cooling rates, S T̄ = C_law implies
α_eq = 4 / [9 γ (γ − 1) β]. At β = 20 this is 0.02 and 1/90 for γ = 5/3
and 2 respectively. Retain the storage term and measured cooling over
finite windows. The residual includes time quadrature and numerical
flux differences. It is separate from the integrated conservative
budget evaluated by the evolution.

## Three deterministic controls

Use no numerical regularization. Unless given below, take zero imposed
field, W, residual vector potential, cleaning scalar, vertical and
peculiar velocities, and transport coefficients. The common absolute
comparison limit is 10⁻¹¹. At every measured endpoint require positive
density and pressure. Apply the limit to all five integrated conservation
residuals, gravity work balance, mean field errors and both maximum
absolute divergences. These are the row-interpolated centred derivative
and the arithmetic-field flux through Voronoi faces divided by volume.

1. `oblique_stress_and_mean_q` samples 16² cells in a 2π square at
   t = 0 for k = (±2, 1), γ = 5/3, β = 20, W = 0.25, ν = 0.01,
   B = (0.1, −0.15, 0). For f = cos(k·x), s = sin(k·x), set
   Σ = 1 + a f, c = 1 + b f, (uₓ,uᵧ) = (A f, B₁ f + C s), with
   (a,b,A,B₁,C) = (0.25,0.15,0.2,−0.3,0.1).
   Require R = A B₁/2, M = 0.015, V = ν [S − a C sin(kₓ h)/(2 h)]
   with h = 2π/16, Gxy = π G a² kₓ/(2 |k|³), and the corresponding α.
   Check the kinetic, magnetic and potential energies against
   (A² + B₁² + C²)/4, |B|²/2 and −π G a²/(2 |k|). Check mean Σ = 1,
   mean P = (1 + b²/2 + ab)/γ and Q = 1/(π G).
2. `nonuniform_time_windows` evolves 8² cells in a unit square at
   Δt = 1/128 with γ = 2, β = 1, Σ = 1, P = 0.5 and B = (0.2,−0.1,0).
   Sample at 16, 24 and 80 steps. Use weights (1,8,7)/16 applied
   independently to the exact P(t) = 0.5 exp(−t), M(t) =
   0.2 (0.1 + 0.2 S t), α(t) and Q(t). Check both α reductions,
   their difference above 10⁻⁴, mean Q, M and shear power, C_law,
   actual cooling from the endpoint pressure drop, storage and zero
   residual. Reject short, repeated, reversed, nonfinite, inconsistent
   or decreasing-cooling histories and missing cooling or sheet gravity.
3. `laminar_cooling_balance` evolves 8² cells in a unit square for
   96 steps of 1/128 with Σ = 1, β = 20 and both γ values. Sample
   initially and every eight steps. Set H = 1/[γ (γ − 1) β] and
   ν = H/S². The fixed point of the symmetric split is P = F/γ
   with F = z/[2 sinh(z/2)], z = Δt/β. Start there. Require
   V = H/S, shear power and C = H, C_law = F H, zero storage and
   residual, seam work and viscous heat equal to 0.75 H, unchanged
   mean pressure, mean Q = sqrt(F)/(π G), both α values equal to
   α_eq/F and agreement with the continuum α_eq within 10⁻⁹.

## Two transient hydrodynamic pilots

Use `g53` for γ = 5/3 and `g2` for γ = 2. Each uses 32² cells in an
8 × 8 square, β = 20, ν = 0.001, thermal conductivity 0.06 and zero
magnetic field, resistivity, W, residual potential and cleaning scalar.
Use the existing disc regularization. The transport scales follow
[§2.4.3](https://arxiv.org/pdf/1605.01873#page=4) with unit nominal
height. These are project transients with cooling active from t = 0.
The paper delayed cooling until turbulence had developed.

With f = cos[2π(y − 2x)/8] and s = sin[2π(x + y)/8], initialize

    Σ = 1 + 0.04 f + 0.02 s,     P = Σ/γ
    uₓ = 0.05 f + 0.03 s,       uᵧ = −0.04 f + 0.025 s,     u_z = 0.

Use 128 steps of 1/64. Save the initial state diagnostics and every
fourth step. Report windows [0,1], [1,2] and [0,2]. Require all 33 samples
finite and complete at their exact epochs, positive density and
pressure, mean density within 10⁻¹⁰ of one and exact zero magnetic
energy, Maxwell stress, mean field and both divergences. Require the
maximum absolute integrated budget and net gravity impulse divided
by area each below 10⁻¹⁰, absolute gravity work residual per area below
10⁻⁵, positive cooling, |C_law/C − 1| < 0.001 and |residual|/C < 0.1
in every window. These are engineering limits. Report the departure
from α_eq without a saturation verdict. There is no fragmentation gate.

## Execution

Build once on Linux with the locked workspace, LTO disabled and 16
codegen units. Record the revision and toolchain. Verify the SHA-256
of each exported executable on REANA before using it. Build commands

    cargo test --offline --locked --release -p mhd-vector-pot --test sheet_stress --no-run
    cargo build --offline --locked --release -p mhd-vector-pot --example sheet-stress

Run the three named tests as separate simultaneous REANA workflows
with `--exact --nocapture`, one CPU, one Rayon thread, 2 GiB and 10
minutes each. Archive stdout as `NAME.txt`, including failures. Require
a passing [21-case linear comparison](../sheet-instability/RESULTS.md),
[explicit transport controls](../sheet-transport/RESULTS.md) and all
three diagnostic tests before submitting the pilots. Run the two
released arguments separately and concurrently with one CPU, one
Rayon thread, 2 GiB and 15 minutes each. Retain `g53.txt`, `g2.txt`,
all job receipts, binary digests and raw logs.
