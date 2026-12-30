# Which part of the curl changes on prescribed gas motion?

Registered 30 December 2026 UTC at `3d43747f9` before this experiment.
Follow the [frozen replay protocol](../frozen/PROTOCOL.md) with its
binary64 units, γ = 5/3, μ₀ = 1, moving periodic Voronoi mesh, jittered
sites, two-ring quadratic potential fit and 0.30 Courant factor. Keep
the existing trajectories, defaults, tolerances and failed results.
The experiment is confined to the carried-field model and test code.

## Frozen gas motion

Repeat the **full** opening impulse branch of all five [prior cases](../frozen/README.md)
at the same two checkpoints. This includes heat at N = 96 and 192,
force alone and the wider box at N = 192 and the 12³ smooth sheet.
The tracer uses the same slot and offset, with one difference. Add
dt/2 times the opening stretching rate W₀ to the specific tracer
before the gas predictor and its face fluxes. Add dt W₁/2 to its
transported value afterwards. W = B · ∇v_z / (0.8ρ), sampled just
after the first impulse and just before the second as in the
[previous study](../frozen/PROTOCOL.md). Use this transported source
as the primary comparison. Keep the prior comparator, which added
both endpoint rates after transport. Record the signed and mean
absolute differences between the two and their residuals against
F₁ = Bz₁/(0.8ρ₁). Check conservation of the seeded tracer across
the transport itself and account for both source contributions.

Keep the identical beginning cell indices and volume weights for
the substep. Derive all variants from these same two gas states.
No variant supplies the next checkpoint. Alternative fits and gauges
are algebraic evaluations on saved gas motion, with no new gas
evolution. The whole ordinary outer step must reproduce the archived
restart hashes. Require matching beginning times, dt, cohorts, F₀,
F₁ and endpoint stretching rates against the previous records within
10⁻¹². Keep all positivity, no-fallback and 10⁻¹⁰ conservation checks
from the frozen replay, including the heated energy budget. Keep
both divergence measures and record the force-only energy drift.

## Four curls and two orderings

Let Bᵢⱼ denote the z component of the fitted curl on mesh i with
potential samples j, keeping cell labels fixed (0 old, 1 new). Crossed
states are diagnostic arrays, not physical solutions. With uᵢ = 1/(0.8ρᵢ)
and a = (u₀ + u₁)/2, write the per-cell changes in F as

- P₀ = a(B₀₁ − B₀₀), P₁ = a(B₁₁ − B₁₀) for the change in potential
  samples at fixed old or new geometry.
- M₀ = a(B₁₀ − B₀₀), M₁ = a(B₁₁ − B₀₁) for the change in fit
  geometry at fixed old or new samples.
- D = (u₁ − u₀)(B₀₀ + B₁₁)/2 for density.

Close both orderings ΔF = P₀ + M₁ + D = M₀ + P₁ + D in every cell.
Use P = (P₀ + P₁)/2 and M = (M₀ + M₁)/2 as the symmetric split.
Record J = P₁ − P₀ = M₁ − M₀. Also compare P, M + D and the
source-corrected tracer change T against ΔF by signed means, mean
absolute cell values and RMS. For ΔF − T report the signed projections
of P, M, D and −T on the residual, normalized by its mean square where
nonzero. They sum to one but need not be positive. These are descriptive
identities, not a division of physical error between mechanisms.

Repeat the four evaluations after adding a constant (0.375, −0.125, 0.25)
to both sets of samples. Separately add G = (0, 0.125 cos(2πy/Ly), 0)
at the corresponding cell centres, the gradient of a periodic scalar.
Measure leakage in F at both endpoints, in ΔF and in P and M. Also
apply the actual potential update to A₀ + G₀ on the **same gas motion**
and compare its new fitted F with that for A₁ + G₁. The difference
includes the numerical treatment of gauge. Do not assume a fitted
curl of a sampled gradient vanishes, or impose a pass limit on it.

Require maximum absolute cell discrepancies ≤ 10⁻¹⁰ for the two
orderings, the interaction identity, the symmetric budget and the
tracer residual budget. Require constant-offset changes ≤ 10⁻⁹ in
F and the potential and mesh terms. Preserve any failure. No new
acceptance threshold on the measured effects.

## Prescribed smooth compression

Use periodic jittered 8³ and 16³ unit boxes at two analytic endpoints
t = 0 and t = 0.02. Move sites by x = X + 0.2t sin(2πX), keeping y
and z fixed. At actual cell centroids invert the same map for X and
use Jx = 1 + 0.4πt cos(2πX), ρ = 1/Jx, vₓ = 0.2 sin(2πX),
p = ρ^γ and v_y = v_z = 0. The potential Ay = 0.8 sin(2πX)/(2π)
gives Bz = 0.8 cos(2πX)/Jx and exact material tracer F = cos(2πX).
Stretching is zero. This kinematic control imposes gas states and
uses the actual potential update. It does not solve the Euler equations.

Check inverse and positive Jacobian, and compare the numerical endpoint
with the field refitted from exact new potential samples and with
the analytic field. Close the signed per-cell split into transported
sample error and exact-sample refit error within 10⁻¹⁰. Compare the
two resolutions without estimating an order. Use full starting volume
weights and include both gauge probes.

## Execution

First run independent REANA controls of the shock jump, original sheet
energy, the adjacent-checkpoint passive replay and a stationary analytic
control for the crossed fits and gauges. After they pass submit all
seven profiles concurrently, one workflow each on the same verified
executable. Use one process, four requested CPUs, four Rayon workers,
4 GiB, one test thread and serial BLAS/OpenMP per workflow. Retain the
receipts and samples. No long validation while the earlier gates fail.
