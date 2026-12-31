# Four-axis table contract

The [lookup](../../../crates/galaxy-ism/src/cooling_table.rs) is a pure
Rust `CoolingModel` provider shared by callers in a single process or on
MPI ranks. It has no mesh, state cache, rank-dependent constants or I/O.

## Inputs and policy

Use one common `CoolingTable` for the history. `CoolingTable::new` accepts
an owned `Axes`, a flattened vector of `Sample` and a `Provenance`. The
storage order, from slowest to fastest, is z, Z, ρ, T.

| Axis | Meaning | Bounds |
| --- | --- | --- |
| z | Radiation and CMB redshift | Nonnegative |
| Z | Mass fraction of all elements heavier than helium, independent of z | Starts at zero, at most one |
| ρ | Proper mass density of thermally active gas in kg/m³ | Strictly positive |
| T | Gas temperature in K | 0.01 to 10¹⁰ |

All axes must be finite and strictly increasing. At least two entries
are required per axis except the primordial singleton Z = 0. Coordinates
are linear physical values. The actual table limits always apply, even
when inside these outer bounds. Values one floating-point step outside
a bound fail. Do not silently clamp a cold cloud or gas heated beyond a
table by a black hole. Dense or shielded gas requires an independently
supported model. This provider assumes optically thin emission without
a shielding correction.

Each sample stores exactly four physical binary64 fields.

1. Specific thermal energy u in J/kg, positive and strictly increasing
   along each T column.
2. Free electrons per m³, including those from metals.
3. Gross cooling C in W/m³.
4. Gross heating H in W/m³ including **all** UV heating.

Every field must be finite and nonnegative. Leave all CMB exchange out
of both gross fields. UV identity zero requires zero heating. The
caller owns the material definition and must register the source and
usage terms. A digest identifies inputs and cannot validate a license
or the physical suitability of arbitrary samples.

For a given epoch and abundance use `table.bind(uv_identity, z, Z)`.
The returned `BoundCooling` implements the existing `CoolingModel` used
by `Interstellar`. Its `evaluate(ρ,T)` and `from_energy(ρ,u)` return the
electron number, gross rates, u and the signed CMB term. Use
`exchange(ρ,u)` directly for the source step. Rebind when z or Z
changes. The caller must pass the hot or ordinary gas density and the
applicable abundance for that solve. The fixed-temperature cloud
reservoir has no lookup.

For each of two temperature planes, linearly interpolate the four
fields first in ρ, then in Z and then in z. Blend the results linearly
in T. This keeps the zero-metal face exact and supports nonpositive net
loss without taking its logarithm. At given ρ, Z and z, invert the same
piecewise-linear energy by binary search. Reject unresolved intervals.
No root interpolation is done in a signed net rate. Use the existing
[Compton function](../../../crates/galaxy-ism/src/cooling.rs) once at
the interpolated electron density and actual query temperature and
redshift. If its result M is positive, add M to C. Otherwise add −M to
H. The optional [cold carbon model](cii/MODEL.md) also interpolates
a positive coefficient in a separate array. It adds its signed line
exchange, including CMB pumping, once on the appropriate side of the
ledger. The source integrator receives both gross transfers.

## Identity

The base SHA-256 digest covers the following ordered sequence. The byte
strings have no terminators. `CoolingTable::identity` returns this digest
for all four-field tables. The [cold line extension](cii/MODEL.md#identity-and-use)
also binds its extra coefficient and the radiative balance convention.

1. ASCII `openmhd-cooling-v1/linear-z-Z-rho-T/optically-thin/SI/u-ne-C-Huv/CMB-Cen-2.72548`.
2. All 32 bytes of the radiation-history identity. All-zero bytes
   designate the historical zero-UV control.
3. UTF-8 fields for model, version, usage and composition, each
   preceded by its unsigned little-endian 64-bit length in bytes.
4. Each axis in storage order, with its unsigned little-endian 64-bit
   count and all little-endian binary64 values in order.
5. The samples in storage order, each as four little-endian binary64
   values in order u, electrons, C, H.

A new radiation profile or interpolation convention needs its own
identity. A caller loading a checkpoint must compare all 32 bytes using
`verify` and reject a different radiation identity before mutating live
state. All MPI participants must agree on those bytes collectively.
Neither table hydration nor peer communication is performed by this
crate. The one-zone controls check the immutable identity and rebinding
interface. The enclosing source driver has [separate checkpoint and
collective agreement controls](coupled/README.md) for primordial and
hot tables. The cold line has been exercised only at parcel level.

## Reproducible model generators

The [generators](../../../crates/galaxy-ism/src/cooling_table/generate.rs)
are original code under the [project MIT license](../../../LICENSE).
The reported tests derive every knot on the worker from that code or
public manufactured controls. No third-party data file or spectrum
enters the evidence. The unit test with an artificial radiation
background uses the six rates in the [protocol](PROTOCOL.md). Its
identity is SHA-256 of `synthetic-scale-1+z-20261230-v1`. The artificial
interpolation table uses a test identity of 32 repeated bytes 0x53.
These two inputs serve different controls.

- `CoolingTable::primordial` samples the existing H/He ionization
  solution with X = 0.76, Y = 0.24 at every node. The
  [KWH network and source audit](../../../docs/galaxy/COOLING_RATES_SPEC.md)
  supply the ten cooling channels, including the corrected negative
  dielectronic exponent, and the evaluation of UV heating. The caller
  supplies an authorized radiation evaluator and matching identity.
  Queries beyond that history fail generation. The original optional
  cold and hot extensions apply if the supplied T grid reaches outside
  10³ to 10⁸ K. Such knots are explicit model extensions.
- `CoolingTable::hot_carbon` is a bounded **zero-UV** continuum
  experiment. At given temperature the collision-only H/He ion
  fractions are independent of free-electron density in this network.
  Dilute each H/He target by (1−Z) and let
  `n_C = ρ Z / (12 m_p)`. Adopt a fully stripped carbon ion of mass
  `12 m_p` for every carbon nucleus. With unmodified H/He electron and
  total particle number densities e₀ and p₀ in m⁻³, take
  `e = (1−Z)e₀ + 6 n_C` and `p = (1−Z)p₀ + 7 n_C`. The monatomic
  thermal energy is `k_B T p / [(γ−1)ρ]`. Multiply the direct H/He
  loss by `(1−Z)e/e₀`. Add the carbon free-free term
  `10⁻¹³ Λ_ff(T) e (36 n_C)` in W/m³, using the existing KWH
  coefficient in erg cm³/s. The factor 10⁻¹³ applies two density
  conversions and one volume power conversion. The charge-squared
  weighting follows the
  [thermal bremsstrahlung formula](https://home.ifa.hawaii.edu/users/kaiser/lectures/elements.pdf#page=152)
  and the [sum over ions](https://ned.ipac.caltech.edu/level5/Sept08/Kaastra/Kaastra5.html).
  Applying one KWH Gaunt factor to all ions is an approximation.
  Use only 2×10⁷ to 10⁸ K, 10⁻³⁰ to 10⁻²³ kg/m³, z from 0 to 63
  and Z from 0 to 0.03. These are engineering restrictions. This
  control omits bound carbon, metal lines, abundance patterns,
  shielding and a metal ionization network. It cannot describe gas
  cooling into a star-forming phase.
- `CoolingTable::cold_carbon` is a separate [C⁺ line control](cii/MODEL.md)
  over 100–2,000 K with electrons and neutral H as collision partners.
  The ion charge is fixed, the H/He UV history is zero and CMB line
  pumping is distinct from Compton scattering. Never interpolate
  between the cold and hot experiments.

The [one-zone reference](../../../crates/galaxy-ism/src/cooling_table/tests/zones.rs)
computes a second hot-gas value at the requested state by solving
H/He directly at the diluted density. It adds carbon in cgs units
and converts the result to SI. This is independent of the interpolation
and shares the underlying primordial network. It tests the composition
calculation without establishing the accuracy of the assumed plasma.
