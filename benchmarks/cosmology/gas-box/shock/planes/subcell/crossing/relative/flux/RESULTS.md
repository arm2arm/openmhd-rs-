# Boundary fluxes preserve parcel entropy through both shock crossings

**Keep live feedback disabled.** The [flux solver](solver.py) advances
the two gas components without any interior refit. Persistent upstream
gas, previously shocked material and newly swept gas all preserve or
increase entropy on every observed step. Relative motion recovers
97.32–98.40% of the exact kinetic variance at half crossing. The previous
[refit](../RESULTS.md) lost entropy on 1,202 upstream and 1,108
downstream transitions.

The monotone pressure trial lowers work error by **4.35–6.38%** and
improves both heat and pressure profiles in all 24 comparisons. But
projecting the full two-component solution onto the original layers
still violates both the mixed thermal floor and the original face-work
constraint. The simpler guarded pressure trial also still increases
two profile errors. All 24 comparisons therefore fail the combined
[registered test](PROTOCOL.md). See the [complete verdict](rows/verdict.json).

## What the boundary measurements supply

The [replay](evaluate.py) reads 1,158 frames and 1,152 transitions from
the six previous isolated gas collisions. On each side the first
frame supplies the initial shock in a fixed ten-layer patch. Every
subsequent update takes only the previous gas state, the timestep and
the two measured exterior boundary velocities and tractions. The
boundary velocities are time-centred. Each traction is obtained from
the adjacent exterior element's pressure and endpoint impulses. Its
native strain stencil reaches the immediate neighbouring elements.
The initial front is never reset, even between the two crossings.

A compressive Riemann shock supplies one flux, added to the downstream
volume and subtracted from the upstream volume. The two momenta
determine relative kinetic energy. Each downstream parcel retains its
entropy and shares the current pressure. Mass swept through the shock
receives the entropy needed to fill the remaining downstream volume at
that pressure. This gives a minimum log entropy increase of
0.17769 for the swept gas. The difference from the instantaneous shock
jump ranges from −0.000226 to +0.000420 in log entropy. Upstream entropy
also drifts upwards, with a smallest single-step log change of
2.12 × 10⁻⁸. The measured boundary conditions need not describe an
exactly isentropic upstream flow.

In the frame translating with the initial downstream velocity, swept
mass carries 0.00575–0.02325 energy units per crossing through the
shock. The pressure term contributes another 0.00127–0.00512. These
are integrated internal transfers across the moving mass boundary.
They cancel in the total patch energy. Their values depend on the
chosen frame and the patch mass.

| Maximum absolute discrepancy | Measured |
| --- | ---: |
| Native work and profile scores against archive | 5.55 × 10⁻¹⁷ |
| Boundary impulse and energy checks on native patch | 2.90 × 10⁻¹⁶ |
| Two-volume update against boundary changes | 1.02 × 10⁻¹⁶ |
| Shock flux, relative kinetic energy and conservation | 2.22 × 10⁻¹⁵ |
| Parcel overlap, layer moments and patch totals | 8.88 × 10⁻¹⁵ |
| Opposite pressure impulses and midpoint work | 1.51 × 10⁻¹⁶ |

## Error against the exact collision

The entries for work give reductions in summed absolute error over the
entire measured mass. Each range covers both sides, both successive
crossings and both rates. The windows begin at t = 1/16 and last 1/N.
They get shorter on finer grids. These percentages compare methods on
identical histories and do not establish an order of convergence.

| N | Kinetic variance recovered at midpoint | Evolved volumes | Guarded pressure | Limited pressure |
| ---: | ---: | ---: | ---: | ---: |
| 64 | 97.32–98.17% | 84.36–87.57% | 23.28–24.77% | 5.81–6.17% |
| 128 | 97.39–98.36% | 76.11–77.48% | 19.65–21.65% | 5.26–6.38% |
| 256 | 97.34–98.40% | 61.25–63.69% | 16.54–17.49% | 4.35–4.81% |

The native linear velocity carries 14.54–15.01% of the sharp variance.
The evolved front stays between 0.03176 layers behind and 0.00738
layers ahead of the exact front.

| Change in integrated absolute profile error | Evolved volumes | Guarded pressure | Limited pressure |
| --- | ---: | ---: | ---: |
| Density | 67.10–80.08% lower | Unchanged | Unchanged |
| Velocity | 79.91–88.95% lower | Unchanged | Unchanged |
| Specific internal energy | 21.35–37.75% lower | 0.054–0.133% higher | 0.015–0.044% lower |
| Pressure | 48.81–63.57% lower | 0.018–0.046% higher | 0.006–0.021% lower |

The two pressure trials change only the work on a recorded native step.
Neither changes the next step's native inputs. Of 2,304 directional
shock transitions, 1,478 pass the pressure guard. The bracket rejects
812 and the thermal floor rejects two. The predicted front misses the
interval 12 times. The monotone limiter retains a change only when
both heat and pressure move no farther from the predicted parcel
profile in integrated absolute error. It uses no exact shock data.

The limiter changes 540 true transitions and four one layer downstream.
It reduces error on the true interval by 14.27–17.23%. Away from that
interval the error can rise by 0.20%. Its benefit concentrates in
the third quarter, where total error falls by 23.24–32.28%. In the
first quarter the change ranges from zero to a 0.51% increase.
The second and fourth quarters improve by at most 1.74% and 1.57%.

## Why projection still fails

1. **Thermal floor.** The mixed-layer projection falls below the
   reversible internal energy requirement 694 times, with the largest
   deficit 0.00897 against a tolerance of 10⁻¹². The same issue is
   visible in the exact manufactured control. For downstream fraction
   g, the mixed entropy proxy is proportional to e(g) V(g)^(γ−1).
   With e and V the two linear mass means, its logarithmic derivative is

       (eᴅ − eᵤ)/e(g) − (γ−1)(Vᵤ − Vᴅ)/V(g).

   With the [exact states](../../../controls.py) this is negative for
   g > 16/23. This explains why the exact path triggers 38 thermal
   rejections in 128 steps at each of three uniform translations,
   even though the shocked parcels gain entropy. The original limit
   remains binding on the mixed state.

2. **Native face work.** For each crossing, the largest absolute
   discrepancy between the projection's energy transfer and the
   native midpoint velocity times its impulse lies between
   2.13 × 10⁻⁵ and 1.73 × 10⁻⁴. The allowance is 10⁻¹². A moving
   mass face can carry energy with matter. The fixed material faces
   of the native discretization must account for the projection using
   their own pressure work. The patch energy balance alone does not
   supply that equality.

An isolated next test could keep the flux solution as a predictor
only and solve for admissible native pressure impulses and the
corresponding nodal velocity increments together. It should retain the
exact mixed-state floor, the original face-work test and the failed
projection as a control. The present monotone trial uses recorded
endpoint velocities, so its gains under coupled motion remain unknown.

## Scope and reproducibility

Five manufactured controls passed. The largest error on the sharp
trajectory and its two velocity translations was 1.89 × 10⁻¹³.
The six history workflows and one decision workflow ran on REANA.
The [replay instructions](REPLAY.md) include source revisions, jobs,
receipts and archive checks. This is a double-precision ideal-gas test
in one dimension with periodic boundaries. It omits expansion, gravity
and magnetic fields. The [earlier isolated](../../RESULTS.md) and
[expanding](../../../../inertia/RESULTS.md) failures stand. No solver
defaults, production steps or acceptance limits changed.
