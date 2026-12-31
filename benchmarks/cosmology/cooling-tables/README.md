# Gas cooling across density, temperature, redshift and abundance

The new [four-axis table](../../../crates/galaxy-ism/src/cooling_table.rs)
can drive the existing one-cell thermal solver. It recovers every tested
primordial knot, preserves the sign of the net transfer at equilibrium
and rejects incompatible UV histories. It is an opt-in component for
[#547](https://github.com/arm2arm/openmhd-rs-/issues/547). The [expanding source](coupled/README.md)
uses this interface in serial and divided boxes.

[Registered limits](PROTOCOL.md) · [Units, model and identity](MODEL.md) ·
[REANA evidence](evidence/runs.json) · [Measured values](results.json) ·
[Reproduction](REPLAY.md) · [Cold C⁺ line control](cii/README.md)

## Rates and cooling times

At ρ = 2.45 × 10⁻²⁵ kg/m³, T = 45,000 K and z = 1.25, the primordial
table under an artificial UV history agreed with direct H/He evaluation
to 0.0157% in gross cooling and 0.0155% in gross heating. The electron
number and specific energy errors were below 3.2 × 10⁻⁷ relative.
Those measurements cover a narrow interpolation cell of ±1% in ρ and
T and ±0.02 in z. Coarser grids and a physical UV history still need
their own error measurements.

A separate hot, zero-UV control used the same density and redshift and
T = 4.5 × 10⁷ K. Its metal fraction Z consists solely of fully stripped
carbon-12. Its optically thin [continuum model](MODEL.md) includes the
additional ions and electrons, carbon free-free emission and the changed
thermal energy per kg. It omits carbon bound states and metal-line
cooling.

| Z | Table u (J/kg) | Table loss (W/m³) | Cooling time (s) | Relative time error |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 9.47192 × 10¹¹ | 1.05434 × 10⁻³¹ | 2.20103 × 10¹⁸ | 7.61 × 10⁻⁵ |
| 0.015 | 9.37860 × 10¹¹ | 1.05366 × 10⁻³¹ | 2.18073 × 10¹⁸ | 7.35 × 10⁻⁵ |

Here the enriched sample has a shorter cooling time even though its
volumetric loss is slightly smaller. Replacing some H/He with carbon
reduces the specific thermal energy more than the loss at this state.
The time is ρu divided by net loss and includes Compton exchange.
The reference recomputes the primordial network at the diluted density
and adds carbon in cgs units. This checks an assumed composition, with
no claim of a measured physical abundance pattern.

The manufactured gas exchanges test a sign change without taking the
logarithm of a net rate. Off-grid errors in the interpolated fields
were at most 2.23 × 10⁻¹⁶ relative. Four stable equilibrium temperatures
from 8,333 to 20,000 K agreed with their analytic roots to the same
precision. In a separate CMB-only fixture at z = 1, the signed loss
was negative at 2.72548 K, zero at 5.45096 K and positive at 10.90192 K.

## Time refinement and energy

For two manufactured one-zone cases the
[existing source solver](../../../crates/galaxy-ism/src/source.rs)
advanced from 40,000 K for a quarter relaxation time. The table gives
a closed-form exponential decay. Each halving approached first order,
as expected for backward Euler. Each trajectory also reproduced its
final thermal energy bit for bit when the table was regenerated,
identity-checked and rebound at the midpoint.

| Manufactured metal fraction | 8-step error | 16-step error | 32-step error | Orders |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 1.679 × 10⁻³ | 8.471 × 10⁻⁴ | 4.256 × 10⁻⁴ | 0.987, 0.993 |
| 0.005 | 2.250 × 10⁻³ | 1.135 × 10⁻³ | 5.704 × 10⁻⁴ | 0.987, 0.993 |

These are relative specific energy errors. The finest-step limit is
10⁻³ and the minimum order is 0.9. Over the eight one-zone jobs and
the matched direct control, the largest thermal balance error was
2.23 × 10⁻¹⁶ of the opening energy. All gas and metal masses remained
unchanged. The two hot cases ran for 2% of their respective reference
cooling times. At zero metallicity the endpoint thermal energy differed
from the direct primordial calculation by 1.60 × 10⁻⁶ relative.

## Scope of this result

The [release build](REPLAY.md) passed Rust formatting and strict Clippy
for `galaxy-ism`. All 14 controls passed on REANA before the eight
one-zone jobs. A separate [REANA reduction](evidence/reduction.json)
verified the recorded errors, digests and case order. The archived
[results](results.json) give the full SHA-256 identifiers of the three
generated tables. The workspace test suite was outside this comparison.

The tests cover ordinary gas at fixed density, abundance and epoch.
The threshold was chosen to keep the gas in one phase. A separate
[cold carbon experiment](cii/MODEL.md) covers the 158 μm line at
100–2,000 K with an imposed charge state. A consistent enrichment
history across the full temperature range, the star formation
threshold and the resulting effects on phase balance, feedback and
black-hole fueling remain open.
See the separate [source and restart checks](coupled/PROTOCOL.md) and
[matched expanding volumes](coupled/VOLUME.md) for the driver integration.
The [manufactured feedback cases](coupled/feedback/README.md) check
metal-dependent rates during star formation at two fixed redshifts.
