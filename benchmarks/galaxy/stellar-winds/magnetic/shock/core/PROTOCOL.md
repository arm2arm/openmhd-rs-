# Does motion at shock formation set the error near the centre?

Registered at `c0a6a951f` before new measurements. The [guarded
comparison](../precision/README.md) measured a 1.30% mean absolute
core error in F = Bz/(0.8ρ) at N = 192 with three different returns.
The nearly correct magnetic field and the larger density and entropy
errors suggest a defect near the stagnation plane. Test whether a
short change of the mesh motion reduces it. Also measure the direct
effect of potential damping on the same gas motion.

## Coupled cases

Repeat the [rotating return](../precision/PROTOCOL.md) at N = 96, 144,
192. Keep all physical parameters, site ordering, timestep policy,
damping, heating, stability guard, units, shock jump and endpoint
t = 0.6 unchanged. At each N compare these independent jobs.

| Name | Before switch | After switch | Initial jitter per coordinate |
|---|---|---|---|
| flow | flow | flow | ±0.20 h |
| fixed | fixed | fixed | ±0.20 h |
| hold | fixed | flow | ±0.20 h |
| park | flow | fixed | ±0.20 h |
| quiet | flow | flow | ±0.02 h |

Flow is the original centroid-steered motion. Fixed means stationary
sites with the same gas solver and field update. For hold and park
switch at the first accepted outer endpoint at or after 2 h / s
for h = 6/N and exact shock speed s. No shortened steps. Check that
the paired continuations have identical gas and field bytes at the
switch before changing the motion flag. Quiet scales the same
deterministic site offsets by one tenth throughout the box.

Use the previous sample times, windows, means, mass, momentum, energy,
fit and independent divergence checks. Require the previous flow
measurements to reproduce within 10⁻¹⁰ in normalized errors. A guard
stop or failed check must remain visible and cannot be an improvement.
For an actionable reduction require smaller final volume-weighted
mean absolute core F error at each N and at least 20% relative
reduction at N = 192. Also require no increase over 0.1 percentage
point in the N = 192 core entropy-proxy MAE or in primary pressure
and Bz MAE, and no increase in core F RMS at that N. Report failures
of these decision rules. This is a diagnostic screen, with no change
to the existing limits. Compare the core and its complement in the
primary window. At the endpoint also measure the fraction of total
core absolute F error inside one nominal spacing of the centre,
the volume fraction there and the covariance of F with density.

## Frozen diagnostic

At the first accepted outer endpoints at or after 0.125 and 0.30,
probe only the first gas substep of an independent restart copy. Keep
the opening impulse, gas trajectories and refits identical. Follow
cell labels in the original core, weighted by initial volume. Require
the entire outer step to match the unobserved one byte for byte,
including the field restart. Test a damped restart separately first.

Transport two tracers seeded with F. Offset them to stay positive.
Leave one passive in the unused entropy slot with the entropy
switch off. Give the other a half source before reconstruction and
a half source after transport for B · ∇v_z / (0.8ρ) using the existing
[velocity gradients](../split/README.md). Require both mass budgets
with sources to close within 10⁻¹⁰ of the total mass. Measure K = p/ρ^γ
before and after transport and after the closing force and heat.

On the exact same gas motion replay the potential with and without
the explicit damping increment. The full replay must match the
ordinary potential exactly. Keep the missing-increment result out
of the next step. For each cell with old and transported mass m,
volume V, inverse density u = V/m, old field b₀, no-increment field
b* and actual b₁, use arithmetic bars at the two endpoints (b₀ and
b* for the field) and report the exact identity

    0.8 ΔF = ū (b* − b₀) + b̄ V̄ Δ(1/m) + b̄ mean(1/m) ΔV + u₁ (b₁ − b*).

Compare the fitted curl change, mass exchange, volume change and
damping terms to the tracer changes and the actual change of |F − 1|.
Require residual ≤ 10⁻¹⁰ per cell. Separate magnitude from cancellation.
These single-step comparisons cannot bound accumulated damping or the
effect of changing the forces. None of the tracers, altered potential
samples or diagnostic timesteps may affect the coupled solution.

## Execution

Run the exact jump, rotating pressure balance, energy, production
guard and a damped tracer restart control on one release executable.
After they pass, start all fifteen cases concurrently on REANA, one
workflow each. Use four CPUs, four Rayon threads, one test and BLAS
thread and 4 GiB per job. Archive receipts including any stop.
Keep the previous failures and production defaults.
