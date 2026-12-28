# What issue 15 asked for and what was measured

27 December 2026, for [issue 15](https://github.com/arm2arm/openmhd-rs-/issues/15).

**The code collapses a magnetised slab of gas under its own gravity to 3.28 times the
mean density and matches the exact solution within 1.8%.** The slab is
one-dimensional, periodic and does not rotate. No run has collapsed a rotating
cloud or launched an outflow. That work moves to [issue 492](https://github.com/arm2arm/openmhd-rs-/issues/492).

For the subsequent 28 December measurements see the
[rotating cloud follow-up](ISSUE_492.md). The results below record
the scope at the time of closure.

This scope follows the owner's decisions of 23 and 26 December in the
[roadmap](../../docs/ROADMAP.md#m4--mesh-adaptation-and-physical-extensions-48-weeks). No limit was changed.

## Tasks

| Asked | Measured | Limit |
| --- | --- | --- |
| Choose a potential solver and document its boundaries | Three solvers, listed [below](#solvers-and-boundaries) | Every process holds all cells |
| Couple gravity to momentum and energy | [22 checks](gas-blob/MAGNETIC.md) pass. Energy minus work is 6.4 × 10⁻¹⁵ of the energy | One 8³ fixed grid, 16 steps |
| Validate against analytic force and potential | [63 static comparisons](../../docs/galaxy/STATIC_GRAVITY_COMPARISON_RESULTS.md) pass. A [growing gravitational wave](../m4/jeans-wave/README.md) follows linear theory within 0.88% at 32³ | The wave has a small contrast |
| Reproduce a specified magnetised collapse | The [slab](../m4/magnetic-collapse/README.md) passes every limit set before its 32³ runs | Up to 3.28 times the mean density. Trials to 5 times failed |
| Report mass, angular momentum, field growth and outflow | Reported [below](#mass-spin-field-and-outflow) | The spin change is not converged, and there is no outflow to measure |

## Acceptance

**Gravity and no-gravity results reproduce their references.** With gravity, the wave
and the slab match theirs. Without it, the
[same gas blob](gas-blob/MAGNETIC.md#measurements) stays at rest as it should: the mean
radial speed of its core ends at 3.5 × 10⁻²⁰. With gravity the core gains 6.4% in mass over that control.

**The collapse run can be repeated.** Its assumptions are listed next, and it was
[run again](#repeat-on-27-december) from the current code.

## The collapse run

| Quantity | Value |
| --- | --- |
| Gas | Ideal, γ = 5/3, adiabatic. No cooling, floor, viscosity or resistivity |
| Units | G = 1, μ₀ = 1, box length 1, mean density 1 |
| Boundaries | Periodic for gas, field and gravity. The mean density does not attract |
| Start | Pressure 0.0225 and field strength 0.194 along (0, 1, 1) at the mean density, so gas pressure is 1.2 times magnetic pressure |
| Disturbance | The growing wave along x with contrast 0.1 |
| Bulk motion | (1, 0.5, −0.25) |
| End | t = 0.735 |
| Mesh | Voronoi cells that follow the gas, split and merge |
| Reference | One-dimensional Lagrangian solution with 144 labels |

Density and field both grow 3.28 times in the exact solution, because the field is frozen
into gas squeezed across it. At 32³ the errors are 1.24% in density, 0.84% in velocity, 1.77%
in pressure and 1.32% in field. They fall with order 2.03 to 2.17. The total energy changes
by 0.067% of the potential energy released.

    cargo build --release --locked -p cosmology \
        --features large-geometry-budget --example jeans-refinement
    target/release/examples/jeans-refinement collapse 32 flow adaptive 320 3 THREADS

Without that feature the program stops above 512 cells.

### Repeat on 27 December

Four runs at 8³ and 16³ with the mesh following the gas were [repeated](../m4/magnetic-collapse/README.md#repeat-on-27-december-2026)
from revision `f6bf0baea5` on another cluster. They made the same steps, splits and merges as the archived runs, and
every printed digit of their final errors is the same. The 32³ runs, which take 5 to 8 hours each, were not repeated.

## Solvers and boundaries

| Solver | Boundary | Softening |
| --- | --- | --- |
| [Direct pairs](../../crates/gravity/src/direct.rs) | Isolated | Plummer |
| [Particle mesh](../../crates/cosmology/src/mesh.rs) | Periodic, mean density removed | The mesh cell |
| [TreePM](../../crates/cosmology/src/split.rs) | Periodic, mean density removed | Spline |

The slab uses the particle mesh. The rotating cloud below was also run with
[isolated pair forces](blob-surface/isolated/PROTOCOL.md) from all gas cells, while its gas faces stay periodic.

## Mass, spin, field and outflow

The slab cannot test spin or outflow. A [rotating cloud](blob-surface/RESULTS.md) of low contrast does, on
fixed grids up to t = 1/8. The table gives the change in its central cube at 16³.

| Quantity | Gravity on | Gravity off |
| --- | ---: | ---: |
| Mass | +10.57% | −0.20% |
| Angular momentum | +15.60% | −0.81% |
| Angular momentum per mass | +4.55% | −0.61% |
| Magnetic energy | +16.52% | −0.35% |

- **Spin is not converged.** With gravity, angular momentum per mass changes by −0.28% on 8³ and +4.55% on 16³.
- **There is no outflow.** With gravity on, no gas leaves through the two polar faces.

## What stays open

- **Higher contrast.** Trials of the slab to 5 times the mean density stopped with a negative pressure or density.
- **Energy and entropy together.** [Signed face work](blob-surface/isolated/RESULTS.md) closes the energy of the isolated cloud to 5.5 × 10⁻¹², but its entropy falls on every step of both magnetic runs with positive spin.
- **The cold gas sphere in three dimensions.** Its [spherical reference](collapse-radial/resolution/RESULTS.md) is settled for one softening, without a field.
- **The published cloud.** Its printed rotation rate and softening [disagree with its other numbers](../../docs/MHD_METHOD_COMPARISON.md#a-separate-constraint-on-gravity).

## Check the numbers

    cd benchmarks/m4/magnetic-collapse
    python3 summary.py rows
    python3 rerun.py rerun-20261227
