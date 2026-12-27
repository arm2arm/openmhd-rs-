# What does face work miss on the moving cells?

This follow-up was designed after the static measurements on
27 December 2026 UTC. On the fixed-scale, four-step 30³ PM case the
signed face work minus gas impulse work was −1.45 × 10⁻⁹. The
absolute mechanical work error was under 3 × 10⁻¹⁹. The two
calculations describe different transfers. Gas moves through
a face in its moving frame. Its control volume also moves and
deforms in the laboratory frame.

Apply this diagnostic to all [eight histories](PROTOCOL.md) after
the main replay passes. No new evolution, source update or physical
acceptance rule is introduced. Use the same binary64 measurements
and units. For one step from a to b denote the force on body i
by Fᵢ = mᵢ gᵢ. Compare the impulse work with the trapezoidal line sum

    L = Σᵢ (a Fᵢ,₀ + b Fᵢ,₁) · Δxᵢ / 2.

Use the shortest periodic displacement of each matched ID and exclude
half-box ties. The short paths stay well within a half box. For the
gas compute Lg twice, with the volume centroid and with the generator.
Use the actual particle path for Ld. Neither gas choice is a fluid
element trajectory. Mass and shape change during the interval.

For the transported work T check the signed face sum independently
against −Σ (a Φ₀ + b Φ₁) Δm / 2 over gas owners. Here Φ is the
instantaneous mass derivative at fixed geometry. Obtain the gas-only
binding Ugg from the separate gas deposit and short self integral.
The mixed term is Ugd = Σ_g m Φ − 2 Ugg. Independently form the
point term Udd = (Σ_d m Φ − Ugd)/2 and compare their sum to the
recorded U. This is a quadratic-form identity, with no position
derivative assumption.

Use the original signed impulse works Wg and Wd. Write ā = (a+b)/2.
Break down the measured step defect Δ(Eg+Kd) + ā ΔU into

    mechanical closure     Δ(Eg+Kd) − Wg − Wd
    gas path difference    Wg − T − Lg
    point path difference  Wd − Ld
    binding difference     T + Lg + Ld + ā ΔU.

Require each arithmetic identity within 10⁻¹⁴ absolute in box units.
Report signed sums and sums of step magnitudes. Also report the
separate ā ΔU terms for gas, mixed and point binding. Replacing the
site changes the last two gas-dependent terms with opposite signs.
The difference for binding includes quadrature, force interpolation,
the path approximation and genuine shape change. It cannot isolate
one source or justify a correction. A smaller aggregate gap can
conceal local cancellations.

First run all methods in [test_work.py](test_work.py) as
`python3 -B test_work.py Work.test_NAME -v`, staging it with
work.py and review.py in separate concurrent REANA workflows with
one CPU, one thread and 1 GiB. Require all before using
`python3 -B work.py rows` to reproduce the reduction.

For the particles only, let qh = q₀ + K₀ g₀ and Δx = D qh. Check
the identity for Wd − Ld separately using the sum over masses of

    qh · [(K₀ − aD/2) g₀ + (K₁ − bD/2) g₁]
    + (K₁² |g₁|² − K₀² |g₀|²)/2.

The first line vanishes at fixed scale. Keep both signed terms.
Independently split the weighted binding change by solver components,
retaining the minus sign on the PM particle diagonal. Verify the sum
to the same absolute tolerance. The gas and particle mass derivatives
are linked by the original energy identity, so neither reconstruction
provides a separate reference force.
