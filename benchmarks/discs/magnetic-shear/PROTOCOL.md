# Radial boundaries for an ideal magnetic shearing box

Registered 26 December 2026 before running the first magnetic shear case. This is a test of the horizontal
boundary, the rotating frame and the magnetic update on a prescribed moving
lattice. It does not test stratification, gravity, dust, explicit diffusion,
a wind or turbulent saturation. Keep the results of every failed comparison.
No evolution may be used to adjust the bounds below.

## Physical reference

Use the [Gressel & Ziegler boundary map](https://arxiv.org/pdf/astro-ph/0701903)
(Eqs. 20–24, 27–28). The background velocity is U = −S x along y, S = qΩ,
with x measured from the box centre. A copy one box to the right moves
by −S Lx t in y and has a velocity offset w = −S Lx. For a state or flux
(ρ, m, E) the y momentum changes by wρ and energy by w m_y + w²ρ/2.
The electric field also changes frame. A radial mean field produces
d⟨B_y⟩/dt = −S⟨B_x⟩. The y and z boundaries are periodic.

Use periodic residual A in a [shearing-advective gauge](https://arxiv.org/pdf/1006.3549)
with an added periodic cleaning potential. The auxiliary velocity is the
prescribed affine background. These are engineering choices for OpenMHD-RS.
The NIRVANA paper transports magnetic fluxes with constrained transport.

In all runs take a unit box, Ω = 1, q = 3/2, γ = 5/3, permeability
one, gas density 1 and pressure 0.1 unless specified. Use binary64,
synchronized steps, zero initial cleaning scalar, zero residual A and zero
velocity relative to the background unless stated. No random perturbations,
floors, cooling, gravity or viscosity. The lattice follows U. All analytic
comparisons use values at cell centres. Let Y = y + S t x, k = 2π.

## Tests and limits

Evolve to t = 1 through one complete realignment and another half turn.
Use 12 N equal steps, including every Runge–Kutta stage in validity checks.
Run the planar problems with N × N × 1 cells at N = 16, 32, 64. Use
N³ at N = 8, 16, 32 for the last problem. Normalize the mean absolute
error of each wave by its input amplitude. Use the end time, with no phase
fit. Fit the log slope over the three sizes with equal weight. On these
geometric ladders the order equals log₂(error_coarse/error_fine)/2.
Report the middle resolution too. For a wave require decreasing error,
order ≥ 1.7 and the finest error ≤ 2% in the plane or ≤ 5% in 3D.

| Control | Initial condition and reference | Quantity to check |
| --- | --- | --- |
| Winding | Mean B = (0.125, 0.25, 0.05), gas at rest relative to the shear | Max error in pressure, density, velocity or field ≤ 1e−11. Integrated seam work equals the change of mean magnetic energy to 1e−11. |
| Epicycle | Initial radial speed V = 0.2, B = (0, 0.25, 0) | u = (V cos t, −V sin t/2, 0), peculiar velocity error ≤ 1e−6 at the finest resolution. |
| Entropy wave | Same epicycle, B = 0, density 1 + 0.1 cos(kY) initially | Density against 1 + 0.1 cos(k[Y − V(S t sin t + 2(cos t − 1))]). This transports gas across the radial edge. |
| Alfvén wave | B_y = 0.25, A_x = −ε sin(kY)/k and u_z = ε cos(kY), ε = 1e−5 | B_z and u_z against ε cos(k[Y + 0.25t]). The magnetic pressure perturbation is second order in ε. |
| 3D winding wave | A_z = ε sin(k[Y + z])/k, ε = 1e−5, no mean field | B_x and B_y against ε cos(k[Y + z]) times (1, −S t). The Lorentz force is second order in ε. |

At each stored step check positive density and pressure. At the endpoint
require each integrated mass, momentum and energy residual including
Coriolis, tidal and mapped face terms ≤ 1e−10 in code units. The measured
volume mean B must agree with the imposed, wound mean to 1e−11. Record
two independent divergence diagnostics, the trace using the same centred
derivatives as the curl and the net outward arithmetic-face flux per
cell volume. Use the maximum absolute value over cells multiplied by 1/N.
The first must remain ≤ 1e−11. For the 3D wave, the second divided by ε
must be below 0.05 on the finest grid and decrease with refinement. A small
first value alone does not qualify the second operator.

Exercise the integer and fractional seam, reverse mapping, a constant
potential offset, a nonzero cleaning scalar, pure vertical boost, zero shear,
an invalid step and checkpoint recovery separately. The same calculation
must give identical state words after changing the worker and process
layout, including a restart across an alignment. Record the source, compiler,
time, worker count, output and verdicts. A stopped or incomplete ladder
has no pass. This registration makes no statement about a different mesh.
