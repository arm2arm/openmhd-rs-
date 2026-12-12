# Planar moving gas and collisionless matter

Experimental extension to the [50 Mpc/h square](../planar/README.md).
The scientific target is an evolving, non-radiative gas control with
actual changing Voronoi connectivity, Lloyd motion and insertion.
It is separate from the 3D matched-box and MHD qualifications.

## Pre-run protocol

* Use the same periodic growing-mode realization, redshift 49 to 0,
  64² initial gas sites and 64² collisionless particles. Split each
  original column into 16% gas and 84% dark matter at fixed total mass.
  Initialize each gas cell with the original specific momentum and
  uniform entropy. Use γ = 5/3, initial mean-density physical sound
  speed 15 km/s, H0 = G = 1 in the preceding units. No cooling, magnetic
  field, star formation, subcycling or short-range tree force.
* Use [supercomoving variables](https://arxiv.org/abs/astro-ph/9710119)
  with dτ = dt/a², q = a v_pec, density a³ρ and pressure a⁵P. For this
  γ, adiabatic uniform expansion is stationary in these variables.
  Gas column volume equals L times polygon area. The common PM solve
  deposits gas at cell centroids and particles at their positions.
  Apply the same CIC gather and kick integral to both components. The
  gas energy kick adds the exact change in kinetic energy at fixed mass.
* First-order ALE HLL with zero magnetic field, one shared flux per
  face, maximum face Courant sum 0.85 and maximum Δ ln a = 0.02.
  Adjust the analytic normal speed on old faces by solving a periodic
  graph Laplacian for the actual area changes. The correction retains
  pair antisymmetry. Reject steps with invalid states or excessive
  residuals. Use one simultaneous [predictive Lloyd correction](https://arxiv.org/abs/1503.07868)
  at the advected endpoints, capped at half the local sound speed.
* At output indices 16–68 every fourth epoch, mark cells above four times
  the mean gas density and 0.75 times the initial gas mass per cell.
  Select nonadjacent parents in descending density times mass order,
  breaking ties by persistent ID, at most N_initial/64. Keep the parent
  site and insert at 70% of the way to its farthest vertex. Clip each
  new polygon against every possible old donor in a periodic chart.
  Transfer each overlapping fraction of the donor's full conserved
  vector once and check coverage on both sides. No deletions.
* REANA preflight checks geometry equivalence, translating uniform
  gas, Lloyd centering, periodic remap and the joint PM kick. Then run
  a 16² uniform control, a 32² long wave and an adaptive 32² pilot.
  Require no uniform density change above 10⁻⁸, linear growth within
  10% for both components, positive densities and pressures, motion
  and at least one insertion in the nonlinear pilot. Require maximum
  relative area residuals below 10⁻⁸ and mass, momentum and gas energy
  accounting below 10⁻⁹. Compare a 64² adaptive run with the same
  motion at fixed count and the adaptive run at halved step cap.
  Report density sensitivity. Only demonstrate refinement on a run
  where the split count rises and the post-insertion fluxes evolve.
* The gas energy check covers hydro, remap and measured kick work.
  Gravitational potential energy, work associated with fluxes crossing
  the potential gradient, and a converged shock reference remain open.
  A globally conserved gas-plus-gravitational energy is not inferred.

## Results on 12 December 2026

All six [REANA controls and runs](../../../tests/reference/c1_planar_gas/940690b03e/report.json)
passed on source `940690b03e`. The 16² uniform test kept density uniform
to 2.22 × 10⁻¹⁶. The 32² growing mode reached 0.009844 in dark matter
and 0.009749 in gas for a 0.010000 target. The nonlinear 32² pilot
grew from 1,024 to 1,216 cells.

[![Simulated dark matter and moving gas cells at two epochs](../../../docs/images/c1_gas_20261212/evolution.png)](../../../docs/images/c1_gas_20261212/gas.mp4)

[Movie with 73 measured epochs](../../../docs/images/c1_gas_20261212/gas.mp4) ·
[Final snapshot](../../../docs/images/c1_gas_20261212/gas.png)

The initial gas and dark matter use the same positions and growing
mode as the collisionless control. All three 64² runs keep 4,096
dark-matter particles. In the primary run the first insertion occurs
at z = 6.37. The RMS minimum-image displacement of the original sites
at z = 0 is 7.727 Mpc/h. The mean per-step RMS distance from generator
to centroid in units of √area fell slightly with the Lloyd correction,
from 0.126689 to 0.126348. The correction does not always improve this
measure, including on the linear wave.

| Gas scheme | Δ ln a cap | Accepted steps | Retries | Final cells | Final peak / gas mean | Gas mode change | DM mode change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed count with Lloyd motion | 0.02 | 820 | 0 | 4,096 | 114.95 | 1.131% | 0.1212% |
| Insertion with Lloyd motion | 0.02 | 982 | 10 | 4,918 | 138.57 | Reference | Reference |
| Insertion with Lloyd motion | 0.01 | 1,091 | 13 | 4,920 | 138.59 | 0.0301% | 0.0145% |

Mode changes compare complex density-contrast amplitudes by relative
L2 norm after depositing both runs on the same 64² CIC grid at z = 0.
The retained frequencies satisfy 0 < |n| ≤ 8, wavelengths ≥ 6.25 Mpc/h.
Halving the cap leaves many steps limited by the face Courant condition.
This is a sensitivity check. It cannot establish the convergence order.

![Mesh comparison at fixed coordinates and density scale](../../../docs/images/c1_gas_20261212/refinement.png)

The detail covers 2 × 2 comoving (Mpc/h)² centered on (21.5, 39.5),
selected by rounding the primary run's final peak cell centroid to
the nearest half Mpc/h. Counting generator positions inside that
square gives 271, 629 and 630 respectively. The middle panel has 417
new generators in the window, with the original generators free to
move in or out. Median √area falls from 118 to 77 comoving kpc/h.
The outlines use the saved Voronoi vertices. Pink points indicate
gas generators added during evolution. They carry finite-volume
cells. The common gravitational grid spacing remains **781.25 kpc/h**.
The collapse is a synthetic, translation-invariant planar test.

Maximum errors in the primary run were 2.62 × 10⁻¹⁴ for species mass,
5.31 × 10⁻¹⁷ for total canonical momentum normalized by initial mass
times box length in code units, and 5.86 × 10⁻¹⁵ for gas energy after
subtracting the measured kick work. Area residuals were at most
2.00 × 10⁻¹⁰ and remap coverage errors at most 4.55 × 10⁻¹³.
The runs use synchronized steps and zero magnetic field. The energy,
shock, resolution and three-dimensional qualifications above remain open.

## Reproduce the plots

From the repository root with Python, Matplotlib and NumPy installed,
use the retained samples and the recorded input hashes in the report.

```sh
base=benchmarks/cosmology/planar-gas
archive=tests/reference/c1_planar_gas/940690b03e
python3 "$base/plot_gas.py" "$archive" output
python3 "$base/compare_mesh.py" "$archive" output
```

With a full workflow download, `review_gas.py WORKFLOW_ROOT --archive DIR`
checks input and output hashes, all polygons, cell lineage, every step
ledger and the controls. This also needs SciPy. Pass
`--full-stream WORKFLOW_ROOT/gas-adaptive/state/outputs/frames.gz`
to `plot_gas.py` with FFmpeg to reproduce the movie. Only five adaptive
epochs, both comparison endpoints and all six ledgers are retained here.

[Two-node MPI measurements, rank checks and reproduction](slurm/README.md)
cover the same initial conditions with distributed gas face solves
and polygon clipping at 96 cores.
