# Fixed C⁺ in cold atomic gas

Registered before running controls for [#547](https://github.com/arm2arm/openmhd-rs-/issues/547).
Add a separate, opt-in table for 100–2,000 K, zero H/He UV rates, fixed
singly ionized carbon-12 and an optically thin 158 μm line. The line uses
[Goldsmith et al. (2012), version 2](https://arxiv.org/pdf/1209.4536v2),
§2 and equations 2–3, 6–10, 40 and 42. Compute the H and electron
collisions at the same kinetic temperature. Use an isotropic CMB and
unit escape probability. Include H/He atomic losses and Compton exchange
with all free electrons, each once. Keep the line outside the UV heating
field. Interpolate the positive factor multiplying ρ² Z and the difference
of the gas and CMB Boltzmann factors. Evaluate that difference at query
time, including when inverting energy. Do not mix the cold and hot tables.

Use SI, binary64 and γ = 5/3. Here Z is carbon mass fraction, with
X = 0.76(1 − Z), Y = 0.24(1 − Z). Restrict ρ to 10⁻²⁶–10⁻¹⁶ kg/m³,
Z to 0–0.003 and z to 0–63. These density, abundance and epoch bounds
limit the experiment. A high z supplies a hot radiation bath for the
sign test. No physical enrichment at that redshift is presumed. We impose
the ion fraction, neglect H₂, dust, shielding, trapping, stellar
irradiation and evolution of the carbon charge. No stellar threshold,
default, phase model or earlier limit changes.

## Release and controls

Use the locked Linux REANA build. Check formatting, strict Clippy for
galaxy-ism and the release unit binary's inventory before running any
test. Use one concurrent workflow per independent control and one per
independent trajectory after the controls pass. Repeat the 22 existing
[cooling tests](../PROTOCOL.md) with their original limits and unchanged
table identifiers. Run all scientific calculations and the separate
receipt and numerical reduction on REANA.

1. Reject invalid axes and any extrapolation in ρ, T, z, Z and specific
   energy. Reject an incompatible UV history and an altered identity.
   The same physical nodes with the line removed must have a different
   identity, even with identical descriptive labels. Confirm that the
   line and UV channels cannot be confused.
2. At every Z = 0 knot of the small grid, require bitwise agreement in
   u, electron number and thermal exchange with the extended direct
   primordial solver. At finite Z check T → u → T within 2 × 10⁻¹²
   relative. Check the high and low density endpoints.
3. Independently solve the statistical equilibrium populations and
   compute gas loss as the difference of collisional excitations and
   de-excitations. Compare u, electrons, signed line, signed Compton,
   total exchange and ρu/|net| to 10⁻¹¹ relative at enriched knots.
   The separate reduction repeats the population comparison in decimal
   arithmetic with at least 60 significant digits. The neutral H/He
   approximation in this second check neglects its exponentially small
   ionization at these temperatures.
4. Sample 48 interior points. Take every combination of densities
   10⁻²³, 10⁻¹⁹ and 4 × 10⁻¹⁸ kg/m³, temperatures 106, 177, 470 and
   1,800 K, redshifts 3.25 and 44.5 and Z = 0.0005 and 0.0025.
   The surrounding knots are ±2% in ρ and T, ±0.25 in z, and ±0.0005
   in Z. Require the same sign of exchange, relative errors at most
   0.003 in all six fields and at most 2 × 10⁻¹² in the T round trip.
5. On a coarse grid with z and T off their nodes at equilibrium, require
   exact zero signed line and Compton terms when T = 2.72548(1+z) K.
   Require heating below and cooling above this temperature at offsets
   of ±1 K and ±10⁻⁹ K. Include the implicit solver's energy coordinate
   in the sign test. The Z = 0 gas must have zero line signal throughout.

## Fixed-volume trajectories

Use the actual ordinary-gas source, with the same test-only
10⁻²⁰ kg/m³ threshold as the earlier one-zone fixture, ρ = 2 × 10⁻²³
kg/m³ and Z = 0.002. At redshift 3 cool from 400 K. At redshift 60
heat from 110 K. Keep z, ρ and Z at grid nodes and use 0.25 K spacing
from 100 to 500 K. Advance 0.1 times the initial ρu/|net| in 8, 16 and
32 equal backward Euler steps. Require one accepted step per call, no
stars, no change to gas or metal mass, no sign reversal, no crossing the
radiation temperature, and thermal balance within 10⁻¹⁰ of the initial
energy. Regenerate and identity-check the table at halfway and repeat
the endpoint bit for bit.

Against the independent two-population rates integrated by classical
Runge–Kutta, require order at least 0.9 per halving and 32-step relative
energy error at most 10⁻³. Require reference endpoints with 256 and
512 steps to agree to 10⁻¹¹ relative. Verify the starting energy and
elapsed time independently to 10⁻¹¹ relative. Preserve any misses.
These tests give no enriched expanding-volume or production qualification.
