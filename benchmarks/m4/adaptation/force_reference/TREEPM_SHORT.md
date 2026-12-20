# Direct Gaussian short interactions with extended gas

[Long operator](TREEPM_LONG.md) · [Periodic particle kernel](../../../../docs/C1_TREEPM.md)

## Scope and controls before measurement

Use the same CIC Gaussian split, minimum image, spline radius 2.8ε
and potential shifted to zero at the cutoff as the point reference.
Use binary64 comoving units at scale factor one, side L = 2,
32³ long mesh, G = 1.3 and ε = 0.01. No evolution or EOS enters.
Use a constant density in each validated periodic Voronoi cell.
This is a fixed-geometry quadrature experiment for #15.

Join the generator to every oriented face edge and face centroid.
Use one centroid per resulting tetrahedron. Each refinement bisects
every edge and makes eight equal-volume tetrahedra. Check the volume
and local centroid before normalizing the weights. Work on one
unordered site pair at a time. Use both signs of one force.
For gas retain the entire quadratic form, including half the
finite coincident-site term. Omit only the point self term.
Two distinct points at the same location still interact.
Include point pairs once, so add only the matched long component.

Before any application to moving cells require the following controls.

* Reject a mismatched map, stale geometry, invalid masses or G,
  duplicate particles and exhausted sample budgets. Check gas-only,
  periodic self images, asymmetric gas and coincident particles.
* Compare the point term with the fully opened particle tree.
  Require the mass-weighted potential sum divided by two to recover
  the energy, net force to vanish and a common periodic translation
  to preserve the result. Use 2e−11 absolute error on these small
  fixtures. Check mass derivatives and a point displacement by
  centered differences at step 1e−6 and absolute tolerance 2e−7.
* Independently integrate the radial moment of the short kernel on
  eight periodic unit cubes meeting at a unit point mass at the
  origin. Give each cube mass one. At depths 0, 1 and 2 compare
  the gas force from the point, the full cross energy and gas self
  binding against the continuum integrals below. Report every error
  and require all three errors at depth 2 to improve over depth 0.
  This comparison cannot establish an asymptotic rate or accuracy
  on irregular moving cells.

## Independent integrals

The cutoff c = 12L/32 lies within each unit cube along every axis.
Let D(r) be the mass enclosed by the normalized cubic spline minus
that enclosed by the Gaussian. Then K′(r) = D(r)/r², K(c) = 0.
With Iⱼ = ∫₀ᶜ rʲ D(r) dr, each gas acceleration component toward
the corner has magnitude GπI₀/4, using the octant integral of a
direction cosine. Integration by parts gives the potential in one
octant −GπI₁/6. Sum eight octants for the cross energy. For uniform
gas every location has this same potential from gas, so the gas
self energy is four times the cross energy. Compute the moments
independently by exchanging the radial integrals. Each shell at r
gets weight (cᵖ − rᵖ)/p with p = j+1. For the spline use
32 q² w(q) dq on q = r/(2.8ε) from zero to one. The shape w is
1 − 6q² + 6q³ below ½ and 2(1 − q)³ above. Subtract the Gaussian
shell 4 t² exp(−t²) dt / √π on t = 16r/3 from zero to four.

## Interface and limits

Build `ParticleMesh::treepm_volume_long` from the matched CIC split.
Call `VolumeCic::direct_short(geometry, masses, particles, gravity, depth, max_sites)`
on that map. The result gives accelerations separated by source,
gas and particle mass derivatives, and the three short energy terms.
For the combined diagnostic add the long binding and `VolumeShort::energy()`
once each. Adding `tree_short` again would duplicate the point pairs.
Each acceleration is minus the short energy gradient per unit mass
under rigid translation of its samples. Deformation and mass exchange
require separate work terms.

With S total gas sites and particles, storage grows as S and the
number of pair checks as S². The caller limits S, including particles.
A stale geometry or a different long law requires rebuilding the map.
No default force, clock, time integration or mesh edit changed.

## Measurements on nnewl2, 20 December 2026 UTC

At `1bf14e2c`, Slurm 7540 passed the five fast controls, including
the force, mass derivatives, energy reconstruction and a translated
irregular mesh. A separate release invocation passed the depth 0–2
comparison. It took 4.04 s in the test harness, 4.34 s including
Cargo, with 33,024 KiB peak resident memory. The direct walk is serial.
The [records](treepm_short.json) retain the full precision output.

Job 7542 passed 63 cosmology tests and 1,163 release workspace
tests. Eleven tests were skipped by default, including the separately
run ladder. Formatting and strict release Clippy passed. Job 7558 at
`fe18c379` extended the one-cell control. Two distinct points at
opposite periodic images have zero separation. Their interaction
was counted once and one point alone had no short self term. A gas
mass of 10¹⁵⁵ triggered binding overflow. Two point masses of 10¹⁵³
separated by 0.01 triggered pair force overflow. The valid retry
matched the initial result exactly. The repeated sampling ladder
returned identical errors at every depth. That job also passed
formatting, strict Clippy and the same 1,163 active workspace tests.

The [pre-measurement protocol](https://github.com/arm2arm/openmhd-rs-/blob/c858e37d4254461a2bea36a5a50fc8fcd6c11561/benchmarks/m4/adaptation/force_reference/TREEPM_SHORT.md)
precedes the implementation. Preflight 7509 compiled the draft.
The release jobs reused the verified Rust 1.85.1 dependency cache
from job 7461. Job 7558 reused the private 7542 build after checking
the staged source against its archive. Only a test file changed.
The JSON records include source, Git tree and SHA-256 digests of
the source archive and original job logs. In each OCTANT record
the fields are depth, sites, reference component, reference cross
energy and the three absolute errors in table order.

The shell reference uses composite Simpson integration with 2,048
intervals on each radial variable. It gives 0.2033571821813 for
the magnitude of each force component, −0.1431002635307 for the
cross energy and −0.5724010541229 for gas self binding.

| Depth | Sites including point | Max component error | Cross energy error | Gas self energy error |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 193 | 0.203196 | 0.143030 | 20.080037 |
| 1 | 1,537 | 0.152817 | 0.107893 | 2.386365 |
| 2 | 12,289 | 0.068066 | 0.036078 | 0.256516 |

**Resolution remains insufficient for coupled evolution.** The
respective relative errors at depth 2 were 33.5%, 25.2% and 44.8%.
Two exact properties of the cubic fixture help explain these errors.

* In a cube reflected into the positive octant, a corner tetrahedron
  has vertices (0,0,0), (1,0,0), (½,½,0), (½,½,½) up to permutation.
  At depth 2 its child vertices have barycentric coordinates in
  multiples of ¼. No full-dimensional child lies entirely on a
  parent face. Each centroid therefore has all four barycentric
  coordinates at least 1/16. Its Cartesian coordinates are bounded
  below by (4,2,1)/32. The twice-refined corner child attains equality.
  Every other parent tetrahedron has one coordinate at least ½.
  **The nearest sample is exactly √21/32 ≈ 0.1432 away**, over
  five times the 0.028 spline radius around the point.
* Each unit-mass cube has 24 × 8ᵈ equally weighted sites at depth d.
  The coincident-site contribution to gas binding is exactly
  4 G K(0)/(24 × 8ᵈ), with K(0) = −1/ε + 2α/√π + erfc(4)/c
  and α = 16/3. It contributes −20.36276, −2.54535 and −0.31817
  at successive depths. A single site represents a whole subvolume
  near coincidence. Removing its term would change the product rule.

Local integration near coincidence and an independent comparison
on asymmetric cells remain open before using adaptive kicks.

## Reproduction

Use Rust 1.85.1 and the locked workspace. Reserve six cores and
18 GiB on a single node. The expensive ladder is explicitly selected
after the five fast controls. The following commands run from the
repository root.

```sh
export RUST_TEST_THREADS=6 CARGO_BUILD_JOBS=6 RAYON_NUM_THREADS=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
cargo fmt --all -- --check
name=mesh::volume::tests::short
cargo test --release --locked -p cosmology --lib "$name" -- --nocapture
cargo test --release --locked -p cosmology --lib "${name}::octant_sampling_ladder" -- --ignored --nocapture
cargo clippy --release --locked -p cosmology --lib --tests --no-deps -- -D warnings
cargo test --release --locked -p cosmology --lib --no-fail-fast
cargo test --release --locked --workspace --no-fail-fast
cargo clippy --release --locked --workspace --all-targets --all-features --no-deps -- -D warnings
```
