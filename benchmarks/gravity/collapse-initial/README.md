# Static preflight for an isolated cloud (#15)

The [100-cell pilot audit](../evrard-audit/README.md) found severe
smearing at the edge before the first kick. Test a new finite, smooth
[G-COLLAPSE](../../../docs/galaxy/GRAVITY_PARTICLES_SPEC.md) initial
profile at t = 0. This test isolates spatial sampling. It does not certify
a moving mesh, a time integrator, the production force solver or bounce.

## Frozen comparison, 12 December 2026

Use G = M_cloud = R = 1, physical coordinates and binary64. The intended
gas starts at rest with γ = 5/3, specific thermal energy 0.05, and zero
field. There are no collisionless particles. Use the bounded box
[−2,2]³ and the isolated Plummer law with no periodic copies or mean
subtraction. The ambient density 10⁻⁶ fills the box and gravitates.
Include it separately in every force probe. The cloud excess is

    ρ(r) = A T(r) / sqrt(r² + 0.05²)
    t = clamp(8(1 − r), 0, 1)
    T = 10t³ − 15t⁴ + 6t⁵.

These are project choices. The taper is C² at 7/8 and 1. Determine A
once from the radial integral on the unit ball. Never renormalize the
resulting cell masses. Use 16, 32 and 64 cells per radius crossed with
ε = 0.1, 0.05 and 0.025. Each static product mesh has (4N)³ exact
cubic Voronoi cells of width 1/N. The Rust example exploits reflection
symmetry to evaluate all eight octants and integrates the cloud in
each cell by 4³ Gauss points. For radial masses, count whole cells by
centroid and separately integrate the constant cell averages over
each ball with 12³ midpoint samples in cut cells.

Compare the cloud field at r = 1/8, 1/4, 1/2, 3/4, 1 and 5/4 on the x
axis and along (2,3,6)/7. The example uses explicit Plummer sums at
these points. The independent Python calculation integrates over
spherical shells with Simpson's rule. A shell at s has angular mean
specific potential −2/(D₊ + D₋) per unit source mass, where
D± = sqrt((r ± s)² + ε²). Use its negative radial derivative. Only the
spherical cloud enters this comparison. For the ambient contribution
check a separate absolute bound of 7×10⁻⁵, based on integrating ρ/d²
over a sphere of radius 2√3 + 1.25. Require inward total acceleration.

**Static gates.** Require the relative normalization difference below
10⁻¹⁰, absolute acceleration change between 4096 and 8192 intervals below
10⁻⁹, absolute cloud mass error below 5×10⁻⁵, monotone profiles and
absolute ambient mass error below 10⁻¹⁵. For each softening the finest
resolution must improve both maximum errors compared with the coarsest.
At N = 64 require absolute enclosed cell-average mass errors below
0.001, cloud mass outside R below 0.0001 and maximum relative vector
error below 0.005. Keep all measurements. These are startup checks.
The stricter physical interpretation still requires a converged
independent radial evolution, a bounded 3D calculation with live
ambient gas, the moving-face work ledger, and resolution studies.

Run each row as an independent REANA job after format, strict Clippy,
the three example unit tests and release build. Use one thread and
2 GiB per case. For example, on the workflow worker run

```sh
cargo build --locked --release -p gravity --example collapse-initial
target/release/examples/collapse-initial 64 0.05 > initial.txt
python3 check.py initial.txt 64 0.05
```

## Static measurements on 27 December 2026 UTC

The three example tests and nine independent projections passed on
REANA with the Linux release at `a81ac9b7ed`. The table gives maximum
absolute enclosed mass error for the volume-overlap measurement,
cloud mass attributed to r > 1, and maximum relative error in the
cloud acceleration vector over both directions and all six radii.

| Cells per R | Mass error | Outside R | ε = 0.1 | ε = 0.05 | ε = 0.025 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 0.0010272 | 0.0010273 | 1.323% | 1.746% | 9.897% |
| 32 | 0.0001758 | 0.0000812 | 0.332% | 0.448% | 0.808% |
| 64 | 0.0000443 | 0.00000571 | 0.0831% | 0.1118% | 0.1233% |

The finest grid improved both errors at each fixed softening.
The largest absolute cloud mass error was below 9.65 × 10⁻⁹.
Doubling the integration intervals in the continuous radial force
comparison changed the acceleration by at most 6.53 × 10⁻¹³.
The smallest softening was poorly sampled on the coarsest grid.
These measurements concern the initial cloud only.

From this directory run `python3 -B replay.py` to reproduce the
[complete report](results.json) from the [recorded outputs](rows/provenance.json).
The workflows preserve each native projection. The comparison uses
the original `check.py` and applies the cross-grid criteria separately.
