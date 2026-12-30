# Does excess entropy originate in the gas update?

Registered on `12b928316` before this experiment. In the [previous
collision](../crossing/README.md), the nearest cells exceeded the
downstream entropy before the analytic front reached them. Separate
entropy carried in by mass fluxes from the residual of the gas update,
then test whether this happens in the absence of the carried field.

## Matched short runs

Use the [same initial data](../crossing/PROTOCOL.md), at N = 96 only,
h = 6/N, binary64, γ = 5/3, μ₀ = 1, incoming density and speed 1,
pressure 0.6. Use the same three new tile seeds (104729, 130363,
155921) and both offsets (original ±0.20 h and quiet ±0.02 h).
Retain ordinary sharing, damping and the production stability watch
in all six rotating-return Bz = 0.8 runs. In six paired controls
remove the field, its force, damping and heat entirely. Preserve
identical gas input bytes. Keep the original adaptive steps,
including the original final target 0.6, but stop at the first
outer step ending at or after 2 h / s. Use the appropriate exact
perpendicular jump for each incoming field, with shock speed s.

Track the first four original column pairs (nominal |x|/h = 0.5,
1.5, 2.5, 3.5) on both sides by immutable gas ID. Compare the first
accepted gas endpoint with s t ≥ 2 h for all four pairs, and the
immediately preceding and following states at first analytic crossing
(|x| ≤ s t) for the first two pairs. Report missing crossings.
Use equal ID weights and one value per tile. Preserve actual
times. These volumes exchange mass and need not reach identical
states at their crossing.

## Specific and extensive entropy budgets

Use L = ln(K/0.6), K = p/ρ^γ. At each gas substep after the opening
impulse, seed an independent copy of the gas with two conservative
passive tracers m (L + 2). Use the native limited reconstruction
for one tracer. Give the other zero tracer slopes to test how the
answer depends on donor reconstruction. In each replay preserve
the same physical gradients, actual moving faces, mesh volume
corrections, two stages and timestep. Disable the entropy switch
as in the original problem. Discard the copy after reading. Compare
every evolved gas state and site after removing both tracers to the
ordinary transport exactly. Require positive tracer concentrations,
positive physical states and no floor addition.

For old and new mass m and m', define L₀ just before gas transport,
Lₐ the passive concentration after transport minus its offset, Lg
the physical value just after gas transport and H the signed change
due to magnetic heat. Measure

    A = Lₐ − L₀                  specific change from advection
    G = Lg − Lₐ                  gas residual
    J = m' Lₐ − m L₀             net entropy carried through faces
    m' Lg − m L₀ = J + m' G.

Accumulate both A and G and keep all other changes (kicks, gravity
settlement, any changes between substeps) separate. Require the total
per-label L change to close to 10⁻¹⁰. Require |Σ J| and the residual
of the summed extensive identity per total mass ≤10⁻¹⁰ for each
reconstruction in every periodic step. G can include dissipation,
mixing and truncation error and depends on the specified transport
convention. This decomposition cannot identify a unique source
of thermodynamic entropy production.

## Decisions and prerequisites

For each field and offset, call the excess present at a given event
only if mean nearest-pair L exceeds the corresponding exact jump
L* by at least 0.01 at every tile. Call the gas residual sufficient
in magnitude only if cumulative mean G alone exceeds L* by at
least 0.01 at all three tiles for **both** reconstructions. Report
all misses, including the sign of advection, the spread between
reconstructions, heat and the neighbouring columns. These are
diagnostic flags. No change to prior limits or defaults.

First check shock-frame conservation for both jumps, pressure balance,
energy, production watch, and byte-identical observed and unobserved
outer steps for the two branches. After those controls pass, submit
12 independent REANA profiles concurrently, one workflow each,
4 CPUs and 4 GiB, four Rayon workers and one BLAS and test thread.
Require each magnetized profile to reproduce its [archived](../crossing/rows/profiles)
gas and field restarts at the switch exactly. Verify matched K and
heat on the first two pairs at the three events to 10⁻¹⁰. Require
whole-box mass, momentum and energy to the previous 10⁻¹⁰ limit.
Keep both independent magnetic divergence diagnostics, any guard
stop and historical failures. No long runs.
