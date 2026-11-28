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
