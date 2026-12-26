# Paired stellar winds across an MPI restart

Registered on 26 December 2026 before running the MPI cases. This is a
short accounting check of the nonmagnetic [galaxy solver](../../../crates/galaxy-sim/src/system.rs)
and [coupled wind](../../../docs/galaxy/KINETIC_WINDS.md). It does not test
escape from a galaxy, convergence or physical calibration.

## Initial conditions

The [driver](../../../apps/openmhd-mpi/examples/galaxy-wind-check.rs) starts
13³ moving Voronoi cells on a cubic lattice in a 13 kpc box with closed
walls. Each cell has zero velocity, density ten times the recalculated
ionized threshold, cold fraction 0.5, metal fraction 0.001 and specific
thermal energy 6,000 (km/s)². The ratio of specific heats is 5/3. Units
are kpc, km/s and 10¹⁰ solar masses. The gravity constant is 10⁻¹⁵ in those
units to suppress gravitational work. There are no black holes or mesh
edits. The 64-bit calculation uses one Rayon thread per MPI rank and up
to four gas steps per source interval of at most 10⁻⁴ time units.

Reserve 10% of the smooth supernova energy. The deliberately high loading
10⁴ allows a few steps to exercise spending, carry and restart. The gas
remains hydrodynamically coupled. The target star mass is one mass unit,
subject to the solver's cap, and all 32 seed bytes are 7.

## Comparisons

Build the example once from the tested source. Each line is a separate
REANA workflow with one CPU per rank, 2 GiB and the same executable.
Transfer the verified output of the third workflow to the fourth.

```sh
mpiexec -n 1 galaxy-wind-check 6 full1.bin
mpiexec -n 2 galaxy-wind-check 6 full2.bin
mpiexec -n 2 galaxy-wind-check 3 prefix2.bin
mpiexec -n 3 galaxy-wind-check 6 resume3.bin prefix2.bin
```

Require identical checkpoint bytes at step 6 and identical checkpoint
digests at every shared step, including step 3 just after reading. Compare
all ranks inside each job. Require positive spending and nonzero pending
energy at restart, new events after restart, no refused sources and at
most one kick per cell per interval.

Use the 10⁻¹⁰ relative tolerance of the [one-cell accounting tests](../../g3/one-zone/README.md)
as a diagnostic for each balance in this fixture. At each step compare
the following quantities in SI units, using zero absolute error when the
normalization is zero.

* Compare saved plus spent energy with cumulative credit, normalized by
  credit. Compare credit with 0.1 times the original supernova energy
  per locked kg times cumulative **expected** locked mass.
* Compare spent energy with cumulative launched mass times 0.1 times
  the original supernova energy per locked kg divided by 10⁴.
* Subtract the initial total energy, thermal source exchange, gas floor
  additions and spent wind energy from the measured total energy. Normalize
  by the initial total energy and also report the residual relative to
  actual wind spending when nonzero. Pending credit is outside gas energy.
* Compare gas plus particle mass and total metals less stellar production
  with their opening values.

These are engineering checks on this short experiment. They change no
existing acceptance limit.
