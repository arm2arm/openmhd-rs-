# Short dark clocks in a live gas box

Registered on 30 December 2026 before running the comparisons. This is a
small integration check of the opt-in clock. It does not qualify a cosmological
simulation or measure scalability.

## Scope

Use the existing f64 periodic comoving gas box. Positions are in Mpc/h, masses
in 10¹⁰ solar masses/h, and canonical velocities in km/s times the scale
factor. Use the existing flat ΛCDM background, ideal gas with γ = 5/3,
moving Flow Voronoi mesh, gas CFL limit and joint gravity limits. Keep
the PM mesh, gas gravity and gas–dark coupling on the shared outer clock.
Advance the dark–dark short pairs on the dyadic clocks already used by
the rank-owned TreePM solver. All species synchronize at every outer
boundary. Exclude source terms, cell refinement and magnetic fields.

At an outer boundary choose bins with the existing acceleration rule
using the dark component's own full starting force, comoving softening
and H at the target. For a pair take the finer clock. Its endpoint weights
are the first and last fine kick factors **minus** the corresponding
outer factors already supplied by the mixed solver. Interior factors are
unchanged. This difference is evaluated before the tree walk. It vanishes
for bin zero. The joint tree and the dark-only tree can group particles
differently at finite opening angle. Account for the extra starting mesh
evaluation and the dark-only tree for every outer step.

## Fixture and comparisons

Manufacture a synchronized snapshot at a = 0.25 exp(−0.02) with 16³ gas
cells and 16³ dark particles on offset lattices in a 50 Mpc/h cube. Use
a small sinusoidal perturbation and one compressed pair to populate
different clocks. Use the ordinary box driver with GROUP 8 (32³ gravity
mesh, softening 0.125 Mpc/h, opening 0.3, short cutoff 6 Gaussian widths).
Evolve to a = 0.25 exp(0.02), crossing the regular a = 0.25 output.
Use one REANA workflow per case with one Rayon thread per rank. Run the
independent small control tests separately before the comparison.

* Check insufficient depth, unsupported configurations and invalid arguments
  without changing the box. A zero-depth, sufficiently loose dark clock
  must reproduce a shared step exactly.
* Compare the ordinary shared step, the opt-in coarse-only clock (η = 1,
  max bin 0), and η = 0.0001, max bin 8. Require identical shared and
  coarse-only final snapshot bytes. The adaptive run must occupy at least
  two bins and apply nonzero interior short kicks. Require positive gas
  mass and thermal energy, finite state, relative mass drift below 1e−11
  per species and total momentum change below 1e−9 of the final sum of
  individual momentum magnitudes.
* Compare serial and three real MPI ranks, and a continuation from the
  three-rank a = 0.25 snapshot on two ranks. Require identical final
  snapshot bytes, including gas and dark state, and matching clock reports
  on the common steps. Require refusal on a change of clock on restart.
* Halve the outer log interval in each half by supplying intermediate
  synchronized targets. Use 16 shared intervals per half as the fine
  reference. Compare dark velocity and position RMS errors and gas mass
  and momentum RMS errors. Require aggregate dark velocity and gas
  momentum errors to decrease under halving. Report position and mass,
  the shared-step comparison and any tradeoffs, without assigning a
  convergence order. A failure stays visible.

These runs do not test asynchronous gas faces, mid-block checkpointing,
a full cosmological time range or strong scaling. Gravity is Newtonian in
the comoving coordinates. No magnetic divergence statistic applies.
