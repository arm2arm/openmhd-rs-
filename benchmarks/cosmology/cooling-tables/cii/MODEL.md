# Cold atomic gas with carbon-12 held singly ionized

Use [CoolingTable::cold_carbon](../../../../crates/galaxy-ism/src/cooling_table/carbon.rs)
only for an optically thin, single-temperature parcel in which the fixed
C⁺ assumption is appropriate. This generator and the tests are original
MIT-licensed project code. They evaluate published formulae, with no
external data file, spectrum, code or restricted rates to redistribute.
The model is identified as version 1 and binds the zero H/He UV history.

## Atomic input

The two-level model follows Goldsmith, Langer, Pineda and Velusamy
([2012, ApJS 203, 13](https://doi.org/10.1088/0067-0049/203/1/13)).
We used [arXiv:1209.4536v2](https://arxiv.org/abs/1209.4536v2), dated
15 October 2012. The [level data in §2](https://arxiv.org/pdf/1209.4536v2#page=5)
give a gap θ = 91.25 K in temperature units, an upper to lower
statistical weight ratio g = 2 and a spontaneous decay rate
A = 2.3 × 10⁻⁶ s⁻¹. Use the same θ for the energy per event and the
Boltzmann factors. The two downward coefficients in cm³/s come from
[equations 40 and 42](https://arxiv.org/pdf/1209.4536v2#page=22).

| Collider | Coefficient with T in K | Published fit interval |
| --- | --- | --- |
| Neutral H | `7.6e-10 (T/100)^0.14` | 20–2,000 K |
| Free electrons | `8.7e-8 (T/2000)^(-0.37)` | Approximately 100–20,000 K |

The generator takes their intersection, 100–2,000 K. The other closed
limits are experimental bounds of 10⁻²⁶–10⁻¹⁶ kg/m³ in proper density,
0–0.003 in Z and 0–63 in redshift. The actual grid can be narrower.
There is no clamping or switch to another cooling model. Temperature
and energy outside the table fail even inside an implicit trial step.

## Composition and thermal energy

Metallicity Z means that a mass fraction Z is C⁺, entirely carbon-12.
Atomic hydrogen and helium have mass fractions 0.76(1 − Z) and
0.24(1 − Z). Use the existing [KWH96 cold extension](../MODEL.md)
at density ρ(1 − Z). At zero UV the ionization and recombination terms
have a common electron factor, so the H/He equilibrium fractions are
independent of electron density. Add one free electron per carbon ion
before evaluating H/He cooling, Compton exchange and line collisions.
The [solver](../../../../crates/galaxy-ism/src/cooling.rs) evaluates the
same H/He channels including when the original electron count underflows.

Take nC = ρ Z / (12 mₚ) ions per m³. Count H and He nuclei, carbon ions
and all free electrons in the total particle number n. The ideal gas
stores kinetic energy u = n k T / [ρ(γ − 1)], with γ = 5/3. The steady
line populations store no time-dependent excitation energy in this
closure. We impose the carbon charge without solving the production,
recombination or ionization energy of C⁺. There is no carbon continuum,
molecular gas, helium impact excitation of carbon, dust or other
metal line in this control.

## Radiation and detailed balance

With [equations 2–9](https://arxiv.org/pdf/1209.4536v2#page=7), set the
photon escape probability to one and let the radiation be an isotropic
black body at Tᵣ = 2.72548(1+z) K. Define q = exp(−θ/T),
b = exp(−θ/Tᵣ), and G = b/(1 − b). With the two densities in cm⁻³,
the total downward collision rate D = nHI RHI + ne Re is in s⁻¹.
The upward collision rate is U = g q D. For lower and upper level
populations L and H in m⁻³, the independent control solves

```text
H/L = (U + g A G) / (D + A (1 + G))
L + H = nC
loss = k θ (L U − H D)
```

The [90-digit control](measure.py) also checks agreement with the net
photon production k θ A [H(1 + G) − g L G]. Positive loss cools the gas.
The table eliminates the population variables and stores a positive
factor F at each node, including at zero metallicity.

```text
F = (k θ / (12 mₚ)) g (D/ρ) A / [(1 − b) (1 + g q) D + (1 + g b) A]
line loss in W/m³ = ρ² Z F (q − b)
```

The [four-axis interpolation](../MODEL.md) applies independently to
F, specific energy, electron density and the H/He gross channels. The
line term uses the requested ρ, Z, z and T, including when inverting
specific energy. It evaluates q − b as −q expm1[θ(Tᵣ − T)/(TᵣT)].
Thus interpolation cannot move the sign change away from Tᵣ or introduce
finite line emission at Z = 0. This property alone does not ensure the
correct amplitude on a coarse grid.

The signed `carbon_line` channel already includes CMB absorption and
stimulated emission. The separate `microwave` channel is the existing
Compton electron exchange. Each contributes once to
`Evaluation::exchange()` on the appropriate side of the ledger.
`Sample::heating` remains UV heating only and is zero here.

## Identity and use

The [ordinary table digest](../MODEL.md) covers the four original
fields, axes, composition, zero UV identity and model labels. SHA-256
for the line model covers, in order, the ASCII domain string
`openmhd-cooling-cii-v1/rho^2-Z-boltzmann-difference`, that 32-byte
digest and all F values as little-endian binary64 in [z][Z][ρ][T]
order. Reusing the descriptive labels on a plain table does not restore
its line identity. The [results](results.json) give the generated table
digests. Bind to the measured abundance, with no passive metal override.

```rust
let table = CoolingTable::cold_carbon(axes)?;
table.verify(expected_identity)?;
let local = table.bind([0; 32], redshift, carbon_mass_fraction)?;
let state = local.from_energy(proper_density, specific_energy)?;
let net_loss_per_volume = state.exchange().net();
```

Density does not determine optical depth. The caller must establish
a sufficiently small column and an atomic gas without important
shielding or trapping. Dense nodes test the collisionally saturated
regime at assumed unit escape probability. They do not specify a
cooling law for dense molecular gas. A model for intermediate
temperatures and the ionization history would be needed before
connecting this experiment to the separate [hot continuum](../MODEL.md)
or a cosmological source history.
