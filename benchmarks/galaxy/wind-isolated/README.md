# Star formation and gas escape over 200 Myr

**No unbound outward gas was detected in the 20 or 200 kpc shells.**
The wind run did produce short-lived escape candidates closer to the
disk. Its mean net star formation rate was 7.24 solar masses per year,
28.3% higher than in the matched thermal control.

[Protocol](PROTOCOL.md) · [Results](summary.json) · [REANA records](rows/workflows.json) · [Reproduction](REPRODUCE.md)

![Net star formation, cumulative launches, gross outward flux and outward gas above local escape speed in two isolated disks over 200 Myr](comparison.png)

## Two runs of the same initial galaxy

On 26 December 2026 two REANA workflows each evolved 519 steps with
the same executable, two MPI ranks and four Rayon workers per rank.
The initial matter records were byte-identical. Both runs started with
255,000 particles and 47,707 gas cells, including the surrounding medium.
The isolated, nonmagnetic [model](../../../crates/galaxy-sim/src/models.rs)
has an 8 billion solar mass gas disk, live stars and a live dark halo
truncated at 200 kpc. Both runs used full gravity and mesh adaptation.

| Quantity | Wind | Thermal control |
|---|---:|---:|
| Net SFR over 0–50 Myr, M☉/yr | 8.89 | 6.43 |
| 50–100 Myr | 7.38 | 5.74 |
| 100–150 Myr | 6.78 | 5.44 |
| 150–200 Myr | 5.93 | 4.97 |
| **Mean net SFR over 200 Myr, M☉/yr** | **7.24** | **5.64** |
| Instantaneous net SFR at 200 Myr, M☉/yr | 5.62 | 4.81 |
| Expected locked stellar mass, 10⁹ M☉ | 1.449 | 1.129 |
| Drawn young stellar mass, 10⁹ M☉ | 1.463 | 1.135 |
| Gas mass summed over launches, 10⁹ M☉ | 0.507 | 0 |
| Paired launch events | 1,206 | 0 |
| Refused cell source updates | 14 | 1 |

The rate averages use the smooth expected increase in long-lived stellar
mass. The instantaneous rate uses the cold gas at the sample time. The
randomly drawn star particles track a separate realization.

The wind model reserves 25% of the original supernova energy. Its target
loading of 2 sets the cost of a launch. The measured cumulative launch
mass divided by expected locked stellar mass reached **0.350**. At
200 Myr only 17.50% of the earned credit had been spent. A cell must
have enough local credit with an eligible neighbour to fund both gas
masses. The same gas can participate again.

The reduced thermal budget also lowered the model's density threshold
from 2.867 × 10⁻²² to 1.080 × 10⁻²² kg/m³. The SFR difference was already
present in the first 5 Myr (16.17 versus 9.83 M☉/yr). Launches first
appeared in the 25 Myr sample. This comparison cannot isolate a causal
effect of the kicks on star formation.

## What moved outward

The [measurement](measure.py) uses the old stellar disk and bulge as the
reference frame. The shell estimates sum mass times radial speed divided
by shell thickness, integrated at 5 Myr intervals. The unbound subset
requires outward motion and positive specific kinetic plus gravitational
energy in the instantaneous spherical potential of all simulated matter.

| Mean flow in M☉/yr | Wind | Thermal control |
|---|---:|---:|
| Away from the disk plane, 1–3 kpc above or below it | 0.07065 | 0.000083 |
| Above local escape speed in that flow | 0.001275 | 0 |
| Outward through 15–25 kpc | 0.02329 | 0.02410 |
| Inward through 15–25 kpc | 0.08214 | 0.08666 |
| Outward through 180–220 kpc | 0.000211 | 0.000210 |
| Inward through 180–220 kpc | 0.04209 | 0.04219 |
| **Unbound outward through either spherical shell** | **0** | **0** |

The vertical measurement covers cylindrical radii below 15 kpc. Eight
wind samples contained radially outward gas above local escape speed.
The largest instantaneous mass was **47,217 M☉ at 115 Myr**, all inside
20 kpc. No such gas remained in the final sample. There were no matched
unbound crossings at either spherical radius in either run. Both shells
had net inflow. In the wind case the largest total speed of outward gas
relative to local escape speed was 0.520 in the inner shell and 0.0186
in the outer shell. The shells always contained at least 817 and 444
gas cells respectively.

These fluxes include the ambient medium. The experiment has no tracer
that identifies individual parcels of disk gas after mixing. Flow near
the disk can cool, slow down or fall back. The cadence can miss brief
excursions. The moving mesh exchanges mass and changes cell identities
during adaptation. With closed box walls and a finite time span, these
results cannot establish eventual escape to infinity.

## Checks and limitations

* The wind earned 1.68446 × 10⁵⁰ J, spent 2.94828 × 10⁴⁹ J and carried
  1.38963 × 10⁵⁰ J. The maximum absolute residual of spent plus carried
  versus earned was 1.28 × 10⁻¹⁵ relative to earned energy.
* Gas plus young stellar mass varied by at most 2.07 × 10⁻¹⁶ relative
  to the initial gas mass in both runs. The largest relative drifts of
  the solver's source-corrected **total** energy were 0.0127% with winds
  and 0.0158% without. This separate diagnostic includes the effects of
  gravity and hydrodynamic integration.
* [Independent reductions](audit.json) of all ten 50 Myr checkpoints,
  including the initial states, reproduced the sampled shell fluxes.
  An [analytical REANA case](rows/analytic.txt) checked a nonzero
  unbound crossing, bound outflow, fast inflow and a velocity boost.
* A refused source update skips the cooling and star formation calculation
  for that cell step. Both runs completed without hydrodynamic step retries.
  The source refusals, one resolution, one initial sample and short
  duration limit interpretation. These results have no physical validation
  or convergence verdict.
