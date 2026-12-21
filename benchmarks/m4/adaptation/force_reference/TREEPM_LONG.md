# Gaussian long force for Voronoi gas and particles

20 December 2026 UTC · [Mutual gravity tree](../../../../docs/C1_TREEPM.md) · [Earlier finite-band comparison](BAND.md)

## Scope and preflight

The finite-band interlaced experiment and the Gaussian short tree
have different complementary kernels. Adding that short force to
the interlaced result would count some wavelengths twice. First
test the **long** operator with the existing Gaussian split. Preserve
the unsplit, interlaced, particle-only and static reference results.

Use the same periodic CIC assignment and transpose gather, with
constant density inside each Voronoi cell. In each Cartesian
direction use the particle split's multiplier
$\exp[-(1.5 h k)^2] / \mathrm{sinc}^4(hk/2)$, where $h=L/N$ and
$\mathrm{sinc}(x)=\sin(x)/x$. Apply it once to the periodic Poisson
kernel. Use the zero-mean potential, spectral acceleration and
point self subtraction. Gas self binding stays in the reported energy.
Use binary64 comoving code units at fixed scale factor one, box side
two, $G=1.3$ and spline softening parameter 0.01. No gas evolution
or equation of state enters the static comparison.

Before using the result in any time integration, require the following
controls on nnewl2.

1. For eight equal-volume cells with unequal masses and three point
   sources crossing the periodic chart, evaluate all nonzero signed
   modes on a 32³ force mesh. Derive gas rows by separable integration
   of linear hats and particle phases by linear interpolation. Compare
   every force component, both energy terms and every mass derivative
   to absolute tolerance 2e−11. Require the total force and the
   decomposition into gas, cross and point energy to close to 2e−11.
2. Recover the particle-only long force and pair energy and add the
   existing short correction once on the particle-only component.
   Check the complete point force against the existing direct split.
   Check serial and one-rank slabs for exact agreement.
3. Reject unsplit and TSC meshes, band replacement, invalid geometry
   or allocation limits and changes of force law inside a block.
   A failed clock request must permit exact retry. Retain all existing
   geometry, clock and PM tests. Stop on any failure.

A full gas plus particle TreePM model still needs a compatible short
force and potential for the extended gas masses, followed by coupled
tests of conservation, refinement, convergence and restart.

## MPI control after the serial checks

Use the same 32³ split, eight gas cells and three particles in a
periodic unit cube. Use one, three, four and nine ranks. Use two
workers per rank on three ranks and one elsewhere. Require exact
binary64 forces, one copy of each FFT grid across all ranks and 13
solves across all five boundaries of the three-level held clock.
Check rejection of differing softenings, bins and particle histories
and one corrupted interior response. Require collective failure and
an unchanged, recoverable clock. Stop if any prerequisite fails.

## Results

The new opt-in `ParticleMesh::treepm_volume_long` reuses the existing
CIC split and checks the geometry before forming rows. The particle
tree, unsplit gas assignment and finite-band defaults are unchanged.
The held clock binds the softening as well as mesh size, origin and
gravity. The PM filter alone cannot detect different softenings.

At `845c2c86`, Slurm 7414 passed all three
[Gaussian controls](../../../../crates/cosmology/src/mesh/volume/tests/treepm.rs),
including the 32,767 nonzero signed modes, and all 56 cosmology tests.
The release workspace passed 1,156 tests with 10 ignored. Build
7426 at `e0cd508f` also passed 37 MPI tests. Both builds passed
formatting and strict release Clippy.

| Job | Ranks × workers | Max nodes per grid per rank | Retained force rows per rank, max | Wall seconds | Peak KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| 7433 | 1 × 1 | 32,768 | 22 | 2.993 | 157,628 |
| 7434 | 3 × 2 | 11,264 | 8 | 3.165 | 164,096 |
| 7435 | 4 × 1 | 8,192 | 6 | 2.836 | 164,560 |
| 7436 | 9 × 1 | 4,096 | 4 | 3.649 | 169,604 |

All multi-rank jobs used two nodes. Job 7437 checked the
[receipts](treepm_long.json). The force and all 13 masked solves
matched the serial outputs bit for bit. Each multi-rank run rejected
a softening mismatch before entering the held-clock check. The last
field on the `HELD` line counts the other three rejection checks.
The interrupted tick retried successfully, including on ranks
without targets. The first launch script had a shell quoting error
before submission. After correcting that script, all four cases ran
once. Time and RSS include startup, reference solves on each rank
and rejection tests. These measurements do not establish scaling.

## Reproduction

Use Rust 1.85.1, the committed lockfiles and Open MPI 5.0.10.
Run the serial controls first. Allocate a separate core per worker.
Repeat the final command on separate allocations with the rank and
worker counts from the table. The example uses its first argument
for the Rayon team size.

```sh
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
cargo test --release --locked -p cosmology --lib mesh::volume::tests::treepm
cargo build --manifest-path apps/openmhd-mpi/Cargo.toml --release --locked --example pm-slabs
exe=apps/openmhd-mpi/target/release/examples/pm-slabs
RAYON_NUM_THREADS=2 mpiexec -n 3 "$exe" 2 --treepm-long
```

## Additional control after integrating distributed binding

The first command parser read only one mode and ignored extra
arguments. Require rejection of extra or unknown modes on every
rank. Include the two scalar comparisons directly in `--treepm-long`.
On the same four layouts require both energy terms to match serial
bitwise and require rejection of inconsistent softenings for both
force and binding. Preserve the earlier records. Rerun the original
`--binding` and `--held` checks as separate invocations.

At `3949a7a8`, Slurm jobs 7460 and 7461 passed formatting, strict
release Clippy, 38 MPI tests and 1,158 workspace tests including
58 cosmology tests. The ten ignored workspace tests remain ignored.
The MPI example test `one_diagnostic_at_a_time` checks the mode parser.

Jobs 7462–7465 repeated the four layouts above with the combined
`--treepm-long` check. All matched serial forces and both energy terms
bit for bit. The deposited energy had binary64 word `bfd34c9c9d26a3c8`
and the particle diagonal had `bfaf9dd904cee119`. The binding calculation
received 0, 1,455,664, 1,649,392 and 2,072,208 bytes summed over ranks,
respectively. All 13 held solves matched in each layout, including the
clean retry on multiple ranks. Jobs 7466 and 7467 separately repeated
`--held` and `--binding` with four ranks and one worker per rank across
two nodes. Job 7468 checked [all six records](treepm_combined.json)
and compared the energy words across layouts. The receipts preserve
rank-zero output for the combined checks and the final pass lines
for the two earlier modes. This small, fixed-geometry comparison
leaves extended gas short forces and collapse untested.
