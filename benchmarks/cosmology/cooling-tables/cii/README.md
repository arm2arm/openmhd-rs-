# Cooling and heating by the 158 μm carbon line

The [expanding volume study](expanding/README.md) applies this line
model to moving, ordinary gas with live gravity. It retains direct
primordial rates at exactly zero abundance and tests rejection of
unsupported enrichment after stellar feedback.

At 470 K and a proper density of 10⁻²³ kg/m³, increasing the imposed C⁺
mass fraction from 0.0005 to 0.0025 shortened the measured cooling time
from 2.14 × 10¹⁶ to 4.13 × 10¹⁵ s. These two off-grid samples use z = 3.25,
no H/He UV rates, optically thin atomic gas and a fixed charge state.
The [new table generator](../../../../crates/galaxy-ism/src/cooling_table/carbon.rs)
uses [published H and electron collision fits](https://arxiv.org/pdf/1209.4536v2#page=22)
and separate CMB terms for line pumping and Compton scattering.

[Registered limits](PROTOCOL.md) · [Assumptions, units and equations](MODEL.md) ·
[Measurements](results.json) · [REANA test records](evidence/runs.json) ·
[Independent histories](evidence/references.json) · [Reproduction](REPLAY.md)

| C⁺ mass fraction | Specific energy (J/kg) | Net line loss (W/m³) | Compton loss (W/m³) | Cooling time (s) |
| ---: | ---: | ---: | ---: | ---: |
| 0.0005 | 4.76997 × 10⁶ | 2.23200 × 10⁻³³ | 2.09241 × 10⁻³⁸ | 2.13706 × 10¹⁶ |
| 0.0025 | 4.76236 × 10⁶ | 1.15203 × 10⁻³² | 1.04620 × 10⁻³⁷ | 4.13386 × 10¹⁵ |

Here the cooling time is ρu divided by the total radiative loss.
Adding carbon also adds electrons. They change the collision rate,
gas heat capacity and Compton exchange. A fixed multiplier applied to
the primordial cooling rate would miss these effects.

## Interpolation and the zero-carbon limit

The [19 initial controls](evidence/runs.json) passed before the parcel
integrations began. At all twelve Z = 0 nodes of the small grid, the
specific energy, free electron density and both thermal transfers
matched the direct extended H/He solution bit for bit. Unsupported
states, a nonzero UV identity, and a table with matching descriptive
labels but with the line removed were all rejected.

The rate checks compare the stored coefficient against a separate
calculation of the upper and lower level populations. They include
12 enriched nodes and 48 interior evaluations. The node test spans
10⁻²⁶ to 10⁻¹⁶ kg/m³. The off-grid test uses narrower cells of ±2%
in density and temperature, ±0.25 in redshift and ±0.0005 in carbon
mass fraction.

| Largest relative error | At nodes | Between nodes |
| --- | ---: | ---: |
| Specific energy | 2.92 × 10⁻¹⁶ | 2.47 × 10⁻¹⁶ |
| Electron density | 1.63 × 10⁻¹⁶ | 2.38 × 10⁻¹⁶ |
| Signed line exchange | 5.73 × 10⁻¹⁶ | 2.16 × 10⁻⁴ |
| Signed Compton exchange | 6.28 × 10⁻¹⁶ | 1.06 × 10⁻¹⁵ |
| Total signed loss | 6.83 × 10⁻¹⁶ | 2.16 × 10⁻⁴ |
| Thermal time | 4.50 × 10⁻¹⁶ | 2.16 × 10⁻⁴ |

The limits were 10⁻¹¹ at nodes and 0.003 between nodes. The largest
relative temperature error on inversion of the specific energy was
2.22 × 10⁻¹⁶. These errors measure the interpolation and implementation
of the assumed rates. They do not measure the uncertainty in a
published collision fit.

## Where the line changes sign

The [equilibrium check](../../../../crates/galaxy-ism/src/cooling_table/tests/cold.rs)
used an intentionally coarse table with T and z off their nodes,
ρ = 3 × 10⁻²¹ kg/m³, Z = 0.0012 and z = 51.5. At the radiation
temperature of 143.0877 K, both the carbon line and Compton exchange
vanished exactly. Interpolated H/He loss left a total of
9.81 × 10⁻¹²³ W/m³. At offsets of ±10⁻⁹ K and ±1 K, both the direct
temperature lookup and the implicit solver's energy coordinate gave
heating on the cold side and cooling on the hot side. This test
measures the sign on a coarse grid. Use the independent interior
comparisons to assess amplitude errors.

## Fixed-volume thermal histories

The [source solver](../../../../crates/galaxy-ism/src/source.rs) advances
an ordinary parcel by backward Euler. Each comparison holds the density
at 2 × 10⁻²³ kg/m³ and Z at 0.002. The low-redshift gas starts at 400 K
and cools. The hot radiation bath at z = 60 heats gas initially at
110 K. Both comparisons run for a tenth of the initial thermal energy
divided by the magnitude of the net transfer rate. Each uses a grid
spacing of 0.25 K with the other three coordinates at knots.

The independent [Runge–Kutta histories](evidence/references.json)
advance the two-population rates directly with 90-digit arithmetic,
at 256 and 512 steps for each initial state. They use the neutral
H/He approximation in the reference calculation. The Rust table
retains the extended KWH96 H/He solver.

| Initial state | Duration (s) | Reference final T (K) | 8-step error | 16-step error | 32-step error | Orders |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 400 K, z = 3 | 2.3381 × 10¹⁴ | 360.722 | 2.493 × 10⁻⁴ | 1.247 × 10⁻⁴ | 6.235 × 10⁻⁵ | 1.000, 1.000 |
| 110 K, z = 60 | 6.6781 × 10¹⁴ | 119.840 | 1.011 × 10⁻³ | 5.099 × 10⁻⁴ | 2.561 × 10⁻⁴ | 0.987, 0.994 |

Errors are relative to the 512-step reference final specific energy.
The two reference resolutions agreed to 1.93 × 10⁻¹⁶ relative or
better. Both backward Euler histories met the 32-step limit of 10⁻³
and minimum order of 0.9 per halving. Gas and metal masses stayed
fixed. The largest discrepancy in the thermal balance was
4.15 × 10⁻¹⁶ of the opening energy. All six parcel tests regenerated
the table, verified its identity, rebound the saved halfway state
and repeated the final energy bit for bit.

The [independent REANA reduction](evidence/reduction.json) verified the
33 Rust tests, including all 22 earlier cooling tests and their three
original table identities, plus the four reference histories. The
[release build](REPLAY.md) passed workspace formatting and strict Clippy
for `galaxy-ism`. Only the cooling table tests were executed.

## Scope

This opt-in model covers 100–2,000 K and only one metal line. The tests
impose the ion fraction and unit photon escape. They do not model
carbon ionization, trapping, dust, shielding, molecules, other elements
or stellar irradiation. The high-redshift heating case supplies a warm
radiation bath for a controlled comparison. It makes no prediction of
the metal abundance at that epoch.

The [separate hot carbon control](../MODEL.md) assumes fully stripped
ions at 2 × 10⁷–10⁸ K. Neither model supplies the missing interval,
a mixed-element cooling history, star formation physics or a transition
between charge states. Nonzero ionizing UV would require revisiting
charge balance with the electrons from the metals and specifying a
carbon ionization model. The [matched expanding runs](../coupled/README.md)
still use primordial composition in their thermal rates. No calibration
or default changed. An expanding volume with physically justified
enrichment and resolution convergence remains open for
[#547](https://github.com/arm2arm/openmhd-rs-/issues/547).
