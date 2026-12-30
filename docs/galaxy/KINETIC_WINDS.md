# Experimental kinetic winds

[`galaxy_ism::wind`](../../crates/galaxy-ism/src/wind.rs) adds an opt-in,
hydrodynamically coupled stellar feedback model. A share of the supernova
energy from smooth star formation pays for opposite impulses on two gas
cells. Both remain ordinary interacting gas. There is no new mass, period of
free flight or prescribed direction relative to a galaxy. This is a project
experiment with no physical calibration or claim of reproducing a published
wind prescription. Omitting `Wind` keeps the original thermal model.

## Partition before constructing the gas model

Use physical SI quantities in `f64`. The inputs to `Wind::new` are the energy
fraction $0 < f < 1$ and the desired mass loading $\eta > 0$, both finite
and dimensionless. Here $f$ denotes the wind fraction. The condensation
switch in the [two-phase source equations](ISM_STAR_FORMATION_SPEC.md#3-published-equation-to-code-map)
is independent of it.

Let $F$ be the gross mass formed in an accepted smooth source step, $\beta$
the fraction returned immediately and $L=(1-\beta)F$ the mass locked in
long-lived stars, all masses in kg. With the **original** parameters,
$u_{\rm SN}$ is the energy per returned kg and
$\epsilon=\beta u_{\rm SN}/(1-\beta)$ is the energy per locked kg
(`supernova_energy_per_star()`). The total available energy $Q=\epsilon L$
in J is divided once according to

$$
T_{\rm SN,th}=(1-f)T_{\rm SN},\qquad
Q_{\rm th}=\beta(1-f)u_{\rm SN} F,\qquad
C_{\rm earned}=f\epsilon L.
$$

The temperature conversion is linear. Reducing the temperature before
the solve changes the hot equilibrium, cooling, pressure and potentially
the mass formed. Keep the evaporation coefficient, cloud energy, return
fraction, formation time and threshold gas convention unchanged. Use the
reduced parameters throughout the thermal calculation, including any
cached pressure curve. The setup for a chosen cooling law and physical
density is

```rust
use galaxy_ism::{closure::Closure, wind::Wind};

let wind = Wind::new(fraction, loading)?;
let thermal = wind.thermal(original)?;
let threshold = thermal.threshold(&cooling)?;
let closure = Closure::new(thermal, threshold)?;
let equilibrium = closure.equilibrium(density, &cooling)?;
```

In the [full-rate closure](../../crates/galaxy-ism/src/closure.rs), write
$u_c$ for the cloud energy per kg, $u_4$ for the chosen ordinary gas energy
at $10^4$ K and $A_0$ for evaporation at the threshold. The reduced model
needs

$$
K=\beta(1-f)u_{\rm SN}-(1-\beta)u_c>0,\qquad
u_{h0}=u_c+\frac{(1-f)u_{\rm SN}}{1+A_0},\qquad
0<x_0=\frac{u_{h0}-u_4}{u_{h0}-u_c}<1.
$$

`thermal` checks the parameter bounds and requires a representable reduction.
The caller must find a unique threshold with the selected cooling backend.
It solves $\Lambda((1-x_0)\rho_{\rm th},u_{h0})=K x_0\rho_{\rm th}/t_0$
for the total gas density, using the net volumetric loss at the hot density.
Recompute equilibrium at each density to obtain the mixture pressure
$P=(5/3-1)\rho[(1-x)u_h+xu_c]$. Propagate failures of the threshold,
cooling or equilibrium calculation. The existing root search samples a
finite grid and can miss roots inside a bin.

**Pressure continuity and cloud formation have separate conditions.**
The existing source requires a hot phase of at least $10^5$ K for entry
and condensation. Reducing $T_{\rm SN}$ at fixed $A_0$ can leave a region
above the pressure threshold where ordinary gas cannot enter the two-phase
state. The density of the first stars must be measured with the runtime
guards in place.

## Earn, carry and spend energy

Use `wind.credit(original, outcome.expected)` after a successful
[`RandomStars` step](../../crates/galaxy-ism/src/stars.rs). This uses the
smooth $L$, including steps with no star particle. A deterministic source
can sum the accepted smooth packet masses instead. Zero locked mass earns
zero. A particle draw supplies no further feedback.

For two positive current gas masses $m_1,m_2$ in kg,
`wind.event_energy(original, m1 + m2)` returns the cost in J,

$$
E=(m_1+m_2)\frac{f\epsilon}{\eta}.
$$

The caller owns the local balance and the selection of pairs. Add the earned
credit once. If the balance is below $E$, leave the pair unchanged and carry
the full balance. Otherwise apply the impulse for exactly $E$ and debit $E$
only on success. Use current masses and velocities for each subsequent event.
Commit or roll back the source, paired changes and balance together.
Preserve unspent energy across restart and account for its transfer if cells
are remapped. A negative balance or a failed calculation cannot fund a kick.

For the smooth step let $Q_{\rm rad}$ be cooling minus heating, $U$ the
thermal energy of the gas and $C$ the stored credit. In J the ledger obeys

$$
\underbrace{\Delta U+Q_{\rm rad}+L u_c}_{Q_{\rm th}}
 +\underbrace{\Delta C+\sum_{\rm events}\Delta K_{\rm pair}}_{C_{\rm earned}}
 = Q .
$$

For the random-particle state replace $L u_c$ by the actual thermal energy
carried away by the particle (zero on a miss). Account for the inherited
stellar kinetic energy separately. The kinetic term above covers only the
paired impulses. Gas energy already includes the thermal part, and the
credit becomes gas kinetic energy only when spent.

Each event counts $m_1+m_2$ as kicked gas, so for fixed parameters the
cumulative event mass is $\eta[\sum L-\Delta C/(f\epsilon)]$ in a closed
account. The same gas can participate repeatedly or remain bound. Measure
outflow separately as mass crossing a specified surface, with a stated
velocity and escape criterion if claiming escape.

## Pair impulse

Pass `impulse` the masses, velocities in m/s, a nonzero separation in m
from the first cell to the second, and the funded energy in J. Use finite
inputs in one physical coordinate chart, including the appropriate periodic
image if needed. Let $\mathbf n$ be the normalized separation,
$u=(\mathbf v_2-\mathbf v_1)\cdot\mathbf n$ and
$\mu=m_1m_2/(m_1+m_2)$. Subtract the returned momentum $j\mathbf n$ from
the first cell and add it to the second. At fixed mass and thermal energy,
update each cell's total energy by its actual kinetic change. Do not add a
second copy of $E$. In exact arithmetic,

$$
\Delta K_{\rm pair}=u j+\frac{j^2}{2\mu}=E,\qquad
w=\sqrt{u^2+2E/\mu},\qquad
j=\begin{cases}
2E/(w+u) & u\ge0,\\
\mu(w-u) & u<0 .
\end{cases}
$$

These are equivalent forms of the positive root for $E>0$. The first
avoids cancellation when the pair is already separating. The final radial
speed is $w$. A common velocity boost cancels in $u$ and the two momenta
sum to their original value. The torque vanishes because the separation
and impulse are parallel in the chosen chart.

Exactly zero energy returns zero momentum even for an approaching pair.
For $u<0$ the positive-energy solution tends to an elastic reversal
$j\to-2\mu u$ as $E\to0^+$. The kernel refuses an approaching kick that
rounds to the reversal alone. In extreme frames subtraction of total
kinetic energies can lose precision. Check the actual state changes and
the work identity before accepting an event.

## Expanding gas on multiple ranks

The [distributed expanding box](COSMIC_MPI.md#paired-stellar-winds)
assigns the reserve to the owner of the moving cell. Every eligible
pair has a common priority on both owners. Mutually selected pairs
receive opposite impulses from the same [two-cell kernel](../../crates/galaxy-sim/src/system/wind.rs)
as the undivided model. The ordered pair rule and restart checks
are covered by the [comparison with serial winds](../../benchmarks/cosmology/wind-mpi/README.md).
The gas catalogue stays fixed in this path.

## Deterministic checks

The [source and pair tests](../../crates/galaxy-ism/tests/wind.rs) use the
galaxy ionized threshold convention with zero ultraviolet background at
redshift zero. They recompute the threshold for $f=0.1,0.25,0.5$ and sample
the pressure at $1,2,10,100,1000$ times each threshold. A separate $0.1$ Myr
step from equilibrium at ten times threshold with $f=0.25$, $\eta=2$
reconstructs the heat and credit, compares a draw with a miss and measures
the residual after one funded event. A diffuse gas control checks identical
cooling, no stars and no kick with zero opening credit. These values are
test inputs.

The mechanical checks use masses 2 and 6 kg and radial velocities
$-3,0,3$ m/s. Spending 12 J gives momenta of magnitude 12, 6 and 3 kg m/s
respectively. The tests repeat the calculation under a boost, check both
momenta and vary mass, speed and length scales independently. The
[unit tests](../../crates/galaxy-ism/src/wind.rs) cover zero work, cancellation
and invalid inputs. These checks alone cannot establish galactic mass loss,
spatial or temporal convergence, or any result for magnetized gas.

## Galaxy drivers and evidence

For an isolated disc, use separate output directories and repeat the same
wind settings at restart. A matched pair of short REANA commands is

```sh
cargo run --release --locked -p galaxy-sim --example galaxy -- barred 1 0.02 1 thermal 0 2 --sfr
cargo run --release --locked -p galaxy-sim --example galaxy -- barred 1 0.02 1 kinetic 0 2 --wind-fraction 0.25 --wind-loading 2
```

The two wind flags enable `feedback.tsv` automatically. It gives the
instantaneous rate in solar masses per year, smooth and sampled locked
masses, physical threshold, launch count, kicked mass and energy balances.
On the assembled mesh, active cells in stable ID order select the closest
affordable free face neighbour. Active partners contribute in proportion
to available energy. Each cell takes part in at most one pair per step.
Splitting divides reserves by mass and merging adds them. The MPI source
stage needs the full assembled gas on each rank.

The [MPI control](../../benchmarks/galaxy/wind-restart/README.md) compares one and
two ranks and a restart from two to three. The [rotating disc experiment](../../benchmarks/galaxy/stellar-winds/PROTOCOL.md)
compares measured vertical flow with the thermal control. The
[200 Myr isolated galaxy comparison](../../benchmarks/galaxy/wind-isolated/README.md)
reports star formation rates and tests for unbound outward gas at 20 and
200 kpc. For the expanding
case see [cosmological stars](COSMIC_STARS.md).
