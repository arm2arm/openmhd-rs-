# Ordinary pressure at the onset of the two-phase EOS

Frozen design for [#546](https://github.com/arm2arm/openmhd-rs-/issues/546) on
30 December 2026. Preserve the [nine measured discrepancies](../reference/README.md).
This is a diagnostic of the pressure join in the existing model. All production
parameters and the fixed threshold in cosmological runs stay unchanged.

## Inputs and comparison

At each of `q = log10(1+z) = j/8`, j = 0,…,8, and at a = 0.2 and 0.205,
compare the zero field and the public synthetic background separately.
Use the exact value a = 0.1 for the dark side of the discontinuity.
Use physical SI f64, hydrogen X = 0.76, primordial H/He, no spatial flux,
no metals, no attenuation and a single signed Compton exchange at that
redshift. The gas has gamma = 5/3. Use the existing G3 ionized parameters.
This experiment has no external radiation data.

Report the following five prescriptions per epoch.

- **Fixed** uses the zero-UV, z = 0 fully ionized calibration used in the runs.
- **Published** evaluates the Eq. 23 approximation at that epoch.
- **Ionized** repeats the full-rate calibration with the fully ionized
  reference energy at 10⁴ K.
- **Atomic** matches the ordinary network's energy at 10⁴ K at total density.
- **Thermal** matches the energy at an ordinary thermal equilibrium,
  requiring a single thermal crossing with a restoring sign. Use the existing
  1,281-node log-temperature scan on [10³, 10⁸] K. Missing or ambiguous
  states leave gaps. No density selection across gaps, extrapolation or
  substitution of another prescription is allowed.

For the last two prescriptions let u₀ be the chosen ordinary energy,
u_c the cloud energy, u_h = u_c + u_SN/(1+A₀) and h = (u₀−u_c)/(u_h−u_c).
Require 0 < h < 1. Find zeros of the volumetric net loss at (hρ, u_h)
minus K(1−h)ρ/t₀, with K = βu_SN−(1−β)u_c. The ordinary state sees
total density and the regulating loss sees hot density. Use the
[G3 finite grid and residual scale](../../../../docs/galaxy/ISM_STAR_FORMATION_SPEC.md)
with 1,537 log-density nodes over 10⁻⁸…10⁴ H cm⁻³. Record sign brackets,
exact grid zeros once, refined roots and gaps. Accept for study only a
single crossing with two-sided signs, full coverage and scaled residual
≤ 10⁻¹². Record the ordinary thermal roots at each evaluated join.

## Checks fixed before the measurements

For each candidate with a join, inventory regulation at the join and
for the two new candidates along the G3 density ladder. Sample
ρ/ρ_th = 10^(3k/256) for k = 0,…,256 up to the density limit, including
the limit when reached. At each density use the local evaporation and
star-formation times. Check all 1,281 log₂ hot fractions on [2⁻⁴⁰, 1].
Require one upward crossing in h, scaled residual ≤ 10⁻¹² and
|Δh| ≤ 10⁻⁹ against the existing closure. Evaluate both crossing signs
at ±10⁻⁵ in scan coordinates. Require positive successive log-pressure
secants and record their range. Compare the selected pressure at the
join with each target separately. For a selected match require a relative
jump ≤ 10⁻⁸. Preserve the fixed and approximate discrepancies without
turning them into passes. For a thermal match also check the ordinary
scaled thermal residual ≤ 10⁻¹². Exercise the actual regime switch with
energy ratios 1−10⁻⁸ at threshold and 1±10⁻⁸ at 1+10⁻⁷ times threshold.
Expect ordinary at threshold, entry only on the cooler dense side with
hot T ≥ 10⁵ K, and ordinary on the warmer side.

Independently use the [Python rate equations](../reference/reference.py)
and bisection. Compare the two new match densities, the fixed and
ionized calibrations, ordinary temperatures, pressure and energy within
10⁻⁸ relative, hot fraction within 10⁻⁹ absolute at k = 0,32,64,128,192,256
where available. Keep absent thermal states separate from successful
joins. A disagreement or a missing expected epoch is a reported failure.
Keep the raw scan output in REANA, including any failed diagnostics.

Use a 2 CPU, 8 GiB locked Linux build. First run six independent inventory
controls. Then submit one workflow per background and epoch concurrently,
with a shared frozen state for all five prescriptions in a comparison.
Use one CPU, one thread and 2 GiB per control or comparison. Reduce only
the complete matrix on REANA. Record source, run IDs and checksums.

All root counts, restoring signs and slopes are sampled diagnostics under
`scanned-root-inventory-v1`. No interval isolation, derivative bounds,
connected root tube, perturbation evolution, physical UV validation or
authority to change the cosmological star-formation rule follows from them.
