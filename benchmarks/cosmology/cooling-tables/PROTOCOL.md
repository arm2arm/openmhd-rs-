# Four-axis gas exchange controls for #547

Registered 30 December 2026 UTC at parent `8085ec104`. Scope is an
opt-in rate provider for the existing `CoolingModel` and its one-cell
integrator. Preserve direct primordial, non-radiative and zero-UV
controls. No changes to galaxy or box histories, star thresholds,
checkpoint formats, production defaults or previous limits.

## Model contract

Use proper mass density ρ in kg/m³, T in K, redshift z and total metal
mass fraction Z. Interpolate linearly in each physical coordinate,
including Z = 0. Store four binary64 values per node. These are thermal
energy per mass in J/kg, electron number per m³, gross radiative loss
and gain per volume in W/m³. Include all UV heat in the gain. Exclude
CMB exchange and evaluate its signed value once at the requested z and T
with the interpolated electrons. Sum losses and gains separately. Invert
the same increasing tabulated energy at fixed ρ, z and Z.

Reject unsupported extrapolation, malformed axes and samples, ambiguous
energy inversion, UV mismatch or unrecognized table identity. Treat
[the external FG20 data](../../../docs/galaxy/COOLING_RATES_SPEC.md)
as restricted. Use only locally defined public fixtures and generated
model values. Never import or log private rates. This provider assumes
optically thin gas. No self-shielding prescription, extrapolated dense
gas, stellar EOS or cloud cooling is added here.

## Execution and gates

Only REANA builds, checks formatting, runs strict Clippy, tests, compresses
the binary and reduces measurements. Use a locked offline Linux build,
release LTO off with 16 codegen units, at most four CPUs and 16 GiB,
then one CPU, one thread and 2 GiB per control. Give each named Rust test
its own workflow and launch independent ready jobs together. Require
all rate and identity controls before the one-zone jobs and all
trajectories before comparing convergence. Never extend a failed case
into an expanding run.

1. For a manufactured table set R = ρ/10⁻²⁵, t = T/10⁴ and m = Z/0.01.
   Use axes R = [1,2,4], t = [0.5,2,5], z = [0,2,4] and m = [0,1,2].
   Set u = 10⁸ t, electrons zero, loss = 10⁻³¹ R(2+z)(1+m)t and gain
   = 10⁻³¹ R(2+z)(2+m/4). These constants test arithmetic only.
   Require exact knots. At independent interior and face points require
   ≤ 10⁻¹² relative in nonzero gross rates, u and recovered T. Scale net
   error by gross exchange at cancellation and require ≤ 10⁻¹². Recover
   the stable balance t = (2+m/4)/(1+m) within 10⁻¹² relative and
   the correct sign on either side. Require zero at exact zero and both
   CMB signs in a separate synthetic constant-electron fixture.
2. Reject invalid axes, lengths, nonfinite or negative values, decreasing
   or flat caloric curves, missing Z = 0, out-of-domain coordinates or
   energy, missing provenance, altered input identities and incompatible
   UV. Require independent reconstructions to agree bitwise.
3. Generate primordial z-dependent data from the
   [direct primordial network](../../../crates/galaxy-ism/src/cooling.rs).
   Use an explicitly synthetic radiation history with six rates scaled
   by (1+z) from [10⁻¹³,6×10⁻¹⁴,2×10⁻¹⁵,4×10⁻²⁵,5×10⁻²⁵,4×10⁻²⁶]
   in s⁻¹ then erg/s per atom. Compare total heating, cooling, u and
   electron density at ρ = 2.45×10⁻²⁵, T = 45,000 K and z = 1.25 using
   adjacent knots ± 1% in ρ and T and ± 0.02 in z. Require ≤ 1% relative
   per field. Demand exact knots. No FG20 or physical UV claims.
4. Use a separate zero-UV hot control with mass fractions
   0.76(1−Z), 0.24(1−Z), Z for H, He and fully stripped carbon-12.
   Combine direct H/He with ionic charge-squared free-free emission
   (see [Kaastra et al. §5.1](https://ned.ipac.caltech.edu/level5/Sept08/Kaastra/Kaastra5.html)
   and [the charge scaling](https://home.ifa.hawaii.edu/users/kaiser/lectures/elements.pdf#page=152)).
   Adopt the project's existing KWH Gaunt factor for all ions. This
   approximation omits carbon lines, bound states and metal photoheating.
   It is a hot continuum control, with 2×10⁷ ≤ T ≤ 10⁸ K,
   10⁻³⁰ ≤ ρ ≤ 10⁻²³, 0 ≤ z ≤ 63, 0 ≤ Z ≤ 0.03. Do not apply it to
   the cold phase or beyond its hot bound after black-hole heating.
   Require exact primordial knots at Z = 0. At ρ = 2.45×10⁻²⁵,
   T = 4.5×10⁷ K, z = 1.25, Z = 0 and 0.015, bracket with
   ρ = [2.4,2.5]×10⁻²⁵, T = [4,4.2,4.4,4.6,4.8]×10⁷ K,
   z = [0,2] and Z = [0,0.01,0.02]. Compare with direct primordial
   and independently rescaled composition, including the total free
   electrons and signed microwave loss. Require ≤ 0.2% relative in
   u, electrons, total loss and cooling time ρu/(loss−gain).
5. Advance ordinary gas with the production one-cell backward-Euler
   solver, threshold fixed at 10⁻²⁰ kg/m³ to isolate the thermal path.
   For the manufactured law use R = 1.5, z = 1, t initially 4 and
   m = 0 and 0.5. Advance for a quarter relaxation time with
   8, 16 and 32 steps in separate cases. The exact solution decays
   exponentially toward the root with time constant
   10¹⁴/[(2+z)(1+m)] seconds. Require ≤ 10⁻³ relative final error on
   the finest step, order ≥ 0.9 at each halving, and thermal balance
   relative to opening energy ≤ 10⁻¹⁰ throughout. Rebuild the table,
   verify identity and rebind after half the steps. Require bitwise
   agreement with uninterrupted stepping. This is a one-cell in-memory
   rebind, separate from a distributed file checkpoint.
6. Advance the two hot cases in item 4 for 2% of the direct reference
   cooling time with eight equal steps. Require positive cooling, no
   births or mass changes and thermal balance ≤ 10⁻¹⁰. For Z = 0 also
   require ≤ 0.2% endpoint energy difference from direct primordial with
   the same steps. Report the metal dependence without claiming
   general metal-line cooling, astrophysical accuracy or volume convergence.
