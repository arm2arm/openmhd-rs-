# A magnetic pattern crossing the radial boundary

Registered 26 December 2026 after the first local [five controls](PROTOCOL.md)
and before the first run with this initial condition. This supplements those
tests. It keeps their solver, time steps, wave error limits and conservation
limits. Retain any failure independently of the five original verdicts.

Use the planar epicycle from the protocol with V = 0.2. Replace the mean
field by zero and initialise A_x = −b sin(2πy)/(2π), b = 0.1. Set the
gas pressure to 0.1 − b² cos²(2πy)/2. The exact total pressure is uniform.
The magnetic tension vanishes because the field points along z and the
solution is independent of z. Density stays one. The laboratory velocity
is (V cos t, −1.5x − V sin t/2, 0). The vertical field is transported as a
scalar. Integrating the velocity of the label Y = y + 1.5tx gives

    Bz = b cos(2π [Y − V(1.5t sin t + 2(cos t − 1))]).

At t = 1 the material has moved V sin(1) ≈ 0.1683 in x. More than ten
columns of fluid on the finest grid have crossed the radial boundary,
where the two images are half a wavelength apart modulo a period.
Initialise the analytic point values without correcting the amplitude
of the discrete curl. Count the resulting initial truncation error.

At N = 16, 32, 64 use 12 N steps to t = 1. Require strictly decreasing
mean absolute Bz error divided by b, order ≥ 1.7 over all three grids
and finest error ≤ 0.02. On each grid require positive pressure and
density at all accepted stages, maximum absolute endpoint budget
residual ≤ 1e−10, maximum mean field error ≤ 1e−11 and maximum centred
divergence divided by N ≤ 1e−11. Report the independent arithmetic
face flux divergence divided by N as well. The z-invariant solution
has no in-plane field, so this last diagnostic is a null control.
