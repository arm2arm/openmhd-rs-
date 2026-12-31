# Long binding and spectral force on moving magnetic cells

**Differentiating the long binding under rigid translation does not
close the work balance.** On the original 27-cell, 27-particle
first step, the long gas self residual is +2.41938e−11. The
difference between spectral and binding-gradient work is −1.14136e−13,
or −0.47% of that residual. The larger effect is that the gas
momentum used by the kicks and the motion of the Voronoi centroids
differ. The widths and masses also change. The spectral gather
conserves momentum in these controls. The alternative gradient of
the gas–particle binding gives a measurable net force.

## What was compared

The [registration](PROTOCOL.md) uses both kick boundaries of the four
[existing full-law traces](../short/RESULTS.md), all with the same
four-step Einstein–de Sitter clock. Only the first interval enters,
from a = 0.25 to 0.25003052316719754, drift D = 2.44162980e−4.
Gas and dark matter have 9n cells and 9d live points respectively
in a periodic unit cube, with three transverse planes per direction.
The binary64, γ = 5/3, transverse guide, G = 1, total mass 3/(8π),
gas fraction 0.16 and plane motion settings are unchanged. The
initial gas checkpoint digest at each n agrees across d.

The [independent calculation](planar.py) projects the compensated
Gaussian 30³ PM solve onto x. The uniform transverse gas source or
transverse gas target average removes nonaxial modes. It retains
the original 0.05 smoothing, CIC assignment, zero origin, background
subtraction and Nyquist convention. It compares the
[spectral gradient](../../../../../../crates/cosmology/src/mesh.rs)
with the derivative of the [deposited energy](../../../../../../crates/cosmology/src/mesh/energy.rs)
under translation of each individual row at fixed width and mass.
Neither is fed back. The derivative of gas self energy includes both
the source and target contributions. The cross term includes both
species' work. Point pairs and the short force stay outside this
partition.

## Finite changes

All values below are signed, integrated supercomoving box energies.
W is actual spectral kick work, B is mean scale factor times the
change in long binding, R = W + B, and ΔW is W minus the work of
the rigid binding gradient using the same two midpoint velocities.
Each row uses the same accepted states for both evaluations.

| Term | n, d | W | B | R | ΔW | ΔW/R |
|---|---|---:|---:|---:|---:|---:|
| Gas self | 3, 3 | +4.25757e−11 | −1.83819e−11 | +2.41938e−11 | −1.14136e−13 | −0.47% |
| Gas self | 3, 15 | +4.25758e−11 | −1.83820e−11 | +2.41938e−11 | −1.14136e−13 | −0.47% |
| Gas self | 6, 3 | +8.05002e−11 | −7.71442e−11 | +3.35603e−12 | −2.90003e−13 | −8.64% |
| Gas self | 6, 15 | +8.05003e−11 | −7.71443e−11 | +3.35601e−12 | −2.90004e−13 | −8.64% |
| Cross | 3, 3 | +8.25411e−11 | −4.71996e−11 | +3.53414e−11 | +2.83929e−13 | +0.80% |
| Cross | 3, 15 | +1.40816e−10 | −5.52194e−11 | +8.55964e−11 | −4.51769e−13 | −0.53% |
| Cross | 6, 3 | +1.69866e−10 | −1.64925e−10 | +4.94119e−12 | −2.42008e−13 | −4.90% |
| Cross | 6, 15 | +1.86655e−10 | −1.78717e−10 | +7.93816e−12 | −6.76238e−13 | −8.52% |

With the binding gradient, R would become R − ΔW on each fixed
trajectory. Its magnitude increases in seven of the eight rows.
The [signed changes with d](changes.json) show that the long cross
residual increases by +5.02550e−11 on three planes and +2.99696e−12
on six. The corresponding changes in ΔW have the opposite sign,
−7.35698e−13 and −4.34230e−13. Gas self changes by at most 3.03e−17.

## What accounts for R beyond ΔW

The [reader](long_work.py) integrates the exact derivatives along
the straight segment between the archived states, with breaks at
CIC knots. This choice defines the split among translation, width
and mass. It does not reconstruct the hydrodynamic trajectory
between endpoints. Kinematics compares the rigid-gradient kicks
to the endpoint mean force times measured centroid and point
displacements, scaled by the mean scale factor. Gradient is the
remaining change from integrating that force along the segment.
Add these four columns and ΔW to recover R.

| Term | n, d | Kinematics | Mass | Width | Gradient |
|---|---|---:|---:|---:|---:|
| Gas self | 3, 3 | +3.20154e−11 | +1.27515e−12 | −8.98262e−12 | −1.23e−21 |
| Gas self | 3, 15 | +3.20155e−11 | +1.27513e−12 | −8.98264e−12 | −1.23e−21 |
| Gas self | 6, 3 | +2.01922e−11 | −1.05074e−11 | −6.03883e−12 | −3.61e−20 |
| Gas self | 6, 15 | +2.01923e−11 | −1.05074e−11 | −6.03884e−12 | −3.61e−20 |
| Cross | 3, 3 | +6.16874e−11 | +4.40728e−12 | −3.10372e−11 | +3.62e−21 |
| Cross | 3, 15 | +1.05942e−10 | +3.81561e−12 | −2.37094e−11 | −4.79e−22 |
| Cross | 6, 3 | +4.26406e−11 | −2.21689e−11 | −1.52885e−11 | +4.27e−19 |
| Cross | 6, 15 | +4.68196e−11 | −2.43254e−11 | −1.38798e−11 | −2.76e−20 |

The smaller six-plane gas self residual depends on cancellation.
Mass and width together offset 82% of its kinematic term. Removing
a single large term would disturb the balance.

## Why the centroids matter

The [follow-up](CENTROIDS.md) was registered after the preceding
measurements. The [motion implementation](../../../../../../crates/mhd-vector-pot/src/moving3/fluid_motion.rs)
moves generator planes at their mean opening post-kick gas speed w.
Faces move at the average of adjacent generator speeds. Averaging the
two face speeds again gives the centroid velocity
(wᵢ₋₁ + 2wᵢ + wᵢ₊₁)/4. This multiplies the first mode by cos²(π/n).
The measured amplitude ratios are **0.25 at n = 3 and 0.75 at n = 6**
for both particle loads, within 4.33e−12 of the prediction. Maximum
displacement and width-change discrepancies are 1.51e−16 and
5.08e−17. This is a geometric property of these cells.

For the original gas self term the generator to centroid contribution
is +3.20233e−11, the change from generator to midpoint fluid speed
contributes −7.91e−15 and the kick clock contributes −5.52e−20.
For n = 6, d = 3 they are +2.01993e−11, −7.09e−15 and +4.20e−19.
Across all eight rows the largest absolute fluid and clock terms are
2.71e−14 and 1.22e−18 respectively. The [secondary measurements](motion/provenance.json)
recover the kinematic sums within 3.00e−21. The result isolates a
difference between bulk momentum and motion of finite volumes. It
does not make the centroid speed a physical substitute for the fluid
speed, and the mass and width terms must be considered with it.

## Instantaneous checks and limitations

At the original opening boundary the gas self spectral power Σm qmid g
is +6.97428e−7. The rigid binding gradient gives +6.99297e−7. By
contrast, the binding rate along the measured segment per unit drift
is −3.01056e−7. At closure these values are +6.97480e−7, +6.99350e−7
and −3.01190e−7. Each [projection](rows/provenance.json) records the
corresponding powers, mass and width rates, gas and particle rates,
net forces and RMS differences at both endpoints. These powers have
no kick factor. The segment rates use measured finite displacements,
so they are directional derivatives, not a reconstruction of face fluxes.

The largest absolute spectral net force is 1.01e−19. The rigid gradient
of the cross binding gives net force magnitudes from 1.84e−6 to
7.37e−6, far above the 2e−11 limit required of the native force.
Its mass-weighted RMS difference relative to the spectral acceleration
is 2.19–3.40% on the cross terms, counting both species. A fixed
CIC grid can break continuous translation symmetry of the assignment
energy. The rigid derivative is diagnostic only. This experiment
does not test the [different moving-plane adjoint](../../../adjoint/RESULTS.md)
or the accuracy of either force against continuum gravity.

| Check over the four traces | Maximum absolute error, rounded up | Limit |
|---|---:|---:|
| Long binding against native PART | 1.41e−19 | 1e−14 |
| Species kick against native PART | 1.27e−24 | 1e−14 |
| Frozen particle gas gather | 2.92e−16 | 1e−11 |
| Rigid derivative against finite differences | 2.54e−14 | 1e−11 |
| Order four vs eight, component change | 1.97e−24 | 1e−14 |
| Integrated derivative vs ΔU | 8.63e−21 | 1e−14 |
| Sum vs native R | 5.44e−20 | 1e−14 |

The [replay guide](REPLAY.md) and receipts cover 17 separate verified
REANA workflows. The [seven primary tests](controls/provenance.json)
preceded the [four comparisons](rows/provenance.json). The [two
additional tests](motion-controls/provenance.json) preceded the
[four centroid checks](motion/provenance.json). The main comparison
`c2d30x-long1n3d3-n3d3.1` and its counterpart
`c2d30x-cent1n3d3-n3d3.1` use the same archived trace. Interrupted
uploads for the shape test and n = 6, d = 15 primary comparison were
completed under their original IDs before execution. Each job used
one CPU and thread, 1 GiB and a 300 s timeout. The projections used
62 or 86 solves including frozen loads, below 256. The centroid
checks added two solves each. The manifests include all workflow
IDs and input and output hashes. Sources were `744779848` and
`7632ad71d`. No new simulation or Rust build was needed.

The earlier **+1.30394e−10 four-step total** and its sign reversal on
refinement remain unresolved as convergence results. The present
comparison explains components of one interval on planar states.
It supplies no basis to modify the default solver, deposit a residual
as heat, release a nonlinear volume or accept C2 or C3.
