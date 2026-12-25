# Gas and dark matter in an expanding box, on a moving mesh

Written on 24 December 2026, before the first run. A limit is not changed after
its result is known. If a test fails, the failure stays in the record.

## What is solved

`galaxy_sim::cosmic` moves gas on a Voronoi mesh that follows the flow, together
with dark matter particles, in a periodic cube. Positions x are comoving, the
velocity is u = a² dx/dt and the clock is ds = dt / a². For γ = 5/3 the gas then
obeys the equations of a static box (Martel & Shapiro 1998, MNRAS 297, 467).
Gravity is that of the TreePM solver, with the same softening for both kinds of
matter. There is no cooling, star formation or magnetic field in this stage.
Cells are neither split nor merged.

## Stage 1: known solutions

All in an Einstein–de Sitter universe with gas and dark matter. The gas has 16%
of the mass. Program: `crates/galaxy-sim/tests/cosmic.rs`.

| Test | Setup | Limit |
|---|---|---|
| Uniform gas | 12³ irregular cells, a = 0.1 to 0.2 | thermal energy changes by at most 1e-3 |
| Sound and gravity | One plane wave of 1% in the gas and dark matter, 16³ cells, a = 0.1 to 0.2. The speed of sound is that at which the wave of the gas alone would neither grow nor oscillate at the start | density amplitudes of gas and dark matter within 2% of the solution of the linear equations |
| Zel'dovich wave | Collapse at a = 1, 32³ cells, a = 0.1 to 0.5, cold gas | mean error of the velocity at most 1% of its peak for dark matter and 2% for gas; mean error of the gas density at most 3% |
| Heat in cold flow | The same run | total thermal energy within 10% of that of adiabatic gas |
| Collapse | The same wave to a = 1.5 | energy equation closed to 2% of the kinetic energy; total momentum at most 1e-6 of the sum of its sizes |

The energy equation says that thermal plus kinetic energy plus the integral of
a dW stays constant. W is the potential energy of the comoving box.

## Stage 2: 32³ and 64³ boxes

The box has 50 Mpc/h and starts at z = 63 from the initial state of the 128³
dark matter box. Groups of 2³ or 4³ neighbouring particles are joined. Each
particle is then divided into a gas cell and a dark matter particle with
Ωb = 0.0482 of Ωm = 0.308. They are half a mean spacing apart along each axis,
and their centre of mass stays in place. The gas starts with the temperature that it has
after cooling with the expansion since z = 137: 2.73 K × 138 at z = 137, falling as (1 + z)².
Each box also runs with dark matter alone, with the same settings.

Required at z = 0:

- energy equation closed to 2% of the kinetic energy;
- total momentum at most 1e-6 of the sum of its sizes, and the mass of the gas
  constant to 1e-10;
- power of all matter within 2% of that of the run with dark matter alone, for
  wavenumbers below a quarter of the Nyquist wavenumber of the particles;
- power of the gas within 5% of that of the dark matter for the largest
  waves, k < 0.4 h/Mpc.

Reported without a limit: temperatures, the density profile and gas fraction of the largest halos,
the range of the cell masses, and the difference between 32³ and 64³.

## Stage 3: 128³ box

The same with all particles. It starts only after stages 1 and 2 have passed.
