# Isolated self-gravity and face work in a rotating magnetic cloud

Registered on 27 December 2026 UTC for [issue 15](https://github.com/arm2arm/openmhd-rs-/issues/15)
after the [periodic force comparison](../field/RESULTS.md). Test
whether the gas energy source can follow the same mass transfers
as the finite-volume update with the field active. Measure magnetic
braking independently of the change in core angular momentum.

## Physical cases

Keep the [rotating cloud](../field/PROTOCOL.md), in the same binary64
units. Use fixed Cartesian Voronoi cells in the periodic unit cube,
G = 1, scale factor and permeability one, γ = 5/3, initial pressure
0.1, background density one. Keep the eight-point quadrature of
the density excess 2 max(0, 1 − r²/R²)³ with R = 3/8 and r measured
from the box centre. Use the same velocity at the cell centroids,

    v = (s/2) max(0, 1 − r²/R²)² (−y, x, 0), s = ±1.

Run all combinations of spin, 8³ and 16³, vertical field 1/8
and zero, and the two gravity work rules below. Use 32 global
steps of 1/256 through time 1/8. Keep the earlier MHD fluxes,
mean field and vector potential methods. There is no cooling,
floor, change in gas EOS or local clock.

Use the [isolated reciprocal solver](../../../../crates/cosmology/src/split/tree/isolated.rs)
in physical coordinates at all gas centroids, θ = 0, one rank and
one summation lane. Use the same cubic spline softening on both
grids with ε = 1/16 and support 2.8 ε. Include the ambient mass,
no self-pairs, no mean subtraction and no images. The gas faces
remain periodic, including the seam. The potential of a mass
moving through the seam is evaluated at the two actual centres
in the finite cube. Track the associated work. This mixed boundary
experiment cannot establish escape, isolated gas flow in a vacuum
or the high-contrast barotropic collapse in the paper. It is
separate from the [Plummer sphere](../../collapse-initial/README.md).

## Two work rules

Both use the same opening and closing acceleration half kicks.
Use the old and new mass respectively. In `kinetic` both energy
increments are the exact changes in kinetic energy of the kicked
cells. In `face` keep the kinetic opening increment. Let m and m′
be the two mass vectors bracketing the Heun update. From the
isolated kernel K compute φ = K m and φ′ = K m′. The kernel is
symmetric and fixed during each transfer. With U = mᵀ K m / 2,

    U′ − U = (m′ − m)ᵀ (φ + φ′) / 2 .

For each oriented face with net mass F from i to j and mean
potentials ψ = (φ + φ′)/2, give each neighbour F(ψᵢ − ψⱼ)/2.
Use the signed integrated corrector transfer. Do not use absolute
exposure or just one Runge–Kutta stage. At the closing kick add
the resulting cell work less its opening increment. Require the
trial to remain admissible with the actual B. Report any pressure
or thermal changes introduced by this partition. Total energy
conservation cannot establish a correct entropy history.

## Independent checks

Keep the [surface budgets](../PROTOCOL.md) and [signed spin accounting](../SPIN_GRID.md).
Check all initial gas integrals and pressure within 10⁻¹⁴ absolute,
two-stage face transfers and exposure, both fixed boxes, the sphere,
all 33 frame times, cell and pair counts, conservation, positive
pressure and density. Check both spin signs. Require zero magnetic
energy, field and divergence in the zero-field partner. Report
least p/ρ^γ, integrated mass-weighted log entropy and step changes,
midplane field parity, RMS field components, the mean field,
cell least-squares and both arithmetic and limited shared-face
divergence measures. Keep the previous 10⁻¹⁰ budget limits.

Require exactly n(n−1)/2 direct pairs for n cells with no approximate
groups, and nonzero acceleration in a uniform finite cube. Check
net force, torque, U against Σmφ/2, the independent spline potential
and acceleration to 10⁻¹⁰ absolute. Reconstruct the direct field for
every target at the two endpoints. In between, use the lower corner,
lower central cell and three lower face centres, plus their inversions.
Check both kinetic increments, the local partition and the signed
work sum in each rule. Require individual and cumulative gas plus
potential energy defects below 10⁻¹⁰ in code units for the face rule.
Report the kinetic defects without this additional decision.

Pair initial gas states across work rules and initial hydrodynamic
integrals across fields. Require agreement of the spin-reflected core
ratios, signed specific spin terms, inward and outward mass, and
magnetic energy ratio where defined, to 10⁻¹⁰ absolute. Keep the
10⁻¹² and 2 × 10⁻¹² specific spin and difference closure bounds.
Report each work-rule difference and field contrast without imposing
an ordering on the results.

## Initial magnetic torque

The centred cube has half-width a = 1/8. The velocity is divergence
free there. For a uniform vertical guide, induction initially gives
∂ₜ B⊥ = Bz ∂z v⊥. On the vertical walls the isotropic part has
zero initial derivative and both transverse components start at
zero. The two horizontal faces therefore give the initial axial
torque derivative from Maxwell traction,

    −4 s a Bz²/R² ∫∫ (x²+y²) [1−(x²+y²+a²)/R²] dx dy .

Integrate from −a to a on both axes. The derivative is
−s 53/1866240 for Bz = 1/8 and zero for Bz = 0. Compare with
midpoint quadrature and the first-step change in torque, using
arithmetic mean face fields and the traction Bₙ B − |B|² n/2 on
all six sides. These differences are diagnostics. They separate
the torque of the sampled magnetic field from angular momentum
carried across the boundary by gas.

## Execution

Use one locked Linux release, offline, with LTO off and 16 codegen
units. Require formatting and strict Clippy. Check the original
field report before new evolutions. Run both new library kick tests,
the gas-blob, surface and isolated driver tests, the Surface, Spin,
SpinGrid, Field, Isolated and paired reader controls separately on
REANA. Stage Python modules flat. Use one CPU and thread per job
including Rayon, the Rust harness, BLAS and OpenMP. Use 1 GiB for
Python tests, 2 GiB for Rust tests and 6 GiB per evolution including
its independent reduction. Launch all ready cases concurrently.
Use RULE in kinetic and face, SEED in guide and zero, SPIN in plus
and minus, N in 8 and 16. Keep hashes, commands, receipts and
failures, including native files in the individual workflows.

~~~sh
./solver TEST --exact --nocapture
python3 -B test_MODULE.py CLASS.test_NAME -v
timeout 900 ./solver --isolated RULE SEED SPIN N --surface record.faces --work work.txt > solver.txt
timeout 900 python3 -B isolated.py RULE SEED SPIN N solver.txt record.faces work.txt
~~~
