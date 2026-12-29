# Gas and gravitational energy close, but entropy decreases

The [registered test](PROTOCOL.md) used the same moving gas on
fixed cells with two energy source rules. The fully opened isolated
force includes the ambient gas, while the hydrodynamic faces remain
periodic. The signed face work closed the gas plus gravitational
energy budget below 5.50 × 10⁻¹² across all eight histories using it.
**The entropy fell on both grids.** The energy result alone gives
no reason to adopt this source for adiabatic collapse.

The [subsequent torque measurements](torque/RESULTS.md) use the
kinetic rule on the same initial conditions. A separate
[projected kick experiment](projected/RESULTS.md) changes the closing
impulse and measures its impact on the dynamics.

## Energy and heat

These are the positive-spin magnetic cases through t = 1/8.
The energy column gives the maximum absolute departure from initial
total energy. Entropy is Σm log(p/ρ^γ)/(γ−1) in the registered
units. The kick column isolates the entropy change at fixed mass
due to the closing energy partition after accounting for the
kinetic change. The last column is the minimum measured pressure.

| Work | Grid | Energy error | Δ entropy | From kicks | Minimum p |
| --- | ---: | ---: | ---: | ---: | ---: |
| Kinetic | 8³ | 0.00959122 | +0.041451 | 0 | 0.073383 |
| Face | 8³ | 1.015 × 10⁻¹³ | −0.062551 | −0.106193 | 0.064500 |
| Kinetic | 16³ | 0.00438094 | +0.031164 | 0 | 0.059607 |
| Face | 16³ | 5.494 × 10⁻¹² | −0.015338 | −0.048122 | 0.054862 |

Both positive-spin magnetic face runs lost entropy on all 32 steps.
The zero-field partners lost 0.063555 and 0.016075. On 16³ with
the field the closing correction removed 0.048122 in entropy
while the rest of the step sequence supplied about 0.032784.
The split gives each neighbour half of a signed energy transfer.
The local difference from a purely kinetic kick changes the thermal
energy, even when total energy is conserved. The decrease with
refinement on two small grids does not establish a converged rate.

## Magnetic torque and spin

For the fixed central cube, the table gives 100(j₁/j₀ − 1) with
j = Lz/M, and the difference in percentage points at fixed work rule.
The negative spin partners gave the same normalized signs.

| Work | Grid | No field | Bz = 1/8 | Field minus zero |
| --- | ---: | ---: | ---: | ---: |
| Kinetic | 8³ | +6.50316% | +6.02071% | −0.48245 |
| Kinetic | 16³ | +9.72914% | +9.49062% | −0.23852 |
| Face | 8³ | +6.25255% | +5.75534% | −0.49721 |
| Face | 16³ | +9.75944% | +9.51889% | −0.24056 |

The magnetic field reduced the gain in all eight pairs. On 16³
with face work the signed difference came from boundary transport
(−0.24887 points), internal lever arms (−0.00221), direct torque
(+0.00004) and the mass change (+0.01048). Boundary transport
includes gas motion. No mass flowed out of either polar face in
these magnetic runs.

The initial derivative of the Maxwell torque on the positive-spin
cube is −2.83993 × 10⁻⁵ from the continuum integral. The measured
first-step slopes were −2.5378 × 10⁻⁵ and −2.6252 × 10⁻⁵,
compared with midpoint quadrature of −2.2606 × 10⁻⁵ and
−2.7033 × 10⁻⁵. This separates initial magnetic traction from
the later gas and magnetic transport. The early torque and the
relative spin change have the same sign. The measured change
in specific angular momentum remains positive.

For the positive-spin face case at 16³ the final RMS of the cell
least-squares trace and of the arithmetic shared-face divergence
were each 9.236 × 10⁻⁴. The limited shared-face result was
1.477 × 10⁻³. All three diagnostics vanished with zero field.
These low-contrast fixed grids do not establish isolated gas
outflow, magnetic collapse, or the behaviour of changing Voronoi
faces.

## Evidence

The [65 REANA records](rows/provenance.json) include 19 individual
Rust tests on the Linux release at `13dc52b0b1`, 30 reader controls
and 16 complete histories. Each 16³ force call used 8,386,560
distinct pairs. The independent all-target endpoint sums and
intermediate probes differed by less than 2.38 × 10⁻¹⁴ in potential
and 2.18 × 10⁻¹⁴ in acceleration. The largest difference between
the pair energy and half the mass-weighted potential sum was
5.15 × 10⁻¹² or less. All registered accounting and symmetry checks
passed. There was no entropy acceptance threshold.

Run `python3 -B pairs.py rows | cmp - results.json` here to check
the [paired report](results.json) and prior periodic controls. The
individual reductions record digests of the solver, per-face and
work streams in the workflows. A new per-cell reduction needs those
native streams.
