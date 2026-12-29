# Where does the extra kinetic work come from?

Diagnostic defined 28 December 2026 after the first two projected grids,
before reducing the original face histories by location. The multiplier
changes an appreciable fraction of the impulse. Determine which part
of the original kinetic work fails to follow the mass transfers, using
the [same 256 frozen steps](../entropy/RESULTS.md). No new trajectory
or change to a past verdict is involved.

## Exact decomposition in the box frame

For each cell take the integrated momenta at the midpoints of the
opening and closing kicks. From the recorded exterior momenta and
unscaled accelerations these are P₀ = p₀ + h m₀ g₀/2 and
P₁ = p₁ − h m₁ g₁/2, with h = Δt/2. Write P and g for the arithmetic
averages of P₀ and P₁, and of g₀ and g₁ respectively. Define

    K = h Σ (P₀ · g₀ + P₁ · g₁)
    W = Σ F (ψᵢ − ψⱼ)
    C = Σ Δt (Pᵢ + Pⱼ) · nᵢⱼ (ψᵢ − ψⱼ) / (2 Δx).

F is the accepted, signed mass from i to j and ψ is the time average
of the isolated potential. Use the actual face normal in the recorded
periodic image. On this uniform grid C equals Δt Σ P · gᶜ, with gᶜ
the negative centered difference of ψ using **periodic neighbours**.
Independently check the two forms of C. The following terms sum to
K − W, the heat removed by requiring signed face work.

* The time term K − Δt Σ P · g measures the covariance across the kicks.
* The force term Δt Σ P · (g − gᶜ) compares the direct field with
  the gradient implied by centered mass transport. Separate the **outer
  cell layer of the full box** from the interior. For a component to
  count as outer, its own centered stencil must cross a periodic seam.
  Count each component once, including at edges and corners.
* The transfer term C − W replaces the centered reference by the
  actual reconstructed two-stage mass flux. This difference includes
  time centering and reconstruction as well as numerical dissipation.

Require the original native checksums, signed work, entropy changes,
centered identity and full decomposition within 10⁻¹⁰ in code units
on every step. Keep both signs and fields. The centered flux is a
diagnostic reference. It is not assumed to be a stable mass update
or a reciprocal isolated force. This split is specific to the reference
and does not establish that one new source rule will repair collapse.
