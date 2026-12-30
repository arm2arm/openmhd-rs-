# Cold carbon in the expanding gas source

[Issue #547](https://github.com/arm2arm/openmhd-rs-/issues/547) needs an
enriched thermal source that can be compared with the direct primordial
solver. The new opt-in history applies the [cold line model](../MODEL.md)
to live, moving gas cells. It does not infer a metal abundance or carbon
charge state from a galaxy. In particular, assigning pre-existing C⁺
at high redshift here is a controlled radiation experiment.

## Model selection

```rust
use galaxy_sim::cosmic::{Background, ThermalHistory};

let history = ThermalHistory::cold_carbon(Background::zero())?;
let receipt = history.table_receipt().unwrap();
universe.enable_stars_with_radiation(config, history)?;
```

The same history goes to `enable_divided_stars_with_radiation` or to the
serial or divided checkpoint reader. Selection is at the Rust API. No
new driver default or input chemistry is implied. The [live tests](../../../../../crates/galaxy-sim/tests/cosmic_carbon.rs)
show the complete initial conditions.

* The H/He UV history must be zero. All source epochs require 0 ≤ z ≤ 63.
  The evolving microwave background remains active.
* A cell with exactly zero metal mass follows the direct primordial
  solver including its usual cold extension and optional hot feedback
  extension. Its ordinary and two-phase source decisions are unchanged.
* Every positive mass fraction Z denotes singly ionized carbon-12, up
  to 0.003. Use the same opening Z through all internal solves. Require
  100–2,000 K, proper density from 10⁻²⁶ to 2 × 10⁻²² kg/m³, no clouds
  and density strictly below the configured G3 threshold. Both density
  bounds apply even when they differ. No floor for tiny abundances.
* The caller must justify a single-temperature atomic medium with
  negligible shielding and trapping. The assumed charge state adds
  one electron per ion. CMB absorption and stimulated emission enter
  the carbon line once. Compton exchange enters separately. There is
  no ionizing photoheating in this experiment.

Activation and restart check each owned cell. The orbit and moving
gas update run on a private trial, then owners check transported states,
solve sources and check again after feedback. Any unsupported state
prevents the entire trial from committing. This includes fresh metals
produced in a dense cell which entered the step pristine. The caller
must supply a more complete model for those histories. Direct and
generic table controls retain their original selection and identity.

## Grid and provenance

The [MIT generator](../../../../../crates/galaxy-ism/src/cooling_table/carbon.rs)
uses the published Goldsmith et al. (2012)
[level data](https://arxiv.org/pdf/1209.4536v2#page=5),
[populations](https://arxiv.org/pdf/1209.4536v2#page=7) and
[collision fits](https://arxiv.org/pdf/1209.4536v2#page=22) together
with the project's cold H/He extension. There are no imported spectra,
restricted files or external code. See [the atomic convention](../MODEL.md)
for the mass fractions, units, detailed balance, interpolation and digest.
Recreate the exact grid with `ThermalHistory::cold_carbon_axes()`.

| Axis | Nodes |
| --- | --- |
| Proper density in kg/m³ | 10⁻²⁶, 10⁻²⁵, 10⁻²⁴, 10⁻²³, 10⁻²², 2 × 10⁻²² |
| Temperature in K | 100 × 1.04ⁱ for i = 0…76 followed by 2,000 |
| Redshift | 0…63 at spacing 0.5 |
| Carbon mass fraction | 0, 0.001, 0.002, 0.003 |

The raw table identity binds all 237,744 nodes, line factors, axes,
radiation, composition and model version. The checkpoint identity adds
the [C3tab002 selection policy](../../../../../crates/galaxy-sim/src/cosmic/thermal.rs).
Thus an identical table requested with the generic opening-Z rule cannot
resume this history.

| SHA-256 | Value |
| --- | --- |
| Generated table | `042cba67ab7251bfc25340e2e50f224fd92b9f18d0f3a924897d3558eced309f` |
| Selection and table | `e3214675018ad866c22f5386e3e46c5e976454b2ce8e4685113655599120153b` |

## Source and restart checks

The [first control release](first-controls.json) stopped on a mistaken
density expectation. The [registered correction](DENSITY.md) repeated
the exact state with both G3 energy allocations. At 1.08622 × 10⁻²²
kg/m³ the no-wind setup accepted the cell, with threshold
2.86736 × 10⁻²². With wind fraction 0.25 and loading 2 the threshold
was 1.08007 × 10⁻²² and the model rejected it. The eligibility
calibration itself did not change.

All 15 source controls on the [corrected release](runs.json) passed,
including the six earlier table controls. The 15,000 K pristine case
agreed exactly with direct gas, gravity, clocks and source budgets.
The z = 12 mixed box held a common pressure. Relative thermal loss
against transport alone was zero in the pristine cells, 6.6531 × 10⁻⁵
at Z = 0.0005 and 3.4444 × 10⁻⁴ at Z = 0.0025. The largest relative
discrepancy against the implicit endpoint table rate was 5.34 × 10⁻¹³.

Serial continuation reproduced checkpoint bytes after the next step.
Changing table policy or removing the table failed. In-process peers
preserved the source budgets across a two-to-three-owner restart.
An unsupported cell on one owner rejected activation for all three.
Those checks used in-process peers. The [MPICH follow-up](mpi/README.md)
compares four-rank evolution with restarts from two writers in the
same physical regime at 16³, including collective rejection and recovery.

A trial expanding below 100 K preserved gravity and checkpoint bytes.
An independent dense, pristine trial formed 64 stellar particles in
the direct solver with positive metal production and supernova energy.
The opt-in history rejected the resulting dense enrichment and restored
the pre-step state exactly. This is a rollback test. Gas in the volume
comparison below stays in the ordinary phase.

## Physical comparison

The [registered volumes](PROTOCOL.md) contain gas and dark matter at
the cosmic mean with a uniform initial metal fraction of 0.002. They
probe homogeneous expansion and coupling to gravity and gas transport.
The [independent calculation](reference.py) solves both line populations
without interpolation and integrates thermal energy, radiative loss and
elapsed time in scale factor. It uses neutral H and He in these cold
cases. The Rust calculation retains the extended ionization solver.
Measured temperatures use the neutral H/He plus C⁺ ideal-gas heat
capacity under this same low-temperature approximation.

Use [Goldsmith et al. equations 14–15](https://arxiv.org/pdf/1209.4536v2#page=9)
to bound the line-centre optical depth. With all ions in the ground
state, the thermal Doppler width b = √(2 k T / (12 mₚ)), and a
normalized Gaussian line core, τ ≤ 2 A λ³ N(C⁺) / (8 π √π b).
Bound N by the largest density times the final physical box width
times Z/(12 mₚ). Use the lowest temperature for b. This conservative
column spans one width with all velocities aligned. Photons escape
rather than traversing periodic copies. No transfer or shielding
calculation is performed.

## Measured histories

The [REANA reduction](comparison.json) verified the 23 Rust cases on
`c3775603b` and four independent 90-digit integrations. All
[registered limits](PROTOCOL.md) passed for these boxes. The two
reference resolutions agreed to 2.05 × 10⁻¹⁵ relative or better for
elapsed time, energy and net radiation. The values below are measured
after a 2% increase in scale factor. Positive Q denotes energy lost by
the gas to radiation. Each error is relative to the 256-step reference.

| Start | Gas cells | Steps | Final T (K) | Q (J/kg) | Relative u error | Relative Q error |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 400 K, z = 12 | 4³ | 4 | 382.38750 | +21,401.01 | 1.737 × 10⁻⁵ | 0.811% |
| | 4³ | 8 | 382.38420 | +21,488.21 | 8.720 × 10⁻⁶ | 0.407% |
| | 4³ | 16 | 382.38254 | +21,531.94 | 4.390 × 10⁻⁶ | 0.204% |
| | 8³ | 16 | 382.38254 | +21,531.94 | 4.390 × 10⁻⁶ | 0.204% |
| | RK4 | 256 | 382.38086 | +21,575.97 | — | — |
| 110 K, z = 48 | 4³ | 4 | 106.51164 | −8,055.12 | 4.387 × 10⁻⁵ | 0.105% |
| | 4³ | 8 | 106.50931 | −8,051.01 | 2.203 × 10⁻⁵ | 0.0540% |
| | 4³ | 16 | 106.50814 | −8,048.86 | 1.103 × 10⁻⁵ | 0.0273% |
| | 8³ | 16 | 106.50814 | −8,048.86 | 1.103 × 10⁻⁵ | 0.0273% |
| | RK4 | 256 | 106.50697 | −8,046.67 | — | — |

Temporal orders in specific thermal energy were 0.998 for cooling
and 0.990 for radiative heating. In the high-redshift case the bath
heated the gas while expansion lowered its overall temperature. The
final proper densities were 8.57844 × 10⁻²⁵ and 4.59374 × 10⁻²³
kg/m³ respectively. The corresponding peak optical depth bounds
were 9.04 × 10⁻⁴ and 0.02434. At 16 steps the largest relative change
in mean T or density between the two spatial resolutions was
1.39 × 10⁻¹⁴. Neither field varied by more than 2.02 × 10⁻¹⁴
relative to its mean in any measured snapshot.

The reported gas and carbon inventories stayed constant in all eight
histories. The largest a²-weighted energy discrepancy was
1.48 × 10⁻¹⁴ of the opening thermal energy. Stellar mass, draws and
expected SFR density were zero. Black holes and winds were disabled
in the volume matrix, so it provides no measurement of black-hole
fuelling. [All endpoint statistics](results.json), [per-step histories](runs.json)
and [replay instructions](REPLAY.md) are available.

The agreement describes uniform gas. It does not establish spatial
convergence in structured galaxies. The gap between this line and
the [hot continuum model](../../MODEL.md) remains open, as do
multi-element ionization, nonzero UV with metals, cloud chemistry
and radiative transfer. No selected calibration, release limit or
default changed.
