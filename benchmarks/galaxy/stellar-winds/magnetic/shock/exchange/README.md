# When the central mass flux points the wrong way

**The central cells lose mass during a period when they should gain
it.** This happens on all six [gas-only trajectories](../planar/README.md)
before the mass deficit peaks near half a shock spacing. During
recovery they shed too little mass. Adding the two periods hides
much of the error, especially on the quieter mesh.

Nearly the entire net face discrepancy comes from exchanges with
the next pair of columns. **An exact Riemann solve on the same
reconstructed states makes the error larger on every tile.**
Removing spatial reconstruction is worse still. None of the three
candidate changes merits a live trial under the [registered criteria](PROTOCOL.md).
No gas or magnetic solver defaults changed.

![Exact mass gains turn into measured losses before the deficit peaks, followed by too little outflow](turn.png)

## What the central cells exchange

The measured gas and exact planar solution use the **same moving
volumes**. Positive change means the initially nearest 128 cells
gain mass. Every number below is a mean over three independent tiles,
in units of incident density times 128 h³ for the full group.
The primary comparison includes all whole gas steps starting at
0.30 ≤ s t/h < 0.65. The following [split](TURN.md) is descriptive,
chosen after the fixed analysis to show cancellation. The dividing
time is the first minimum of cumulative measured minus reference
mass in each actual run.

| Mesh | Part of window | Mean s t/h interval | Exact change | Measured change | Error |
| --- | --- | ---: | ---: | ---: | ---: |
| ±0.20 h | To minimum | 0.325–0.536 | +0.05104 | −0.02907 | −0.08011 |
| | Recovery | 0.536–0.669 | −0.07812 | −0.03190 | +0.04622 |
| ±0.02 h | To minimum | 0.346–0.533 | +0.09521 | −0.02237 | −0.11758 |
| | Recovery | 0.533–0.717 | −0.18535 | −0.07272 | +0.11263 |

The deficit already averages 0.04896 and 0.05100 at the start of
these windows. Its maximum reaches 0.12908 and 0.16858 at s t/h
between 0.530 and 0.541 across the six tiles. The two sampled
instantaneous reference fluxes also predict inward transfer before
the minimum, +0.04826 and +0.08036. Thus the sign discrepancy survives
accounting for the difference between sampled rates and the exact
change in cell integrals.

## The fixed comparison

At N = 96 the dimensionless gas streams have density and speed 1,
pressure 0.6, γ = 5/3 and no magnetic field. The shock speed is
0.86851709 and h = 6/N. Each seed (104729, 130363, 155921) gives
a periodic 6 × 8h × 8h box of 6,144 moving sites. The [replay guide](REPRODUCE.md)
describes the unchanged binary64 physics, clocks and analytic solution.

The native signed face error compares the live half-step fluxes to
instantaneous reference fluxes integrated over the actual polygons.
Their sum plus the donor correction and the integration remainder is
the error in the whole group's change in mass. The integration remainder
accounts for time quadrature and changing face geometry. Signed entries
are shown to six decimal places.

| Mesh | Old faces | New faces | Face sum | Donor | Integration | Change error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ±0.20 h | −0.026380 | −0.005691 | −0.032072 | −0.000187 | −0.001635 | −0.033894 |
| ±0.02 h | −0.014519 | +0.006330 | −0.008189 | +0.000007 | +0.003229 | −0.004952 |

On the original mesh the next pair supplies −0.032057 of the
−0.032072 mean signed face error. Only 13 boundary evaluations across
the three tiles touch farther columns in the window. On the quieter
mesh all boundary exchanges are with the next pair. The group is open
and these mass errors coexist with global mass conservation.

For each alternative we keep the trajectory, face frame, gas clock
and time prediction fixed. The columns give **signed face error**
and the **sum of absolute errors** over all individual face
evaluations. The second quantity counts contributions even when
their signs cancel. Neither column includes the donor or integration
terms. Each row samples the same faces at the same times.

| Solver and input | Original signed | Original absolute | Quiet signed | Quiet absolute |
| --- | ---: | ---: | ---: | ---: |
| HLLC, reconstructed | −0.03207 | 0.16614 | −0.00819 | 0.22397 |
| Exact, reconstructed | −0.03644 | 0.16742 | −0.01001 | 0.22486 |
| HLLC, centre | −0.16929 | 0.22049 | −0.13183 | 0.23715 |
| Exact, centre | −0.17184 | 0.22222 | −0.13418 | 0.23780 |
| Exact, planar averages | −0.30910 | 0.30914 | −0.27186 | 0.27186 |

All 18 eligible tile comparisons failed both requirements. They
each increased the magnitude of the signed error. The required reduction
was at least 20%. All increased the absolute sum too. Changing only
the Riemann solve increased signed error magnitude by 0.00425–0.00444
on the original tiles and 0.00174–0.00192 on the quieter ones.
Dropping the spatial slopes produces larger discrepancies on both
meshes even when the new-mesh time prediction is retained. The final
row uses the known solution and was excluded from adoption. A uniform
cell average can poorly represent a face near a moving discontinuity.

![Accumulated mass errors by tile and the signed and absolute boundary errors for all five inputs](exchange.png)

## Checks, limits and next decision

Four controls and six short REANA profiles passed their execution
checks. All 129 accepted step records and initial restart hashes
matched the archive. Replaying HLLC reproduced all 174,712 boundary
evaluations exactly. The group balance closed within 1.32 × 10⁻¹⁶.
No alternative was fed back into a simulation. This result gives no
convergence order, magnetic qualification or prediction for how
a different solver would evolve the gas.

The next useful test is to separate faces still entirely in the
incoming stream from faces intersected by the analytic front and
those already behind it. For each, record the predicted normal
velocity, density and pressure on both sides. Replace one side at a
time by its exact patch state at fixed face motion. This would test
whether the flux reverses prematurely because of a state extrapolated
from the central cell or a disturbance in the adjacent cell. Keep a
fixed window around 0.3–0.55 spacing and the original full window to
avoid hiding the recovery.

The [previous intervention failures](../planar/README.md),
[undamped discrepancies](../README.md#six-archive-comparisons-failed)
and [strong-field limit](../../DAMPING.md) remain on record.
