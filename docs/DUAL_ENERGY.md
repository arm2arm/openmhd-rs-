# Opt-in dual energy for cold MHD flow

`--dual-energy-v1` selects `dual-energy-entropy-v1` in the 2.5D Heun driver
and in the 3D C03 projected-initial `evolve` driver. The method uses the
advected entropy function described by Springel (2010). The
MHD cold criterion, detector and constants below are project choices. Their
specific combination has no verified AREPO counterpart. [Springel (2010)](https://doi.org/10.1111/j.1365-2966.2009.15715.x)

## Transport and pressure closure

With the ideal-gas EOS and magnetic permeability set to one, each cell
carries $S=\int \rho A\,dV$ with $A=P/\rho^\gamma$. The initial value comes
from the recovered pressure. Each shared face transports $S$ with the gas
mass flux times the limited upwind trace of $A$, using the sign of that mass
flux. The two cells receive equal and opposite flux contributions.

Let $K=\rho|v|^2/2$, $M=|B|^2/2$, $e_E=E-(K+M)$ and
$e_S=(S/V)\rho^{\gamma-1}/(\gamma-1)$. The cell is cold when
$e_E < 0.1(K_w+M)$, where $K_w=\rho|v-w|^2/2$ and $w$ is the generator
velocity in the solver frame. The velocity difference is invariant under a
joint boost of gas and mesh. The entropy branch requires a cold cell, no
post-shock flag, a finite positive advected entropy and density, a finite
$e_S$, and $e_E\le e_S$. The last condition preserves heating resolved by the
energy update. This branch sets $E=e_S+(K+M)$. The other branch keeps $E$
and, when $P_E=(\gamma-1)e_E$ is finite and positive, sets
$S=VP_E\rho^{1-\gamma}$. Ordinary EOS recovery checks positivity after closure.

For each face with $(v_R-v_L)\cdot n<0$, the detector uses the pressure ratio
$P_{hi}/P_{lo}$ and the magnitude $|\Delta u|$ of the normal velocity jump.
The pressure estimate is $\mathcal M_p^2=1+(\gamma+1)(P_{hi}/P_{lo}-1)/(2\gamma)$.
The velocity estimate solves $|\Delta u|=2c_{lo}(\mathcal M_u-1/\mathcal M_u)/(\gamma+1)$,
where $c_{lo}^2=\gamma P_{lo}/\rho_{lo}$. Both Mach estimates must reach 1.1.
The high-pressure side receives the post-shock flag. The low-pressure side
receives a diagnostic pre-shock flag. These hydrodynamic jump estimates are
a local detector for the MHD update.

## Pressure consumers and Heun stages

The predictor starts from the accepted state and uses the old shock flags.
After reconstructing the trial magnetic field, it applies the closure before
primitive recovery and reevaluation of rates. The corrector starts from the
accepted state, averages the old and predictor rates, and applies the closure
using the union of both stages' shock flags. The corrected state supplies
the next step's accepted primitives. Rejected trials commit neither entropy
nor injection.

EOS recovery from resynchronized $E$ supplies the entropy pressure (to
floating-point precision) in entropy-branch cells and the energy pressure
in all other cells. The 3D compact face reconstruction and limited-linear
fallback use those recovered primitives, as does 2.5D primitive reconstruction
(`predict`). The resulting pressures enter the HLLD pressure-blend ratios,
Riemann flux and `max_speed`, and the cleaning CFL through $c_s^2=\gamma P/\rho$.
All ordinary pressure outputs use the recovered state. Opt-in diagnostics
can additionally report the pre-reset energy pressure and entropy pressure.

## Energy ledger and scope

Each closure reports the sum of the actual changes in integrated total
energy. The predictor injection affects predictor fluxes. Only corrector
injection accumulates in the accepted energy ledger. At either stage during
a step, the injection-corrected energy residual subtracts all prior accepted
injection and the current closure's injection from the raw residual, then
uses the original budget scale. Mass and momentum use their original budgets.
3D enforces the corrected budget during stage validation. 2.5D exposes stage
injections and cumulative accepted injection in its CSV and the corrected
endpoint budget in its summary.

Validation is scoped to fresh runs with periodic fixed or rigid geometry,
globally synchronized timesteps and binary64 arithmetic. The 2.5D path is
single-process and the 3D path supports shared-memory threads. The C03 flag
requires a single projected-initial `evolve` invocation. Checkpoints, resume
and MPI advancement are outside this version's supported scope. The 3D
solver also rejects velocity rebuilds while the switch is active.

The frozen campaign specifies the vortex endpoints, budget reporting and
old C03 limits, plus the paired Brio–Wu comparisons and switch-off byte checks.
[Dual-energy validation freeze](../benchmarks/m2/dual_energy/freeze_v1.json)
