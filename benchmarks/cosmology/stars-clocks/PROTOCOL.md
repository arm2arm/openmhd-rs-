# Thermal G3 on the short dark clock

Registered 30 December 2026 after the [source-free comparison](../dark-blocks/README.md)
and [thermal G3 replay](../stellar-mpi/PROTOCOL.md), before this combined run.

Use a 1 Mpc/h periodic cube with 16³ Flow Voronoi cells, ideal gas with
γ = 5/3, and 16³ dark particles. Start at a = 0.01 in the same f64
Einstein–de Sitter background and thermal state as the G3 replay. Give
the uniform dark lattice one compressed pair with separation 0.02 Mpc/h.
Use a 32³ PM mesh, opening 0.3, comoving softening 0.01 Mpc/h and a
short cutoff of six Gaussian widths. Use the existing G3 source with
h = 0.678, seed [17; 32], no winds, no sinks and target stellar mass
2 × 10⁻⁵ times a starting gas cell mass. The outer step advances by
Δa = 10⁻⁵ three times. Masses are in 10¹⁰ solar masses/h, velocities are
canonical a v_pec in km/s. The gas, stars and source transfers use only
the outer clock. The dark bins use the same coefficient differences as
the source-free run. Magnetic fields are absent.

Run independently on REANA with one Rayon thread per rank. First check
the small gas-box controls and thermal-only guard. Then use one and
three MPICH processes, with the single process taking the undivided path.
On each layout run the ordinary shared step, the block method with η = 1
and maximum bin 0, and the block method with η = 5 × 10⁻⁸ and maximum
bin 8. Also run a separate three-process retry case. Use the same binary.

* Require positive gas mass and heat, new stars and positive expected
  SFR on each accepted step. Require gas plus star mass and total
  canonical momentum to agree with the initial state within 10⁻¹¹
  relative. Require all pre-existing stars to land at the positions
  predicted by their opening kick and common drift, bit for bit.
* Compare row fingerprints at every accepted step, including every
  component's positions, momenta, masses and accelerations, gas tracers,
  expected stellar masses, parent IDs, birth epochs and stellar transfers.
  Require the shared and bin-zero paths to coincide. Require matching
  fingerprints between one and three processes at each setting.
  Compare total expected and drawn stellar masses and the current expected
  SFR within 10⁻¹¹ relative across layouts.
* Require more than one occupied clock and actual fine short kicks in
  the adaptive case, and changed dark kinematics against the shared path.
* After the first successful step, reject rank-dependent η, inadequate
  depth and a bad metal fraction on one owner. Verify no published state
  or budget change after each failure. Repair the input, retry and require
  the same accepted reports as the uninterrupted adaptive replay.

This fixture tests only synchronized thermal G3 with block dark gravity.
It gives no source-subcycling, checkpoint, speed or production-box result.
