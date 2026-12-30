# Where the gas-only shock gains excess entropy

**The central cells retain too little mass for their measured volumes.**
At two shock spacings their density is 7.43% low on the original mesh
and 7.84% low on the quieter mesh. Pressure is only 0.93% and 0.53% low.
Integrating the exact planar states on the moving cells resolves the
[earlier ambiguity](../entropy/AVERAGES.md) about partially shocked cells.
The largest density shortfall occurs when the shock has travelled just
over half a spacing. The shared face fluxes account for most of the
mass error at two spacings.

**None of the three interventions passed** the [registered test](PROTOCOL.md)
on either mesh. Exact initial averages and aligning the central faces
both increased the final error. Correcting the first pressure impulse
helped on every tile, by just 0.26–2.46%. We kept the solver unchanged.

![Density bias and mean absolute log entropy error against shock travel on each of the 24 runs](trajectory.png)

## Changes within the first spacing

The analytic shocks travel out from x = 3 at speed s = 0.86851709.
Behind them the gas rests at density 2.15138782 and pressure 2.46851709.
At each accepted gas endpoint we compare with conserved quantities
integrated over the same moving Voronoi cells. The entropy error is
L = ln(p/pᵣ) − γ ln(ρ/ρᵣ), with pressure and density recovered from
those integrals for the reference. The mean absolute error (MAE) takes
|L| before averaging over the 128 initially nearest labels per tile.
For example, after the first original gas step the signed mean is
−0.00768 and the MAE is 0.06457. At two spacings every nearest
reference cell lies fully behind the shock.

Across the 24 trajectories the most negative mean density biases range
from −14.94% to −11.41%, at s t/h between 0.510 and 0.574. On the two
original trajectories averaged over seeds, L MAE rises from 0.01942
and 0.01727 at the first endpoints past 0.3 spacing to 0.11580 and
0.13125 past 0.6 spacing. By one spacing the errors are 0.11953 and
0.13069. Density and pressure subsequently oscillate while the mean
entropy error changes little.

## What changes with the initial state or first pressure?

All rows average three independent tiles equally. The last two columns
are signed means of cell-relative errors at the first gas endpoint
with s t/h ≥ 2. The clocks can differ between rows.

| Mesh | Run | L MAE at input | First step | Two spacings | Density | Pressure |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| ±0.20 h | Original | 0.07779 | 0.06457 | 0.11933 | −7.43% | −0.93% |
| | Average | 0 | 0.02500 | 0.12763 | −7.93% | −1.03% |
| | Mirror | 0 | 0.00973 | 0.13374 | −8.47% | −1.36% |
| | Impulse | 0 | 0.00608 | 0.13322 | −8.44% | −1.37% |
| ±0.02 h | Original | 0.00960 | 0.01048 | 0.13084 | −7.84% | −0.53% |
| | Average | 0 | 0.01157 | 0.13152 | −7.90% | −0.56% |
| | Mirror | 0 | 0.01237 | 0.13281 | −7.73% | −0.13% |
| | Impulse | 0 | 0.00709 | 0.12982 | −7.60% | −0.18% |

* **Average** replaces centroid sampling by the integrated initial
  momentum, including the periodic seam. Mass, total energy and sites
  are unchanged. This removes the initial kinetic and thermal partition
  error. Nevertheless the two-spacing MAE increases by 6.50–7.27% on
  the original mesh and 0.39–0.64% on the quiet mesh.
* **Mirror** reflects the right half onto the left, aligning faces with
  the midplane and also changing surrounding geometry. MAE increases
  by 10.55–13.94% and 1.38–1.61% relative to original.
* **Impulse** starts from identical mirrored bytes. HLLC gives initial
  area-averaged central pressures of 2.60571 and 2.58856, high by 5.56%
  and 4.86%. Only the old-mesh half of the first shared central flux
  receives the exact stationary shock pressure. Both neighbours get
  opposite impulses. The ordinary flux resumes at the new-mesh stage.
  Compared with mirror, MAE falls by 0.26–0.58% and 1.97–2.46%.

The mirrored pairs had identical first step lengths and cell geometry.
In the units of the next table, the first signed inward momentum error
moves from −0.01385 to −0.00773 and from −0.03010 to −0.01913.
Thermal excess falls from +0.01325 to +0.00836 and from +0.02314 to
+0.01622. Kinetic energy increases by the same amounts to rounding.
The total energy errors stay at +0.00175 and +0.00318. This checks
an impulse specific to this known jump.

![Mean absolute error and tile range across four initial column pairs at two spacings](endpoints.png)

All 18 tile comparisons missed the required 20% nearest-pair improvement.
All stayed within the 0.005 penalty allowed for the three adjacent pairs
combined. The largest increase there was 0.000316.

## Where the signed errors enter

For each original run this is the mean cumulative error of the nearest
cells at two spacings. Units are incident density, unit speed and one
nominal volume h³. Positive inward momentum points along each cell's
initial stream. Mass here is an integrated difference divided by h³,
whereas density above uses each individual cell's exact mass as divisor.

| Mesh | Quantity | Initial | Old faces | New faces | Volume correction | Integration | Final |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ±0.20 h | Mass | 0 | −0.03742 | −0.02801 | −0.00015 | −0.00149 | −0.06708 |
| | Inward momentum | +0.08398 | −0.02301 | −0.05283 | −0.00057 | +0.00506 | +0.01264 |
| | Total energy | 0 | −0.01142 | +0.00195 | −0.00030 | −0.00302 | −0.01280 |
| | Kinetic | +0.07639 | −0.04839 | −0.02919 | −0.00029 | +0.00293 | +0.00145 |
| | Thermal | −0.07639 | +0.03697 | +0.03114 | −0.00002 | −0.00595 | −0.01425 |
| ±0.02 h | Mass | 0 | −0.03313 | −0.03535 | +0.00001 | +0.00322 | −0.06524 |
| | Inward momentum | +0.00883 | −0.03181 | −0.04108 | 0 | +0.06724 | +0.00318 |
| | Total energy | 0 | −0.00030 | −0.01370 | +0.00001 | +0.00646 | −0.00753 |
| | Kinetic | +0.00875 | −0.05406 | −0.01336 | 0 | +0.05870 | +0.00002 |
| | Thermal | −0.00875 | +0.05377 | −0.00034 | +0.00002 | −0.05225 | −0.00755 |

The face columns subtract instantaneous planar fluxes integrated on
the actual old and new faces. The volume correction uses the predicted
donor state. Integration accounts for the difference between the two
reference flux samples and the exact change in cell integrals. It
includes changes in face geometry and time quadrature. This term
cancels much of the apparent momentum and thermal error on the quiet
mesh. Assigning all those errors to the flux solver alone would be
misleading. Inter-step changes round to zero. See the [replay guide](REPRODUCE.md)
for the energy decomposition, separate volume residual and checks.

![Signed contributions to the nearest cells’ mass and thermal energy errors on both original meshes](balances.png)

## Decision and scope

The next comparison should isolate mass transfer across the boundary
of the nearest pair during s t/h = 0.3–0.65. Keep the recorded face
geometry, speeds and times fixed. Compare HLLC with an exact gas
Riemann solve on the same reconstructed states, then vary the states
separately. Check the net exchange with the next pair and all other
neighbours before trying a change in a live evolution.

This short N = 96 gas-only control cannot establish a convergence
order or explain every magnetic discrepancy. The [undamped failures](../README.md#six-archive-comparisons-failed)
and [strong-field limit](../../DAMPING.md) remain. No magnetic force,
heating or damping was active here.
