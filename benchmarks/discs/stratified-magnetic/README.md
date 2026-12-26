# Stratified magnetic gas in a shearing box

26 December 2026 · [Protocol](PROTOCOL.md) · [Measured rows](rows/manifest.json) · [Driver](../../../crates/mhd-vector-pot/examples/stratified-disc.rs)

**The three equilibrium ladders and the linear magnetorotational
instability (MRI) pass on the registered meshes.** On 96 vertical planes
the largest relative density error is 0.034% and the MRI growth rate is
0.749861 Ω, 0.0185% from the analytic 0.75 Ω. With a three-dimensional
perturbation, β = 10 cooling reduces the mean pressure by 8.44% and
the RMS height by 1.82% relative to the uncooled 48-plane run at Ωt = 1.

**The weak three-dimensional magnetic response passes the finer grid
test.** The 24-plane grid even gets the direction of the energy change
wrong. On 96 and 144 planes the final transverse energy agrees within
2.65% in both thermal models. The [refinement study](#three-dimensional-magnetic-refinement)
separates the effects of spacing and time step. These are short
disturbances. There is no nonlinear saturation result for a stratified
disc.

![Measured vertical profiles and their analytic curves, velocity amplitude error of the growing channel and change in the thickness of the disturbed layer](layer.png)

In A the curves are the analytic profiles. Symbols sample the horizontal
averages at Ωt = 2. The toroidal field
supports part of the Gaussian layer against the star. The self-gravitating
slab has a uniform vertical field. In B the velocity amplitude is divided
by its predicted exponential growth, then one is subtracted. In C each
height is relative to its own initial value.

## Scope of the test

The gas moves relative to an affine shearing lattice. It is ideal MHD,
with binary64 states, γ = 5/3 and synchronized steps. There is no dust.
The orbital direction repeats and the radial images slide. At z = ±3
the gas reflects, the normal field can cross and the tangential field
vanishes. Net vertical magnetic flux is conserved. The walls exchange
vertical momentum with the gas but no mass or energy. A vertical wind
requires a different boundary. These tests cover equilibrium, linear
growth and a short cooled evolution. They cannot establish nonlinear
saturation, turbulent mixing, a dynamo or dust settling.

## Gravity in a vacuum

The [solver](../../../crates/mhd-vector-pot/src/shearing/gravity.rs)
sums contributions from planes above and below each cell. The horizontal
mean supplies the gravity of the whole column. Every nonzero horizontal
mode decays exponentially outside the gas. There are no vertical copies
of the source. The stellar potential enters the energy in full and
the gas potential with weight one half. The wall impulse, work from
the sliding sides, gravity, orbit and loss of heat are recorded separately.

For the three density profiles from [Eqs. 16 and 20 of Rendon Restrepo
& Gressel](https://arxiv.org/pdf/2510.10070) the table gives peak absolute
error divided by the peak analytic magnitude, against independent
quadrature. The offset is two unit lengths. The horizontal force column
uses the larger error in x or y for the cosine product. For the other
two columns the true horizontal force is zero, tested absolutely.

<!-- replay: python3 controls.py -->

| Density | Planes | Potential | Horizontal force | Vertical force |
| --- | ---: | ---: | ---: | ---: |
| centred | 32 | 0.0007687 | — | 0.001423 |
| centred | 64 | 0.0001895 | — | 0.0003556 |
| centred | 128 | 4.702e-05 | — | 8.887e-05 |
| displaced | 32 | 0.0006094 | — | 0.002094 |
| displaced | 64 | 0.0001505 | — | 0.0005259 |
| displaced | 128 | 3.746e-05 | — | 0.0001316 |
| modulated | 32 | 0.008334 | 0.008334 | 0.0107 |
| modulated | 64 | 0.002085 | 0.002085 | 0.002682 |
| modulated | 128 | 0.0005214 | 0.0005214 | 0.0006706 |

Maximum sheet error 6.918e-17. Maximum shear power error 2.08e-12.
Wall impulse -0.039212. Heat removed 0.42029. Maximum budget residual 6.922e-16.
Gravity work residual -1.02e-10. Centred divergence 1.805e-17.

The sheet test compares both force and potential at five shear offsets
and checks self-force and total internal force. The [asymmetric layer](rows/controls/restart.txt)
tests nonzero wall impulse and recovery after a rejected step.
A [change of MPI layout](rows/mpi.txt) gives byte-identical checkpoints
for one rank, two ranks and continuation on two after starting on one.
Each process still holds the whole lattice.

## Magnetic support, growth and cooling

The [vertical eigenmode](PROTOCOL.md#hydrostatic-support-and-linear-mri)
was constructed so its velocity derivative vanishes at both walls.
Its horizontal field perturbation is proportional to that derivative.
The density varies with height and sets the local Alfvén speed.
The channel includes stellar and gas gravity. Its pressure supplies
hydrostatic support and it has no cooling. The last four cases use
different initial data, with a perturbation in x, y and z.

<!-- replay: python3 check.py -->

| Equilibrium | Planes | Relative density error | Vertical RMS speed | Mean absolute By error |
| --- | ---: | ---: | ---: | ---: |
| gaussian | 24 | 0.0021523 | 0.0033994 | — |
| gaussian | 48 | 0.00058929 | 0.00065388 | — |
| gaussian | 96 | 0.00014637 | 0.00013087 | — |
| slab | 24 | 0.0034091 | 0.0073934 | — |
| slab | 48 | 0.0011684 | 0.0014717 | — |
| slab | 96 | 0.00033959 | 0.00033624 | — |
| toroidal | 24 | 0.0021775 | 0.0033945 | 0.0013508 |
| toroidal | 48 | 0.00059631 | 0.00063779 | 0.00033613 |
| toroidal | 96 | 0.0001434 | 0.00013184 | 7.9681e-05 |

| Channel | Planes | Growth / Ω | Relative mode error |
| --- | ---: | ---: | ---: |
| channel | 24 | 0.7483017 | 0.0040776 |
| channel | 48 | 0.7495006 | 0.0011455 |
| channel | 96 | 0.7498613 | 0.0003062 |
| half | 48 | 0.7494991 | 0.0011477 |

Absolute growth change with half steps 1.59e-06.

| Case | Grid | RMS height | Mean pressure | Transverse magnetic energy | Heat removed |
| --- | ---: | ---: | ---: | ---: | ---: |
| cooled | 8² × 24 | 0.858623 | 0.343367 | 9.1175e-08 | 1.2889 |
| cooled | 16² × 48 | 0.858593 | 0.343342 | 2.3695e-07 | 1.2888 |
| adiabatic | 8² × 24 | 0.874707 | 0.37499 | 8.8037e-08 | 0 |
| adiabatic | 16² × 48 | 0.874549 | 0.374998 | 2.3403e-07 | 0 |

| Diagnostic | Peak over all samples |
| --- | ---: |
| Conserved residual | 2.842e-14 |
| Energy residual | 2.842e-14 |
| Vertical flux error | 2.287e-14 |
| Centred h div B | 1.104e-16 |
| Local face h div B | 0.0001214 |
| Relative RMS face error | 0.000605 |
| Gravity work identity | 2.244e-09 |

All stratified evolution checks pass.

The centred operator uses the row-interpolated differences of the curl
with axial parity for B. The face diagnostic sums the arithmetic mean
normal components over the actual Voronoi faces. We multiply both by
the smallest spacing h and divide only the RMS face result by RMS field.
Each reported maximum includes the initial sample. A source-corrected
energy residual measures conservation of the gas update. The gravity
identity separately compares the change in potential energy with the
work on the moving mass, including the shear derivative of the kernel.

## Three-dimensional magnetic refinement

On the original two grids the cooled mean pressures agreed to 0.008%
and the heights to 0.004%. Yet the transverse energy was 2.60 times
larger on the 48-plane mesh with cooling and 2.66 times larger without
it. The original protocol required only a nonzero field response.
We therefore [registered a separate refinement test](PROTOCOL.md#refinement-of-the-short-three-dimensional-disturbance)
before adding three finer meshes and two half-step controls.

![Magnetic energy falls on the coarsest grid and rises on the other four. The finest two curves approach one another.](refinement.png)

Transverse energy is the volume mean of (Bx² + By²)/2. The vertical
field is excluded. On the coarsest grid the radial wavelength of the
initial sin(π(x+y)) component, if carried by the shear alone, would
span 3.2 cells at Ωt = 1. On the finest grid it spans 19.2 cells.
The circles around the 96-plane results indicate the half-step runs.
Their energies differ from the full-step values by less than one part
in 10⁸, too little to see here.

The difference relative to the finer energy drops from 11.74% to
2.55% with cooling and from 12.33% to 2.65% without cooling. Both
finest differences lie below the registered 5% limit. The finer result
is also the denominator in the time-step comparisons. At 144 planes
cooling lowers pressure by 8.44% and thickness by 1.82% relative to
the uncooled run. All tested times are at or before Ωt = 1.

<!-- replay: python3 refinement.py -->

All 137 samples in the original 17 runs repeat exactly.

| Case | Grid | RMS height | Mean pressure | Transverse energy | Heat removed |
| --- | ---: | ---: | ---: | ---: | ---: |
| cooled | 8² × 24 | 0.8586228 | 0.3433673 | 9.11745e-08 | 1.2889 |
| cooled | 16² × 48 | 0.8585926 | 0.3433421 | 2.3695e-07 | 1.2888 |
| cooled | 24² × 72 | 0.8584884 | 0.3433617 | 2.68476e-07 | 1.2888 |
| cooled | 32² × 96 | 0.8584412 | 0.3433715 | 2.789e-07 | 1.2888 |
| cooled | 48² × 144 | 0.8584039 | 0.3433795 | 2.86203e-07 | 1.2888 |
| cooled-half | 32² × 96 | 0.8584412 | 0.3433715 | 2.789e-07 | 1.2888 |
| adiabatic | 8² × 24 | 0.8747074 | 0.3749901 | 8.80372e-08 | 0 |
| adiabatic | 16² × 48 | 0.8745495 | 0.3749978 | 2.34032e-07 | 0 |
| adiabatic | 24² × 72 | 0.8744401 | 0.3750218 | 2.66938e-07 | 0 |
| adiabatic | 32² × 96 | 0.8743909 | 0.3750334 | 2.77821e-07 | 0 |
| adiabatic | 48² × 144 | 0.8743503 | 0.3750433 | 2.85381e-07 | 0 |
| adiabatic-half | 32² × 96 | 0.8743909 | 0.3750334 | 2.77821e-07 | 0 |

| Case | Energy 48 to 72 | Energy 96 to 144 | Half-step energy | Half-step pressure | Half-step height |
| --- | ---: | ---: | ---: | ---: | ---: |
| cooled | 11.7424% | 2.5519% | 8.13e-07% | 2.7e-07% | 4.17e-07% |
| adiabatic | 12.3272% | 2.6493% | 6.94e-07% | 4.8e-10% | 8.01e-11% |

Conserved residual 7.105e-15
Energy residual 7.105e-15
Vertical flux error 1.102e-14
Centred h div B 8.077e-18
Peak face h div B 0.0001214
Relative RMS face error 0.000605
Gravity work identity 6.129e-12
All short three-dimensional refinement checks pass.

The [integrated build](rows/integrated/manifest.json) at be1451ec
changed periodic dissipation. All original samples and cell payloads
were checked against 506fa3d7 before the new runs. The [eight additional
cases](rows/refinement/manifest.json) at 1a5f3bd0 use the same solver
with extra driver options. Their six source controls and MPI layout
test pass. Independent reconstruction of the eight endpoints gave
a largest absolute difference of 5.30 × 10⁻¹³ in the quantities
checked. Use `python3 -B refinement.py` to replay the checks and
`python3 -B plot_refinement.py` to redraw the figure. The driver
accepts `cooled` and `adiabatic` for the extra 72 and 144 plane cases,
and `cooled-half` and `adiabatic-half` for the 96-plane time checks.

The [induction update](rows/induction/manifest.json) at 22cb6fc6
changed the electric field in the periodic solver. We repeated all
17 original cases on this build. The 137 samples match exactly on
all three builds. The [integrated reference](rows/reference/manifest.json)
at 2ba5de8c repeats all 17 again after restoring the periodic reference.
For each endpoint, every byte from the mesh dimensions
through the work integrals and final cells agrees. The build identifiers
and file checksums differ. The [comparison record](rows/reference/states.json)
links each physical state to all four checkpoint digests.
To reconstruct it with NumPy, supply four directories of sealed
`CASEn.bin` files in revision order.

```sh
python3 -B fields.py --compare 506fa3d7 be1451ec 22cb6fc6 2ba5de8c
```

## Stopped run and replay

The [first version](rows/first/manifest.json) stopped its
[24-plane channel](rows/first/cases/channel24.txt) on the face CFL
bound. A [diagnostic at half steps](rows/first/cases/half24.txt)
finished. A linear wall trace can give nearly zero density even at
a finite contrast. Continuing log density over the last half cell
removes this problem. All 17 cases were rerun with the original steps
at 506fa3d7, including the 24-plane channel. Neither the CFL bound nor
the physical limits changed.

Use `python3 -B controls.py` and `python3 -B check.py` to replay the
controls and all evolutions. The checks include both manifests and the
first stopping record. `python3 -B test_check.py` exercises corrupted
evidence. With Matplotlib and NumPy, `python3 -B plot.py` redraws the
figure from the histories and [plane averages](rows/profiles.json).

Build with `cargo build --locked --release -p mhd-vector-pot --example stratified-disc`.
Run from the repository root. End times are given in quarter ticks.
For example, `target/release/examples/stratified-disc channel 96 2 8 - channel96.bin`
runs the finest channel through Ωt = 2. Run the independent controls
with `cargo test --locked --release -p mhd-vector-pot --test stratified_disc`.
The [state check](fields.py) reads sealed endpoint files named by case
and resolution. It reconstructs the curl, energy, pressure, scale height
and gravity by a direct sum over every pair of planes. The maximum absolute
difference over the recorded endpoints was 2.63e-12. The raw checkpoints
stay outside the public archive. Their fingerprints include the original
source and executable. `python3 -B fields.py DIRECTORY profiles.json`
requires these original endpoints to match the published hashes.
