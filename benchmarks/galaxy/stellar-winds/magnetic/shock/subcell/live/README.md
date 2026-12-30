# The tracked shock improves entropy but leaves a large pressure error

**All twelve live gas runs passed the original two-spacing entropy
and neighbour limits.** In the central 128 cells the mean absolute
log entropy error fell 93.8–95.4% on the original mesh and 72.5–78.3%
on the quiet mesh. On the quiet mesh, however, mean absolute pressure
error rose from 0.53% to about 7.6%. Keep the production solver
unchanged.

![Entropy, fractional state errors and signed contributions to the pressure error](evolution.png)

## What evolved

Only Area and Margin passed the [fixed-trajectory comparison](../README.md).
Both use the [local stream model](../METHOD.md) to track the two
shocks from an initially symmetric planar impact, with no supplied
shock position, normal, speed or benchmark labels. The inferred
density, velocity and pressure now enter the old and new gas fluxes
on every supported face, including those outside the measured group.
Each neighbour receives the opposite of the same integrated row.
The native sweep, donor correction, mesh motion, step selection and
other updates remain active. The gas and geometry then evolve
differently in each run.

The [protocol](PROTOCOL.md) keeps the six centroid-initialized gas
restarts. The box is periodic, 6 × 8h × 8h, N = 96 with h = 6/N,
γ = 5/3, incident density and speed 1, pressure 0.6, gravity 10⁻¹²,
Courant number 0.3 and binary64 arithmetic. Site offsets are at most
0.20 h on the original mesh and 0.02 h on the quiet mesh. There is
no magnetic field.

## At the first gas endpoint reaching two shock spacings

For each label compare with the exact conservative average on its
own current cell. The entropy error is the difference of natural
logs of p/ρ^γ. Density and pressure use fractional errors. The
means below give equal weight to all 128 central labels per tile
and each of three tiles. MAE means mean absolute error.

| Mesh | Flux | Log entropy MAE | Density bias | Density MAE | Pressure bias | Pressure MAE |
|---|---|---:|---:|---:|---:|---:|
| Original | Native | 0.11933 | −7.43% | 7.43% | −0.93% | 1.14% |
| Original | Area | 0.00641 | −0.35% | 0.61% | −0.99% | 1.22% |
| Original | Margin | 0.00656 | −0.22% | 0.52% | −0.85% | 1.11% |
| Quiet | Native | 0.13084 | −7.84% | 7.84% | −0.53% | 0.53% |
| Quiet | Area | 0.03123 | −4.03% | 6.40% | −5.19% | 7.60% |
| Quiet | Margin | 0.03131 | −4.04% | 6.43% | −5.20% | 7.64% |

The [two conditions](../../planar/PROTOCOL.md) apply separately to
every tile. Central entropy MAE must decrease by at least 20%,
and the increase on the other 384 labels must stay at or below
0.005. Each entry gives central reduction and the signed change
for those other labels.

| Mesh | Seed | Area | Margin |
|---|---:|---:|---:|
| Original | 104729 | 95.38%, −0.01246 | 94.70%, −0.01219 |
| Original | 130363 | 93.83%, −0.01292 | 94.45%, −0.01341 |
| Original | 155921 | 94.69%, −0.01302 | 94.37%, −0.01225 |
| Quiet | 104729 | 78.21%, +0.00284 | 78.34%, +0.00162 |
| Quiet | 130363 | 72.92%, −0.00385 | 72.50%, −0.00173 |
| Quiet | 155921 | 77.27%, −0.00071 | 77.39%, +0.00325 |

## Why the pressure result matters

A low entropy error can conceal simultaneous deficits in pressure
and density. On the quiet mesh the signed pressure contributions,
in percentage points of exact endpoint pressure, were

| Flux | Initial | Faces | Sweep correction | Integration | Final |
|---|---:|---:|---:|---:|---:|
| Native | −0.612 | +3.734 | +0.001 | −3.649 | −0.527 |
| Area | −0.593 | +4.147 | +0.034 | −8.778 | −5.190 |
| Margin | −0.595 | +4.150 | +0.035 | −8.795 | −5.205 |

The [cell budget](REPRODUCE.md) includes the change in resolved
kinetic energy. Its integration term compares the reference flux
sampled at both ends of a step with the exact state difference
on the moving cells. It is the largest adverse change. The same
term contributes −4.06 and −4.07 percentage points of signed density
error with Area and Margin. The signed face contributions to density
are below 0.001 percentage point in magnitude. Changes between gas
steps are below the printed precision.

This identifies a specific next test. Vary the gas step on matched
restarts and measure the integration remainder, including the change
of geometry during a step. A moving shock can cross a nearly aligned
face between evaluations. These runs cannot attribute the whole
remainder to that effect. Pressure, density and entropy all need
to be checked before considering a method for wider use.

## Mass flux during the wider window

The table gives the sums of absolute face errors in mass, averaged
over the three tiles for steps starting in 0.30 ≤ s t / h < 0.65.
Errors use 128 h³ at unit density. Each run has its own times and
faces, so these are descriptive. All four windows, signed errors
and momentum and energy measurements are in the [replay](REPRODUCE.md).

| Mesh | Flux | Upstream | Cut | Downstream | All |
|---|---|---:|---:|---:|---:|
| Original | Area | 0.000031 | 0.010764 | 0.000035 | 0.010829 |
| Original | Margin | 0.000085 | 0.016167 | 0.000100 | 0.016352 |
| Quiet | Area | <0.000001 | 0.000205 | 0.000002 | 0.000207 |
| Quiet | Margin | <0.000001 | 0.000191 | <0.000001 | 0.000191 |

## Checks and limitations

Twelve REANA controls preceded the twelve independent evolutions.
All 511 gas steps succeeded without a retry. The local model
covered 4,553,809 of 49,746,958 face evaluations. All other faces
used the native gas flux. The maximum partition and reversed-flux
residual on tracked faces was 7.23 × 10⁻¹⁶. The global changes in
mass, momentum and total energy stayed within 6.67 × 10⁻¹⁵,
2.12 × 10⁻¹⁵ and 3.07 × 10⁻¹⁴ in the original normalization. The
minimum endpoint density and pressure were 0.2574 and 0.0969.
The [separate swept-volume residual](../../planar/REPRODUCE.md#verification)
reached 4.61 × 10⁻⁹ h³. No limit changed.

The local model continues to use the **initial** incoming streams.
It assumes a constant symmetric jump over this short run. Although
the update is conservative, neither reconstructed profile is forced
to reproduce the live cell integrals. The two profiles that did match
those integrals failed the wider screen. These tests establish no
resolution convergence or magnetic qualification. The [six prior
undamped discrepancies](../../README.md#six-archive-comparisons-failed)
and [strong-field limit](../../../DAMPING.md) remain open.
