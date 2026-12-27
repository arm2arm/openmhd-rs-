# Can a repeated 128 × 4 strip match the square?

This is a necessary check of the [registered comparison](PROTOCOL.md),
before launching any new history. Keep its scalar reference scale,
tolerance δ = 10⁻⁸, literal repeated rows, and transverse RMS condition.
Use all four authenticated 128² radial histories, both caps and both
gases. Use every conserved component at each saved time 6, 12 and 18.
Check both restrictions below. Passing either restriction alone cannot
validate a strip solution.

1. Divide the conserved integrals by cell area. For fixed radial index,
   azimuthal index modulo 4 and component, denote the 32 square
   values by vⱼ. A single strip value must lie in the intersection of
   all intervals vⱼ ± δ max(1, |vⱼ|). A positive gap between the
   largest lower endpoint and smallest upper endpoint rules it out.
   Save both row indices and both values. Require a strict
   contradiction using exact rational endpoints of the binary64
   witness values. Count disjoint sets for each field.
2. Let P remove each column's mean. The RMS of Pu for the repeated
   strip density u must be below δ. The per-cell comparison implies
   ‖u−v‖ ≤ δ ‖max(1, |v|)‖ for square density v, using the RMS norm.
   Since P is an orthogonal projection, ‖Pv‖ must be below
   δ (1 + ‖max(1, |v|)‖). Compute both norms directly from the cells.
   Compare the measured transverse variance with the recorded row.
   Report the first stress sample whose transverse RMS exceeds the
   more conservative bound δ (1 + √(1 + ⟨v²⟩)), using only the
   archived mean and variance for that timing diagnostic.

A single disjoint set or impossible RMS bound excludes the required
joint reproduction. In that case withhold the entire history ladder.
A failed prerequisite is distinct from a measured strip trajectory.
