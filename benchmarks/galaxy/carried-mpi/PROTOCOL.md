# Controlled galaxy comparison for #561

This is the second driver in [#561](https://github.com/arm2arm/openmhd-rs-/issues/561).
Apply the [periodic rules](../../cosmology/gas-box/magnetic/divided/PROTOCOL.md)
to the same [measured magnetic exchange](../../cosmology/gas-box/magnetic/divided/README.md)
inside `System`. Pin the existing one-process reference at `54ce09814`.
Retain its original forced and damped update and the strict field guard.
The opt-in flow may repartition only inside the gas interval. Report the
global states retained at its boundaries and during rollback.

## Conditions fixed before execution

Use the native isolated gravity constant, binary64 and γ = 5/3. Positions
are in kpc, velocities in km/s, mass in 10¹⁰ solar masses, and time in
kpc / (km/s). Take 16³ gas cells in a reflecting 16 kpc cube with the
original Flow motion. Start with cell-centred unit lattice sites with a
deterministic sinusoidal perturbation of at most 0.05 kpc per coordinate.
At each centroid use offsets (x,y,z) from the midpoint, R² = x² + y²,
r² = R² + z². Set ρ = 1e-5 + 0.001 exp(−R²/9 − z²/2.25), P = 100ρ
and velocity 55 (−y,x,0) exp(−r²/25) / √(1+R²). Put 64 initially
stationary dark particles of equal mass 0.03 on the cell-centred 4³
lattice. Use softening 0.3 kpc, opening 0.3, CFL 0.3, fall parameter
0.02 and at most two gas steps per gravitational interval. End at
0.0002 in two shared steps. No sinks, stellar sources, feedback,
radiation, wind, refinement, coarsening or external forcing.

Compare zero potential with A = (0,0,1e-4 max(1−r²/9,0)⁴) in the native
magnetic units, mean zero. The first sort must change ownership with
multiple ranks. Compare the original `System::step` on one process to
the new opt-in step on one, two and three processes with 1,024, 1,024
and 2,048 owned cells on three. For nonzero A, also resume on three
from two and two from three between steps. Bind the existing companion
to the native restart file. Reject corrupt and stale companions,
different rank input, a duplicate ID and unsupported source or mesh
changes. Deliberately trip the strong-field limit and require bitwise
rollback including the step number, gravitational state and the
magnetic accounts. Leave the multi-process rejection of the old entry
point intact.

## Decision and evidence

Use the same comparison limit of 1e-11 relative to max(1, |reference|)
for all gas, particle and field rows, total mass, momentum, energy,
magnetic work, heat, fit count and the two divergence measures. Keep
the magnetic field, all magnetic accounts and energy at zero for zero A,
with both normalized divergence ratios undefined. Require finite states,
strictly positive mass, volume and internal energy, a permutation of the
starting IDs and exact agreement of the final ID order. Report bitwise
differences as well. Check the face exchange before using it. In the
physics phase require no global assembly of gas, A, fits or face lists.
Measure the boundary split, solve, reunion, gravity and total elapsed
time, logical MPI traffic, storage and peak memory separately. No speed
or scalability limit is set. Trials use one thread per rank, separate
REANA workflows per independent case, and the same executable across
the real MPI matrix. Archive any failures before revisions.

This short problem measures driver parity. It cannot qualify a stable
magnetized disc, solve #486, validate a shock, or establish a fully
distributed galaxy calculation.
