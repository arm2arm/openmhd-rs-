# Gravitational instability of gas and particles on moving cells

`openmhd-jeans-wave-v1`, registered 23 December 2026 before any run beyond the
8³ trials below. It addresses the open M4 item "Qualify self-gravity for
combined gas and particles on moving meshes, including work and potential
energy". Earlier tests of that item used at most 8³ gas cells and had no exact
solution to converge to.

## Problem

Gas and cold particles of mean density 1 each in a periodic unit box, G = 1,
γ = 5/3, μ₀ = 1, without expansion. Both carry a wave along (1, 1, 1) with
wavelength 1/√3 and wavenumber k. With contrasts x of the gas and y of the
particles, linear theory gives

    x'' = (4πG − k²c²) x + 4πG y,    y'' = 4πG (x + y).

c² = 0.2 is the squared speed of the compressive wave. In the case `gas` it is
the sound speed. In the case `magnetic` a uniform field across the wave vector
supplies half of it. The run starts on the growing eigenvector, rate 4.2416 and
y/x = 2.3166, with x = 1e-4. Until t = 0.3 the wave grows 3.57 times and
nonlinear terms stay below 0.1% of it.

Gas and particles stream together at (1, 1/2, −1/4) through the force grid. In
the exact solution this changes nothing.

## Method

- Gas cells: N³ lattice points displaced by at most 0.15 widths.
- `flow`: new site velocities in every interval from the flow at its middle.
  `shear`: the stream plus 0.05 sin(2πx) on the next axis. `fixed`: sites at
  rest, a control without limits.
- Force: particle mesh with 2N nodes per axis, exact volume weights for the gas
  and cloud-in-cell weights for the particles. (2N)³ particles.
- 4N intervals. Each one kicks gas and particles, moves the particles, takes
  two gas steps, computes the new force and kicks again.

      jeans-wave gas|magnetic N fixed|flow|shear 4N THREADS

## Limits

`gas` and `magnetic`, `flow` and `shear`, at 8³, 16³ and 32³.

| Check | Limit |
| --- | --- |
| Gas density, velocity and pressure, magnetic field, particle displacement and velocity: L1 difference from linear theory over the present amplitude | order ≥ 1.8 (least-squares slope) and ≤ 2% at 32³, each |
| Change of the total energy (gas, particles and potential) over the change of the potential energy, at the end | order ≥ 1.8 and ≤ 2% at 32³ |
| Total momentum and mass over the mass | ≤ 1e-12 |
| Volume defect and solver residual | ≤ 1e-12 and 1e-9 |
| Density and pressure | positive |

**Steps.** `magnetic flow` at 16³ with 8N intervals: each error above changes by
at most 10%.

A failed limit stays failed.

## What a pass would not show

Collapse, strong contrasts, expansion, refinement and short-range tree forces
are not tested. The wave is linear and force and gas share one clock.

## Trials before registration

At 8³ over the full time. With as many particles as gas cells the potential
energy of the undisturbed lattice changed with its offset from the finer force
grid, 1e5 times more than the wave. This set the particle number. The CFL
check rejected 2N intervals of four steps. The final setup at 8³ had wave
errors of 3–13% and an energy defect of 3–5% for the moving meshes. The limits are those of the C02 waves
and were not chosen from these numbers.
