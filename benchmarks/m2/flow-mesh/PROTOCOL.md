# A strong wave on a mesh that follows the gas

`openmhd-flow-mesh-wave-v1`, registered 23 December 2026 before any run beyond
the smoke test below. It addresses the open M2 item "Establish convergence over
repeated nonlinear changes on larger irregular meshes and full-period coupled
waves". So far, mesh motion that depends on the state has been tested only on
a uniform slab of 27 cells.

## Problem

A circularly polarized Alfvén wave with uniform density and pressure solves
the ideal MHD equations exactly at any amplitude. Code units, μ₀ = 1, γ = 5/3,
periodic unit cube:

| Quantity | Value |
| --- | --- |
| Wave vector | (1, 1, 1), so one wavelength and one period T are 1/√3 |
| Density, pressure | 1, 0.1 |
| Guide field | 1 along the wave vector |
| Transverse field and velocity | 0.5 |
| `strong` | gas at rest on average, the wave travels |
| `strong-standing` | the same wave with gas streaming at speed 1, so the field pattern stands still |

The registered C02 waves have amplitude 0.1 and wave vector (1, 2, 3). Here
32³ cells give one wavelength 18.5 cells, close to the 17.1 cells of C02 at
64³. The magnetic pressure of the transverse field exceeds the gas pressure.

## Mesh

Displaced sites as in C02. Every macro interval takes new site velocities from
the computed state: `MeshMotionLaw3::CentroidRegularized` at the middle of
the interval, from a half step that is then discarded. The sites move on
straight lines through the interval. There are 8N intervals of 4 uniform
steps per period, T/(32N) each. The half step must satisfy the CFL limit, which
is why the intervals are shorter than in C02.

    moving-wave-ladder WAVE N jitter flow lattice 8N 2 8N THREADS CHECKPOINT

`fixed` sites with the same steps are run as a control without limits: 4N
intervals of 8 steps, since that motion takes no level below 3.

## Limits

Both waves at 8³, 16³ and 32³ over one full period, one executable.

| Check | Limit |
| --- | --- |
| Order of the magnetic and of the velocity error, least-squares slope over the three meshes | ≥ 1.8 each |
| Magnetic and velocity error at 32³, volume-weighted L1 over 0.5 | ≤ 2% each |
| Density and pressure error | falls at both refinements |
| Divergence against the exact field, [paired limits](../paired-divergence/PROTOCOL.md) with amplitude 0.5 and length 1/(2π√3) | same limits on 8³, 16³ and 32³ |
| Gas budgets, volume defect, solver residual, mean field | ≤ 1e-10, 1e-12, 1e-9, 1e-10 |
| Density and pressure | positive |
| Faces born over the period | at least one per cell on every mesh |

**Steps.** At 16³ halve the macro interval (16N intervals). The magnetic error
at the end may change by at most 10%.

**Contacts.** Uniform steps do not see a face that lives inside one step.
Compare them with a run that locates every contact and samples every face
(`flow-certified`, level 3): four intervals at 8³ and one at 16³, both waves.
The largest component difference in density, velocity, pressure and magnetic
field must be ≤ 1e-4, the clock limit of the C02 matrix.

A case that stops counts as failed. A failed limit stays failed.

## What a pass would not show

Contacts are located only on these short windows. The motion law is evaluated
once per interval. Passing does not close C02, whose 64³ waves are separate, and
the owner decides whether the roadmap item closes.

## Smoke test before registration

On 512 cells the first four intervals ran with 73–94 births each. The steps of
C02, T/(16N), were rejected by the CFL check, which set the steps above. For
one interval of T/64 a certified run (4,157 contacts, 434 steps) had a magnetic
error of 0.961%, as did 4 uniform steps. No limit was chosen from these numbers.
