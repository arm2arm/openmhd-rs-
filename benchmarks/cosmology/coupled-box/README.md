# Synchronized 3D gas and particle controls

These short experiments address the first two comparisons in
[the cosmology plan](../../../docs/ROADMAP.md#c2--gas-and-magnetic-fields-in-an-expanding-box).
They do not use matched nonlinear initial conditions. The separate
[C1 matched power and halo failures](../../../docs/C1_PERIODIC_DARK_MATTER.md)
remain open. This test has fixed comoving gas sites and zero magnetic
field. It does not qualify adaptive cells or mixed clocks.

## Protocol registered before evolution

Use f64, G = 1, unit periodic side length and one equal-mass particle
per initial gas cell. Put 16% of the mass in gas. Its cell centers are
at half indices in all axes. Start particles at integer indices before
displacing them. Both populations enter the same compensated TSC
particle mesh and reciprocal [Gaussian-split tree](../../../docs/C1_TREEPM.md).
Use comoving spline softening 1/16. Set θ = 0 for the fully opened
reference. Keep this softening fixed as the PM grid changes. A short
θ = 0.3 comparison also records actual grouped interactions. A zero
group count cannot establish multipole accuracy.

Use the 3D finite-volume Drift HLLD method with γ = 5/3 and no cooling.
Require the reconstructed field, vector potential and cleaning scalar
to stay zero. There is no magnetic accuracy claim. Both populations
receive the same kick factors before and after each simultaneous
hydro step and particle drift. Use the same
[supercomoving variables as the planar experiment](../planar-gas/README.md)
with comoving density, q = a v_pec, pressure a⁵P and dτ = dt/a².
The source kick uses ∫dt/a. Keep thermal energy unchanged in each kick.

For the periodic mesh potential, remove the zero mode and subtract the
entire diagonal of the deposited quadratic form, including all products
of a carrier's own stencil weights. Add the shifted short potential once.
Record this potential energy U and check it against half the sum of
mass times the corresponding per-carrier potential. The spectral force
need not be the exact position derivative of the discrete mesh energy.
Use the corrected Heun face transfers to measure gravitational work as
the mass crossing each face times the drop in aΦ averaged over the two
endpoints. Reconstruct the mass change of every gas cell from those
transfers. Compare the work to ΔE_gas without adding it a second time.
The raw energy defect for a step is

    Δ(E_gas + K_dm + a U) − (U_start + U_end) Δa / 2.

This is a numerical diagnostic. Do not repair it with a global offset.
Report the accumulated defect relative to initial gas energy and
retain the individual terms, including expansion work.

### Checks and stop conditions

First run formatting, strict Clippy and the release cosmology, periodic
box and coupled unit tests on REANA. Run each ready comparison in its
own workflow. Stop before the next phase on any failed check.

* Every run must have all finite diagnostics, positive density and
  pressure, a CFL ratio at most one, and all expected time samples.
  At every sample require fractional mass errors below 10⁻¹⁰ in each
  component. In box units require net force, total momentum and
  potential identity errors below 10⁻¹⁰. Require the sum over steps
  of the absolute cell mass reconstruction errors and of absolute
  kick work errors each below 10⁻¹⁰. Require the measured end-to-end
  energy change minus expansion work to agree with the step sum to
  10⁻¹¹. Repeat the offset and growing-mode midpoint restarts on a
  single thread after a four-thread start. Require identical final
  native checkpoint bytes and all subsequent CSV rows.
* Static controls have unit total mass and end at t = 0.04. Use 8³
  cells and 8³ particles. Require homogeneous maximum speed and
  acceleration below 10⁻¹⁰ and density and pressure drift below
  10⁻¹⁰ relative. Offset the particle and gas density modes in all
  three coordinates. Require a nonzero exchange (gas net force above
  10⁻⁷ initially), nonzero face transport and a cumulative raw energy
  defect below 0.1% of the initial gas energy at all outputs. Compare
  4, 8 and 16 steps at PM 32³ and 8 steps at PM 48³. Require changes
  in each component's final fundamental cosine amplitude below 0.1%
  from 8 to 16 steps and from 32³ to 48³ PM. Report coarse changes,
  face work mismatch and observed timestep order separately. Compare
  θ = 0.3 and zero at equal PM spacing and time with the same 0.1%
  amplitude limit.
* Then use Einstein–de Sitter expansion, H₀ = 1 and total mass 3/(8π),
  a = 1/4 to 5/16 in equal log intervals. Check homogeneous expansion
  with the same stationary bounds. For the growing mode set δ = 0.001
  cos(2πx), with the corresponding linear peculiar momentum. Use an
  exact cosine cell average for gas density and a sinusoidal
  displacement for dark matter. Compare each component's final
  amplitude divided by its own initial amplitude to a separate linear
  two-fluid integration. Require relative error below 2% and absolute
  phase shift below 0.02 radians in each component at both 8³ and
  16³. Test near-pressureless (sound speed 0.002) and adiabatic
  (0.12) gas separately. Require halving the step at 8³ to change
  both component amplitudes by less than 0.1%. Record the physical
  pressure scaling, expansion work and raw energy error. No nonlinear
  evolution follows from a pass here.

See [the case matrix](run_case.py) and [the driver](../../../crates/cosmology/examples/coupled-box.rs).
Use an empty working directory per run. Each produces `middle.chk`,
`end.chk` and a CSV time series on standard output. For example, with
the release example on the path

```sh
coupled-box --threads 4 offset 8 32 8 0 > steps.csv
coupled-box --threads 1 offset 8 32 8 0 resume middle.chk > resumed.csv
```

## Revision 2 after a CFL stop

On the first build `017de8dcdf` all six static controls passed. Six
expanding cases finished but the 16³ warm run at 16 intervals exceeded
the hydro CFL limit before step one. The [original verdict and
trace](../../../tests/reference/c2_coupled_box/017de8dcdf/original.json)
stay failed. The corresponding 8³ warm run used 95.6% of the limit.
Doubling the grid count per dimension halves the available time per step.

Before repeating, register 32 and 64 intervals for the 16³ warm case.
Apply the same growth, phase and 0.1% step-change limits to these.
Repeat the static offset signal at 16³ on PM 32³ at 8 and 16 steps
and PM 48³ at 8 steps. Retain the same static limits. Report the
change in the two work estimates separately from the acceptance tests.
Compare the original binary on these five new cases first. Repeat
the full amended matrix with the driver shared by the MPI executable.
