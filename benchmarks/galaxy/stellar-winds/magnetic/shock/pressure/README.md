# The central cells heat up before the shock reaches their outer faces

**The first pressure rise comes mainly from the accepted cell
update. The face reconstruction carries too much of that heat to
the unshocked side.** At the next old evaluation the central pressure
exceeds the exact conservative cell pressure by only 0.0105 and
0.0170 on the two meshes. The inner face pressure exceeds the exact
upstream pressure by 0.1884 and 0.3673.

At the [first reversal](../front/README.md) the stage centre is
already **below** its exact cell value. Substituting that exact value
while keeping the spatial increment makes the outward transfer worse
on all six tiles. Supplying the exact pressure contrast between each
face patch and the cell instead recovers nearly all of the inward
transfer. That contrast requires the known shock location. It also
**fails the wider comparison** on every tile.

![First pressure rise and mass transfers at reversal for two initial mesh offsets](handoff.png)

## First handoff on the same geometry

The gas solver evaluates a face twice in each step. The new evaluation
uses a predicted cell state with the opening slopes. The next step
opens on this same geometry with accepted gas integrals and fresh
slopes. We paired each face by its two cell IDs and checked its area,
separation, time and pressure. The table gives area-weighted means on
upstream faces, averaged over the three seeds of each mesh. The two
evaluations share a time but their timestep weights and frame velocities
can differ. This is a pressure comparison.

| Inner pressure in incident units | ±0.20 h | ±0.02 h |
| --- | ---: | ---: |
| First new, excess over 0.6 | +0.00963 | +0.01794 |
| Accepted cell update | +0.24446 | +0.47196 |
| Remove the old prediction | −0.00963 | −0.01794 |
| Inter-step change | <10⁻¹⁰ | <10⁻¹⁰ |
| Refresh the spatial increment | −0.05610 | −0.10463 |
| **Next old, excess over 0.6** | **+0.18836** | **+0.36733** |

The accepted update supplies 78.4–79.5% of the sum of absolute
contributions on the six tiles, meeting the [registered majority
test](PROTOCOL.md). The first handoff occurs at shock travel
0.084–0.104 h and 0.159 h respectively. The spatial increment
initially vanishes to rounding. Its refresh reduces the rise.
Later handoffs need separate measurements because the predictor
grows. The [replay](REPRODUCE.md) retains all 82 handoffs with
nonempty upstream classes.

## Cell averages and face pressure measure different gas

A central cell can contain shocked and incident material while its
outer face lies entirely upstream. Let E be the pressure inferred
from its exact mass, momentum and energy integrals, Q the volume
average of its exact pressure and P the exact pressure at the face.
Mixing streams with different velocities gives E ≥ Q. If the stage
centre has pressure C + T and its applied spatial increment is G,
the excess presented to HLLC is

    F − P = (C + T − E) + (E − Q) + (Q − P) + G.

These are signed means. A small mean can hide cell-to-cell variation.
The first two rows below use the next old evaluation. The last two
use the main window, weighted by face area and half-step length,
with steps beginning at 0.30 ≤ s t/h < 0.55.

| Time and mesh | Centre error | Mixing | Q − P | Spatial increment | Face excess |
| --- | ---: | ---: | ---: | ---: | ---: |
| Next old, ±0.20 h | +0.01052 | +0.06074 | +0.17321 | −0.05610 | +0.18836 |
| Next old, ±0.02 h | +0.01699 | +0.09166 | +0.36332 | −0.10463 | +0.36733 |
| Main, ±0.20 h | −0.14027 | +0.09538 | +1.11295 | −0.15626 | +0.91180 |
| Main, ±0.02 h | −0.18261 | +0.07468 | +1.34459 | −0.18724 | +1.04943 |

The largest mean term is the physical pressure difference between a
partially shocked volume and its upstream surface. The limited slope
corrects only part of it. Lowering the cell pressure to force a correct
face value would conflate those two averages.

## Which substitution changes the mass transfer?

At the first reversed upstream stage, transfer into the original 128
central labels is positive by convention. Values use incident density
and a group volume of 128 h³. All trials hold density, velocity, the
other side, mesh motion and HLLC fixed. The last two columns give the
range of reductions in summed absolute upstream mass errors over the
main window and the number meeting both 20% criteria on that window.
Negative reductions mean larger errors.

| Inner pressure | First reversal, ±0.20 h | First reversal, ±0.02 h | Absolute error reduction | Passing tiles |
| --- | ---: | ---: | ---: | ---: |
| Exact transfer target | +0.00889 | +0.01257 | — | — |
| Live | −0.00085 | −0.00569 | — | — |
| Remove prediction | +0.00048 | +0.00024 | 4.7–5.2% | 0/6 |
| Remove slope | −0.00211 | −0.00760 | −12.1 to −9.7% | 0/6 |
| Exact cell pressure plus live slope | −0.00202 | −0.00867 | −10.5 to −9.4% | 0/6 |
| Live stage centre times P/E | +0.00821 | +0.01237 | 73.0–83.2% | 6/6 |

Removing prediction does restore inward transfer at this stage on
every tile. Its magnitude stays much too small. The ratio trial passes
on upstream and pooled faces in both the early and main windows.
It also overshoots at the **first new** prediction on the quiet mesh,
giving +0.01211 against an almost zero target.

The wider 0.30–0.65 window exposes different errors on the two meshes.
The table shows the signed error before and after the ratio trial.

| Mesh and input | Upstream | Cut | Downstream | All faces |
| --- | ---: | ---: | ---: | ---: |
| ±0.20 h, live | −0.06448 | +0.00262 | +0.02978 | −0.03207 |
| ±0.20 h, ratio | −0.00919 | +0.05376 | +0.02920 | **+0.07378** |
| ±0.02 h, live | −0.10578 | −0.00256 | +0.10015 | −0.00819 |
| ±0.02 h, ratio | −0.02837 | +0.01041 | +0.09097 | **+0.07301** |

The original mesh has a large new cut-face error. On the quieter mesh
the downstream surplus persists when the upstream deficit shrinks.
The pooled absolute error falls 37.6–42.6%, yet **all four trials
fail the wider pooled screen on all six tiles**. None passes the
pooled recovery interval starting at 0.55 spacing either. No trial
required a positivity fallback.

## Decision and scope

Keep the native solver. The [joint reconstruction](../subcell/README.md)
tests normal velocity, pressure and density together and retains
the separate cut-face and downstream checks. The [earlier complete inner-state
substitution](../front/README.md)
passed the wider screen with exact inputs. The pressure ratio alone
cannot do that. Neither observation establishes how an evolved change
would affect entropy or shock convergence.

This is the [gas-only control](../planar/PROTOCOL.md) in a periodic
6 × 8h × 8h box, N = 96, h = 6/N, γ = 5/3, binary64. The incident
density and speed are 1, the pressure is 0.6 and s = 0.86851709.
The [six prior undamped disagreements](../README.md#six-archive-comparisons-failed),
[failed flux screens](../exchange/README.md), two-spacing density
deficit and [strong-field limit](../../DAMPING.md) remain. These
runs have no magnetic field. They do not qualify magnetic shocks.
