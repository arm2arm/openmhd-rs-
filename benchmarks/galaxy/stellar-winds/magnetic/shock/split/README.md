# How the fitted curl changes during one magnetic shock step

Measured at `69a55f9b5` before damping was added. The [merged interface
checks](../integration/README.md) cover damping separately at one resolution.

**Changing the geometry of the curl fit made the largest contribution
to the field change in the sampled shock core.** In the heated case at
N = 192 and t = 0.45394, its mean absolute contribution to field per
mass was 0.3805%. Changing the potential samples contributed 0.0230%
and changing density contributed 0.0649%. The geometry term includes
real compression and changes in the fit. Its magnitude alone cannot
identify a numerical error.

Moving the first half of the stretching source through the gas fluxes
changed the tracer by only 0.00026%. A periodic gauge shift had a much
larger effect, moving the measured change in field per mass by 0.15625%.
The split depends on the discrete representation of the potential.

![Contributions to field per mass in two frozen shock steps, sensitivity to gauge and ordering, and the smooth compression control](split.png)

## Two meshes and two arrays of potential samples

For each [frozen gas state](../frozen/README.md) we retained the exact
old and new sites, centroids, volumes and neighbour lists. The normal
gas trajectory includes the opening impulse. We compared the first
gas substep at each checkpoint before the closing impulse. The
[registered experiment](PROTOCOL.md) evaluates each of the two arrays
of potential samples on **both** meshes, keeping cell labels fixed.
The two crossed combinations serve only to measure the differences.

Write F = Bz/(0.8ρ). For each cell, changing the potential samples at
fixed geometry gives P. Changing the geometry at fixed samples gives M.
Both use the average of the two inverse density factors. We average
the two possible orders of those operations. D uses the mean fitted
Bz times the change in inverse density factor. The signed changes obey
ΔF = P + M + D. A tracer initialized to F receives the first half of
the stretching source before gas reconstruction and the other half
after transport. T is its change and R = ΔF − T is the residual.

The table reports **mean absolute cell values**, in percent of the
unit F scale. Take each absolute value before averaging. The magnitudes
need not sum. We weight by starting volume in the central 30% of the
shocked layer, or the full volume for the moving sheet.

| Fixture | Time | Samples P | Fit geometry M | Density D | ΔF | Tracer T | Residual R |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Heat 96 | 0.32116 | 0.01770 | 0.05636 | 0.04956 | 0.07642 | 0.07210 | 0.09942 |
| Heat 96 | 0.46511 | 0.01077 | 0.10048 | 0.03176 | 0.11308 | 0.08128 | 0.14109 |
| Heat 192 | 0.32264 | 0.01375 | 0.12703 | 0.03354 | 0.13674 | 0.09065 | 0.17082 |
| Heat 192 | 0.45394 | 0.02303 | 0.38051 | 0.06485 | 0.39043 | 0.15072 | 0.41782 |
| Force 192 | 0.32315 | 0.01377 | 0.16583 | 0.03917 | 0.17327 | 0.09651 | 0.20792 |
| Force 192 | 0.45043 | 0.02190 | 0.33137 | 0.06817 | 0.33660 | 0.15050 | 0.37062 |
| Wide 192 | 0.32264 | 0.01375 | 0.12703 | 0.03354 | 0.13674 | 0.09065 | 0.17082 |
| Wide 192 | 0.45362 | 0.02312 | 0.36022 | 0.06516 | 0.36992 | 0.15082 | 0.40175 |
| Sheet 12³ | 0.13478 | 0.00918 | 0.19945 | 0.19706 | 0.17300 | 0.03693 | 0.14937 |
| Sheet 12³ | 0.17344 | 0.00697 | 0.07348 | 0.01319 | 0.07828 | 0.05405 | 0.04003 |

At N = 192 and t = 0.45394 the residual had **signed mean −0.00293%**
and RMS 0.71539%. Its mean absolute value was 0.41782%, compared with
0.41789% for the [earlier endpoint estimate](../frozen/README.md).
The small signed mean hides large opposing cell changes. This step's
signed projections ⟨qR⟩/⟨R²⟩ were −0.0015, 0.9209, 0.0125 and
0.0682 for q = P, M, D and −T. They describe alignment with the
residual. They can have either sign and cannot be interpreted as
percentages of error caused by the four mechanisms.

## Dependence on ordering and gauge

With heat at N = 192 and t = 0.45394 the two orderings gave mean
absolute mesh terms of 0.38043% and 0.38058%. The mean absolute
**cellwise difference** was 0.00180%. The small sensitivity to order
does not extend to adding a sampled periodic gradient to the potential.

We added (0, 0.125 cos(2πy/Ly), 0) evaluated at the corresponding
centroids on each mesh. Its continuum curl vanishes. The fitted curl
already gave a different field before the step. The table separates
the changes in F₀ and F₁, the change in ΔF when the gradient is
sampled separately at the two endpoints, and the additional difference
when the shifted initial potential is instead advanced on the same
gas motion. All entries are mean absolute cell differences in percent.

| Fixture | Time | F₀ | F₁ | ΔF | Additional update effect |
| --- | ---: | ---: | ---: | ---: | ---: |
| Heat 96 | 0.32116 | 0.47827 | 0.48695 | 0.02732 | 0.00325 |
| Heat 96 | 0.46511 | 0.47362 | 0.47068 | 0.05400 | 0.00221 |
| Heat 192 | 0.32264 | 0.92896 | 0.93139 | 0.07942 | 0.00554 |
| Heat 192 | 0.45394 | 0.88658 | 0.90290 | 0.15625 | 0.00760 |
| Force 192 | 0.32315 | 0.93962 | 0.93423 | 0.11941 | 0.00591 |
| Force 192 | 0.45043 | 0.90919 | 0.90562 | 0.13779 | 0.00696 |
| Wide 192 | 0.32264 | 0.92896 | 0.93139 | 0.07942 | 0.00554 |
| Wide 192 | 0.45362 | 0.88876 | 0.89573 | 0.14397 | 0.00761 |
| Sheet 12³ | 0.13478 | 0.16604 | 0.16633 | 0.00617 | 0.00020 |
| Sheet 12³ | 0.17344 | 0.16686 | 0.16709 | 0.00275 | 0.00016 |

At the later heated N = 192 checkpoint the periodic shift moved P by
0.03741% and M by 0.17200%. It introduces a measurable initial discrete
field, so the two potentials are equivalent only in the continuum.
The transverse width Ly sets the wavelength and changes with N.
These measurements do not establish the response to other gauges.

## A compression with a known answer

In a periodic unit box we prescribed x = X + 0.2t sin(2πX) for a
single step to t = 0.02. The material tracer F = cos(2πX) is exact,
with zero stretching. We evaluated it at the **actual centroids**
by inverting the map. We also fit the exact potential samples on
both meshes. At the final mesh this lets us isolate the effect of
replacing exact samples by transported samples.

| Cells | Initial error | Final error | Transported sample effect | Exact final refit error | Change in refit error | Change in total error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8³ | 17.21644 | 17.20356 | 0.01452 | 17.20275 | 0.79046 | 0.80477 |
| 16³ | 4.55810 | 4.55646 | 0.00302 | 4.55645 | 0.25098 | 0.25333 |

All columns are mean absolute values in percent of the same F scale.
The last two columns take differences **within** a cell before taking
magnitudes. At 16³ the sample effect was 0.00302% against 0.25098%
for the change in error of the exact-sample refit. Most of the final
error was present at the start. Both errors fell on the finer mesh in
this kinematic example. The example has no shock or gas response to
magnetic forces.

## Checks and next decision

All four controls and seven profiles passed on REANA. The 12 samples
contain 15,361 paired cells. The largest discrepancy in either ordering
or the symmetric and tracer identities was below 4.45 × 10⁻¹⁶. The maximum
constant-offset response was 3.15 × 10⁻¹⁴. The largest discrepancy in
the tracer source and transport budget was 3.16 × 10⁻¹⁴ per total mass.
All ten dynamic checkpoints reproduced the previous gas and field
restart streams byte for byte, including the complete ordinary update.
The old weights, endpoint fields and stretching rates matched exactly.

No fit failed or used the linear fallback. Density and pressure stayed
positive. On the dynamic trajectories maximum relative mass and
normalized momentum changes were 1.27 × 10⁻¹⁴ and 2.21 × 10⁻¹⁵.
Heated energy drift stayed below 6.78 × 10⁻¹⁴. Force alone lost
0.183% and 0.173% at the two outer endpoints. The [reproduction guide](REPRODUCE.md)
describes the archives, projections and both independent divergence
measures. The constant control checks uniform offsets only.

The separate [strong-field study in #538](https://github.com/arm2arm/openmhd-rs-/blob/6db8f337c0bc04c71647df3d0a38f47ef22afecc/benchmarks/galaxy/stellar-winds/magnetic/SHOCK.md)
found growth even in initially stationary, force-free gas and even
with fixed sites. This replay holds the gas motion fixed **between
evaluations** of one evolving step. It inherits any instability already
present at that time. A large moving-fit term cannot explain the
fixed-site growth by itself. Neither the [older shock failures](../README.md#six-archive-comparisons-failed)
nor the strong-field restriction is resolved.

The next test should replay the force-free disturbance from #538,
comparing evolving and fixed sites. Measure the linear response of
the work and the fitted magnetic energy to the same small velocity
perturbation, then repeat with the force suppressed. That would test
whether the force and field update amplify the disturbance before
any shock forms. No production defaults or acceptance limits changed.
