# Disc self-gravity, cooling and the magnetorotational instability

26 December 2026 · [Protocol](PROTOCOL.md) · [Changes after failed tests](REVISION.md) · [Solver](../../../crates/mhd-vector-pot/src/shearing.rs)

**The linear MRI channel grows at 0.7480 Ω on the finest grid, 0.27% below
the analytic 0.75 Ω.** The tables on this page refer to version 4. The channel varies only with height. It tests linear
growth in the 3D solver. To test breakdown and sustained transport we add
perturbations in all three directions in a wider box. The short runs below
stop at Ωt = 10, before the averaging window. The [completed test to
Ωt = 60](SATURATION.md) **fails**. Fluctuation energy and stress divided
by pressure differ by factors of 2.065 and 2.534 between the two grids.
The original energy budget also fails on both fine runs.

The [revised heat sum and transport comparisons](RECOVERY.md) separate
the accounting error from changes in the evolved field. Repeating the
worst energy case with only the sum corrected lowers its maximum residual
from 1.265 × 10⁻⁹ to 1.937 × 10⁻¹¹. Every cell agrees with the original
at Ωt = 10 and 60. The [stratified layer](../stratified-magnetic/README.md)
uses reflecting walls and its own tests.

## Physical model and numerical choices

Use an ideal gas with γ = 5/3 in the [moving shear lattice](../magnetic-shear/README.md).
The radial images slide. The orbital and vertical directions are periodic.
The generator labels are the coordinates of the unsheared lattice. Each
generator is at its cell centre and is also a Fourier grid node, so each
mass is deposited entirely on its own node. The same weights return the
force. This identity relies on the regular lattice.

The [Poisson solver](../../../crates/mhd-vector-pot/src/shearing/gravity.rs)
uses the instantaneous wavevector with kₓ = kₓ₀ + qΩt kᵧ folded into the
radial band. It omits the mean and the y and z Nyquist planes. It sets
the radial derivative to zero for a mode on the radial Nyquist boundary.
The sheet uses unit numerical depth and the kernel −2πG/|k| for surface
density. The 3D box uses −4πG/|k|² for volume density. The latter is the
kernel in every MRI case here. Neither model includes a vertical tide,
a vacuum exterior, dust or a wind.

At each Runge–Kutta stage a cell of mass m receives force m g. The
energy update includes work on the background flow. At each shared
face we multiply the moving-face mass flux by the potential drop and
split this work equally between the neighbours. We measure the residual
in ΔW + work − background work − explicit shear work separately from
the conservative gas budget, with W = ΣmΦ/2. The last term accounts for
the time dependence of the kernel at fixed masses. The two cooling
half steps multiply thermal energy by exp(−ΩΔt/(2β)) each. The integrator
leaves the kinetic and magnetic energies unchanged during cooling and
records the heat removed. A rejected stage rolls back the full update.

The disc option limits the primitive face states to adjacent cell values.
For s equal to the larger of the pressure and density jumps |a−b|/(a+b),
the weight of the first-order Rusanov flux is clamp((9s−1)/2, 0, 1)².
The gas fluxes and the electromotive term share this weight. It is zero up
to a ratio of 1.25 and one from a ratio of two. Fourth differences on the
instantaneous neighbour graph smooth the potential and cleaning scalar.
This introduces grid diffusion without specifying a physical resistivity.
There are no pressure or density floors.

In a separate experiment version 7 reconstructed the electromotive
term from tangential induction fluxes. The [weighted fit](REVISION.md#fit-the-electromotive-term-to-the-induction-flux)
uses the face areas and distances of the affine lattice. The integrated
reference retains the original normal completion because the three
trials all lost time stability in at least one case. The periodic
filter uses the fourth difference. The wall filter applies it to the
high-frequency residual.

## Source and restart checks

The [five Rust tests](../../../crates/mhd-vector-pot/tests/magnetic_disc.rs)
pass at `8f65acc3`. Across both kernels and five offsets the largest
[oblique-mode error](rows/v4/controls/oblique.txt) is 3.47 × 10⁻¹⁷.
The [short smooth work checks](rows/v4/controls/moving.txt) have absolute
residuals 8.09 × 10⁻¹⁵ in the sheet and 2.53 × 10⁻¹⁶ in the volume.
[Uniform cooling](rows/v4/controls/cooling.txt) gives the analytic pressure
decay with winding work −0.029296875 in both geometries.

The [MPI test](rows/v4/mpi.txt) advances the N = 8 channel to Ωt = 2.
The 1 rank × 1 thread and 2 ranks × 2 threads runs and the change from
the former to the latter at Ωt = 1 give three byte-identical checkpoints.
MPI divides the face solves. Each rank still stores the full state and
computes its own gravity transform.

## Linear growth

The unit cube has (N/2)² × N cells, G = 0.05, β = 10 and a uniform
vertical field √(15/16)/(2π) in units with Ω, density, pressure and
magnetic permeability initially one. The rate uses the two projected
velocities from Ωt = 0 to 2. The mode error also includes the two
horizontal magnetic amplitudes. The stable wave has twice the vertical
wavenumber and is compared with an independent four-variable integration.
The controls change the step cap by a factor of two or add a vertical
speed of 0.25.

<!-- replay: python3 check.py rows/v4/linear -->

| Case | N | Growth / Ω | Relative mode error | Max face diagnostic |
| --- | ---: | ---: | ---: | ---: |
| channel | 8 | 0.6662184 | 0.162293 | 1.47e-17 |
| channel | 16 | 0.7372380 | 0.0313672 | 1.63e-17 |
| channel | 32 | 0.7480120 | 0.00618562 | 1.96e-17 |
| boost | 16 | 0.7372380 | 0.0313672 | 1.67e-17 |
| half | 16 | 0.7372380 | 0.0313672 | 1.58e-17 |
| stable | 32 | — | 0.0387839 | 1.79e-17 |

Order 2.357. Rate changes with half steps 2.53e-10 and boost 2.3e-13.
Linear controls pass.

## Short three-dimensional runs

In a box of size 2 × 2 × 1 the grid has (2N)² × N cells. Each magnetic
run starts with a channel of velocity amplitude 0.01. Four additional
modes per velocity component have amplitude 0.005 and seed-dependent
phases. The hydrodynamic control uses the same initial velocities and
zero field. E is the volume mean energy density in B minus its mean
field, computed as ⟨|B − ⟨B⟩|²⟩/2. The y fraction is the share of E
in modes varying along the orbit.

<!-- replay: python3 check.py pilots rows/v4 -->

| Case | N | Seed | End or stop Ωt | Last sample | Min density | Min pressure | Last E | Last y fraction |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| turbulent | 12 | 11 | 10 complete | 10.00 | 0.777 | 0.386 | 3.3163 | 2.29e-09 |
| turbulent | 12 | 29 | 10 complete | 10.00 | 0.777 | 0.386 | 3.3101 | 3.12e-09 |
| turbulent | 16 | 11 | 10 complete | 10.00 | 0.689 | 0.309 | 6.4817 | 5.79e-08 |
| turbulent | 16 | 29 | 10 complete | 10.00 | 0.689 | 0.309 | 6.5118 | 1.72e-08 |
| hydro | 12 | 11 | 10 complete | 10.00 | 0.993 | 0.368 | 0 | 0 |
Short runs pass. No saturation verdict.

The very small y fractions at Ωt = 10 show why the early growth alone
cannot establish sustained 3D transport. The registered comparison needs
four blocks in 20 < Ωt ≤ 60, both seeds, both resolutions and the
nonmagnetic control.

## Diagnostics

The centred divergence uses the same derivatives as the curl of the
potential. These commute on this mesh. The independent face operator
sums the arithmetic mean B on each face dotted into the outward area
vector, divided by cell volume. The table above gives its maximum
absolute value multiplied by the minimum spacing h. The RMS version
also divides by the RMS field. All maxima below use absolute values
over the recorded states. The budget includes mass, the three momenta,
and gas plus magnetic energy after the recorded sources and exchanges.

<!-- replay: python3 diagnostics.py -->

| Recorded quantity | Six linear runs | Five short runs |
| --- | ---: | ---: |
| Lowest density | 1 | 0.6891 |
| Lowest pressure | 0.8187 | 0.309 |
| Largest local field magnitude | 0.1541 | 4.716 |
| Largest RMS cleaning scalar | 1.438e-10 | 0.7687 |
| Centred divergence times h | 1.386e-17 | 7.216e-16 |
| Peak face divergence times h | 1.964e-17 | 0.0008254 |
| Relative RMS face diagnostic | 4.598e-17 | 0.0026 |
| Largest budget residual | 5.911e-12 | 2.203e-12 |
| Mean field error | 7.91e-15 | 5.168e-14 |
| Net gravitational impulse | 4.05e-28 | 4.868e-18 |
| Gravity work identity residual | 2.848e-27 | 1.767e-10 |
| Gravitational work | 1.333e-21 | 0.0004738 |
| Heat removed | 0.2719 | 10.15 |
| Radial boundary work | 2.518e-09 | 101.4 |
| Orbital work | 3.422e-17 | 0.003026 |

## Solver revisions and retained failures

| Version | Solver revision | Outcome with unchanged physical inputs and limits |
| --- | --- | --- |
| [1](rows/v1) | `a3f9cf51`, driver `41a4584c` | All four magnetic pilots stopped during primitive recovery at Ωt = 7.69–9.94. |
| [2](rows/v2) | `21f6e72d` | The pressure-only diffusive flux left all four magnetic pilots with negative density at Ωt = 7.56–7.60. |
| [3](rows/v3) | `c2658bf0` | The smooth volume test failed the joint positive-work and cooling assertion. No MRI runs followed. |
| [4](rows/v4) | `8f65acc3` | The fallback is inactive in smooth regions. All prerequisites, five short runs and their five continuations completed. The saturation checks fail. |
| [Heat only](rows/heat) | `0bd1ac94` | All 241 physical samples of the N = 16, seed 29 repeat agree. The budget now passes. |
| [5](rows/v5) | `27344827` | The stress ratio between grids is 3.383. Both coarse Maxwell stresses fall below half of their early values. |
| [6](rows/v6) | `be1451ec` | A second burst on the coarse grid with seed 29 breaks the energy and Maxwell stationarity limits. |
| [7](rows/v7) | `22cb6fc6` | With the tangential fit, late energy and Maxwell stress reach 3.67 and 5.61 times their early values at N = 12, seed 29. |
| [Integrated reference](rows/reference) | `2ba5de8c` | Original periodic transport, corrected energy accounting and separate stratified wall solver. |

## Reproduce

From this directory use Python 3 and the standard library. The audit
checks hashes, process status, identical MPI checkpoints, the earlier
failures, linear limits, pilot outcomes and the nonlinear verdicts.
The manifests include build
revisions, executable fingerprints, CPU counts and times. The recorded
text omits private service identifiers and the binary checkpoints.

```sh
python3 -B audit.py
python3 -B heat.py
python3 -B modes.py
python3 -B tables.py
python3 -B sampling.py
python3 -B test_check.py
python3 -B check.py rows/v4/linear
python3 -B check.py pilots rows/v4
```

For a new campaign build the [driver](../../../crates/mhd-vector-pot/examples/magnetic-disc.rs)
from the repository root with Rust 1.101.0. Use a separate workflow per
case and separate output paths. Examples for the finest growing mode
and a short magnetic run follow. The arguments are case, N, seed, worker
count, final Ωt and optional input and output checkpoint paths.
Pass a file for output to record intermediate state digests every 2/Ω.

```sh
cargo build --locked --release -p mhd-vector-pot --example magnetic-disc
target/release/examples/magnetic-disc channel 32 0 1 2 - channel32.bin
target/release/examples/magnetic-disc turbulent 12 11 6 10 - m12s11.bin
```

The [MPI wrapper](../../../apps/openmhd-mpi/examples/magnetic-disc-mpi.rs)
takes the same arguments. See the [CI layout change](../../../.github/workflows/mpi.yml)
and [protocol](PROTOCOL.md) for all settings and the conditions for continuation.
