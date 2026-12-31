# Dark gravity blocks in the magnetic box

Registered 30 December 2026 for the local integration of the source and magnetic
drivers. The question is whether short dark pair kicks can run on their own
clocks while the magnetic field and gas still share a Courant schedule. The
force on the gas includes the field. The mesh remains undivided. The field
uses the [expanding box conventions](../PROTOCOL.md).

## Required checks

- Run each of the six [block tests](../../../../../crates/galaxy-sim/tests/cosmic_blocks.rs)
  and five [field tests](../../../../../crates/galaxy-sim/tests/cosmic_magnetic.rs)
  once in a separate release workflow. The assertions in source `acc862ae9`
  are the limits. In particular bin zero must give exactly the same state as
  a shared step, including the field and the heat ledger. In the 4³ close-pair
  problem, at least two bins and a faster pair kick must be used. The field
  and sites must agree exactly after one gas interval. The dark trajectory
  and gas closing kick must change. Require net momentum in each direction
  below 10⁻¹⁰ of the summed momentum norms.
- Also run the five UV and six cooling tests with their existing assertions.
  The serial and two-rank source drivers must resume a 4³ manufactured source
  with the three [registered stops](../../../ultraviolet/paired/continuous/README.md).
  These are source-only regression checks.
- For the magnetic CLI use an exact uniform 128³ lattice at the box mean
  matter density, at rest. The driver joins 8³ neighbours to form 16³ gas
  cells and as many dark particles. Use the periodic 50 Mpc/h box,
  γ = 5/3, a seed along z of 10⁻¹⁴ h gauss in comoving units, and
  `--dark-blocks 1 0`. Advance from a = 1/64 to 0.0157, remove the input
  CSV, then restart to 0.0158. Require all three finite 26-column rows,
  exactly two steps and a maximum relative vector error below 10⁻⁶ in
  the comoving field at all three times. The restart and epoch files must
  agree byte for byte for both gas and magnetic data. A change of clock
  or a switch to dark-only mode must fail and leave the directory unchanged.
- Reject a nonfinite seed, a source schedule on a magnetic run, a two-rank
  magnetic run, and a magnetic C2 parent on a two-rank source run. Each must
  fail before creating output. The last check uses a marker at the companion
  path so the test fails if the driver tries to read gas first.

These checks do not qualify distributed magnetism, star formation with MHD
or cosmological convergence. They leave the failures of the [matched
AREPO comparison](../README.md) in place. A detached gas file cannot reveal
that it once had a companion. Preserve the `.field` file with the snapshot.
