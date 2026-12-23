# Splitting and merging cells in a nonlinear gravitational wave

`openmhd-jeans-refinement-v1`, registered 23 December 2026 before any 32³ run.
All results at 8³ and 16³ were seen before (see the last section). It addresses
the open M4 item "Qualify sustained nonlinear refinement and coarsening under
self-gravity". Earlier tests of that item had no exact solution to compare with.

## Problem

The [gravitational wave](../jeans-wave/PROTOCOL.md) with a gas contrast of 0.09
instead of 1e-4. Until t = 0.3 the largest gas density grows to 1.44 and that
of the particles to 3.6. The wave is no longer a sine. The reference
is a one-dimensional calculation in the Lagrangian coordinate, with 144 labels
per wavelength for gas and particles and steps of 1e-3
([code](../../../crates/cosmology/examples/jeans_wave/plane.rs)).
A unit test checks the linear growth rate and convergence at large contrast.

`magnetic`: half of the squared wave speed comes from a field across the wave.
`gas`: no field.

## Method

- Sites: N³ lattice points displaced by at most 0.15 widths. In `through` they
  stay almost at rest while the wave streams across them, so cells must split
  ahead of the crest and merge behind it. In `flow` the sites follow the gas.
- A cell splits if its volume times density^1.5 exceeds 1.2 mean cell volumes,
  and merges below 0.6. This bounds the cells per Jeans length at fixed sound
  speed. Up to four rebuilds in every interval. Edited regions never touch.
- An edit moves mass, momentum and energy between cells with a linear profile
  and the vector potential with a quadratic fit.
- `kept` uses the same cells without edits, as a control.
- Force, particles and intervals as in the linear wave: mesh of 2N nodes per
  axis, (2N)³ particles, 4N intervals. Each interval has four gas steps.

      jeans-refinement gas|magnetic N through|flow kept|adaptive 4N 2 THREADS

## Limits

`magnetic through`, `gas through` and `magnetic flow`, adaptive, at 8³, 16³ and
32³, with a `kept` run at 32³ for each.

| Check | Limit |
| --- | --- |
| Gas density, velocity and pressure, magnetic field, particle displacement and velocity: L1 difference from the reference over the L1 size of its wave | order ≥ 1.8 (least-squares slope) and ≤ 2% at 32³, each |
| Change of the total energy over the change of the potential energy, at the end, edits included | order ≥ 1.8 and ≤ 2% at 32³ |
| Each error above except energy, over that of the `kept` run at 32³ | ≤ 1.25 |
| `through`: edits are sustained | splits in every quarter of the run, merges in the second half, splits and merges together ≥ 20% of N³ |
| Total momentum and mass over the mass, and volume defect | ≤ 1e-12 |
| Solver residual | ≤ 1e-9 |
| Density and pressure, edits included | positive |

**Steps.** `magnetic through` at 16³ with 8N intervals: each error above changes
by at most 10%.

`summary.py` applies these limits. A failed limit stays failed.

## What a pass would not show

- Collapse, strong contrasts, shocks, expansion and short-range tree forces are
  not tested.
- Mesh and edits are shared by threads of one process. The second half of the
  roadmap item, distributed owner updates under refinement, stays open.
- A pass does not show that refinement is *better* here. The wave is smooth, and
  the limit only asks that edits do little harm.

## Trials before registration

Revision `c4d86e36`. The limits on errors, budgets and steps are those of the
linear wave. The rules on edits were chosen after the 8³ trials.

| Wave | Sites | Mesh | N | Intervals | Density | Velocity | Pressure | Field | Displacement | Particle velocity | Energy | Splits | Merges |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| gas | through | adaptive | 8 | 32 | 29.247% | 24.982% | 29.939% | | 5.990% | 13.796% | 6.178% | 106 | 31 |
| gas | through | adaptive | 16 | 64 | 7.074% | 6.546% | 7.438% | | 1.608% | 3.879% | 0.849% | 1079 | 378 |
| magnetic | flow | adaptive | 8 | 32 | 22.077% | 22.040% | 23.275% | 19.867% | 5.723% | 13.085% | 4.197% | 42 | 8 |
| magnetic | flow | adaptive | 16 | 64 | 5.357% | 5.711% | 5.716% | 4.823% | 1.554% | 3.725% | 0.498% | 385 | 4 |
| magnetic | through | adaptive | 16 | 64 | 7.068% | 6.601% | 7.538% | 6.138% | 1.606% | 3.873% | 0.830% | 1071 | 367 |
| magnetic | through | adaptive | 16 | 128 | 7.070% | 6.600% | 7.545% | 6.140% | 1.604% | 3.873% | 0.829% | 1134 | 427 |
| magnetic | through | kept | 16 | 64 | 7.039% | 6.680% | 7.327% | 6.072% | 1.626% | 3.929% | 0.865% | 0 | 0 |

`magnetic through` at 8³ ran on a workstation: density 29.3%, velocity 25.8%,
pressure 30.7%. It is repeated on the cluster with the 32³ runs.

These trials already pass the steps check, and at order 2 the pressure of
`through` would reach 1.9% at 32³, close to the limit of 2%. Only the 32³ runs
can decide the orders, sizes and ratios.
