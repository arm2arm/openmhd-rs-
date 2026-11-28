# Magnetic and thermal energy on smooth moving cells

For a cell of volume \(V\), ideal-MHD units \(\mu_0=1\), and field \(B=\overline B+C(t)A\), its magnetic energy is \(E_B=V|B|^2/2\). Gas total-energy conservation alone does not measure the exchange between this field and internal energy. The accepted Heun step already records three per-cell changes. It first changes the geometry using the old potential, next advances the raw potential on the new geometry, then applies the screened correction. Their sum is the change in magnetic energy. [Finite Heun diagnostics S21 and S22](MOVING_MHD_STAGE_SPEC.md#10-distinct-errors-mean-failure-and-magneticthermal-transfers)

## Independent time quadrature

Write the instantaneous potential rate as \(f_{\rm raw}+z\), where \(z\) is the solution to the stage's screened rate equation. Differentiating \(V|B|^2/2\) gives three magnetic powers in code energy per unit time,

$$
P_G=\tfrac12\dot V|B|^2+V B\cdot\dot C A,\qquad
P_R=V B\cdot C f_{\rm raw},\qquad
P_P=V B\cdot C z .
$$

The RK4 time reference evaluates these expressions at its four independently rebuilt stages and integrates them with weights \(1,2,2,1\) times \(h/6\). Its equations evaluate the actual volume rate, differentiated curl, raw curl and screened correction at the corresponding geometry and state. These quadratures provide a same-spatial-discretization comparison to the finite Heun energy transfers. At fixed gas total energy and momentum any change in magnetic energy is offset by an opposite change in thermal energy.

## Registered measurements

Use 64 periodic cells, \(\gamma=5/3\), and \(T=1/32\). Run the weak force-free helix with initial continuum plasma beta 800 and the low-pressure Alfvén field with initial continuum beta 0.01, each with fixed, rigidly translating and smoothly deforming geometry. Use the existing generator trajectories, nonzero magnetic fields and initial gas states. Each of these six configurations has five Heun runs at 8, 16, 32, 64 and 128 steps and three independent RK4 power runs at 128, 256 and 512 steps. Give each trajectory its own REANA workflow, two threads, 8 GiB and a two-hour limit.

Retain each predictor and corrected Heun transfer per real owner and step. The preceding accepted state is the common base for both. Measure local S21 telescoping and S22 thermal balance using the recorded density, momenta, energy, field, volume and pressure. Record the signed and summed absolute transfers. Integrate only the corrected transfers for comparison with RK4. Keep individual RK4 solve residuals and independent integrated powers per owner in each of four equal time bins.

For each configuration normalize by its positive initial **discrete** magnetic energy. For each channel compare four matched bins and 64 owner identities. Report both the absolute signed sum of differences and the sum of their absolute values. The larger of the 128–256 and 256–512 RK4 differences in the latter norm must be at most \(10^{-5}\) of initial magnetic energy. The finest Heun excess must be at most \(10^{-3}\) in both norms. For physically active channels require the summed absolute error to decrease strictly at all four halvings. For the structurally zero geometric power on fixed or rigid translations require all measured geometric errors to be within \(256\epsilon_{64}\) of initial magnetic energy. Record each local budget defect and require the maximum normalized absolute residual below \(10^{-10}\), positive density and pressure, periodic gas budgets below \(10^{-10}\), mean-field error below \(10^{-9}\) of the configured field scale, and true solve residuals at most \(10^{-9}\). These temporal tests address six smooth paths. Independent spatial accuracy, topology-changing fluxes and the full moving-MHD benchmarks have their own gates.

## Geometric conservation at intermediate reference stages

The original 27-cell uniform-field control on source `7d2ddb5` failed the joint roundoff check on raw and projected magnetic energy transfer in REANA workflow `95bf25e7-b546-40e6-9165-11b2491ada8c`. The native process exited 101. The other 23 controls passed. The production campaign stopped before any of its 48 trajectories were released. [Original 24 results and workflow identities](results/m2c_energy_partition/7d2ddb5f3d/failure.json) · [Build logs, original stdout and stderr](results/m2c_energy_partition/7d2ddb5f3d/failed-controls.tar.gz)

The first classical RK4 midpoint evolves the extensive gas with a first-order estimate of the new cell volume. The magnetic and pressure operators see the actual rebuilt volume. A central Cartesian test cell deforms on all three axes, so its volume is proportional to the cube of the linear scale. The midpoint discrepancy is second order even though the final RK4 quadrature has higher order. This can perturb an initially uniform intensive state at intermediate evaluations.

The separately named `--partition rk4-gcl` integrates the extensive perturbation about the constant conserved box average. With gas vector $Q_i$, cell volume $V_i$ and fixed density vector $U_*=(\sum_i Q_i(0))/V_{\rm box}$, the stage equations are

$$
Z_i=Q_i-U_*V_i,\qquad \dot Z_i=\dot Q_i-U_*\dot V_i,\qquad
Q_i^{(s)}=Q_i^0+h\sum_j a_{sj}\dot Q_i^{(j)}
+U_*\left[V_i^{(s)}-V_i^0-h\sum_j a_{sj}\dot V_i^{(j)}\right].
$$

All cells use one $U_*$. The correction sums to zero in exact arithmetic in a closed periodic box. For a uniform gas it restores the uniform intensive state at each geometry. Magnetic potential, gauge and physical power formulas retain the original RK4 stage weights. The temporal benchmark remains reproducible through the original `--temporal rk4` and the earlier partition integrator through `--partition rk4`.

The revised prerequisite includes the same three-axis uniform transfer bounds, a direct legacy/balanced comparison, fixed-geometry identity, nonuniform cell-energy and global gas checks, and the full existing suite. Use the registered six configurations, step sizes, reference uncertainty and physical thresholds above. Only the balanced reference is eligible for this new comparison.

## Cell-transfer output prerequisite

Source `a83f25d` passed its 26 native regressions. Its balanced RK4 executable emitted the stage diagnostics and five complete cell states, but omitted the four time bins of integrated magnetic power. The writer selected only the original RK4 mode when publishing and clearing the bin accumulators. The archived stage rows and endpoint energies cannot reconstruct the three missing transfers.

The recorder revision publishes and resets the accumulators for both RK4 modes. Before releasing the remaining reference trajectories, exercise the actual command for each RK4 mode on the fixed 64-cell advection fixture at 128 steps on REANA. Each output must contain one finite three-channel integral per persistent owner in each of the four bins, all 128 stage rows and all five endpoint states. On this fixed geometry both quadratures must give the same printed rows. Run the same reader on the original balanced output and require rejection for missing bins.

Use the 30 original Heun trajectories for the six comparisons. Link each to its original compiler, executable and 26 passing controls. Link the 18 balanced references separately to the repaired compiler, executable and its own 26 passing controls. Verify that both source snapshots have identical Cargo inputs, Rust sources, case runner and build script apart from the single RK4 writer condition, and compare the fixed pilot before releasing the other 17 references. The two-hour limit, per-cell diagnostics, energy thresholds and time refinements apply to both generations.

### Original trajectory outputs

All 30 original Heun trajectories returned their per-cell energy records. Six balanced RK4 reference runs finished but omitted the 256 required cell-transfer bins. The other 12 allocated RK4 workspaces recorded zero starts. This left all six physical comparisons unresolved on the original build. The recording history preserves all 48 workflow identities and the six incomplete outputs. [Original controls](results/m2c_energy_partition/a83f25dfb3/results.json) · [Trajectory dispositions and hashes](results/m2c_energy_partition/a83f25dfb3/recording-history.json).

The 2,976 predictor and corrector stages across those 30 Heun trajectories retained positive gas density and pressure. The lowest density was 0.995590 and the lowest pressure was 0.00183784 in code units. The largest reported projection-solve residual was $1.00\times10^{-11}$ and the largest geometric-conservation residual was $2.51\times10^{-18}$. The per-cell energy comparison also requires the independent RK4 transfers. [Stage extrema and the 30 original workflow identities](results/m2c_energy_partition/a83f25dfb3/stage-extrema.json).
