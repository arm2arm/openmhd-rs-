# Where the sheet loses pressure

Run only after the [96 static comparisons](LAYERS.md) pass. Reuse
their exact executable. Rebuild every accepted state up to the
last common output of each 192-step pair. Bind 96 independent
single-threaded workers across the same nodes. Do not advance the gas.
Keep the original [failed verdict](../FACE_WORK.md) and stop rules.

Repeat the coverage, force, kick and energy checks at every state.
Require all 96 overlap records to match exactly. With periodic
reflection symmetry the net transported mass across x = 0 vanishes.
Reconstruct mass moved from i to i+1 as the cumulative old minus new
plane mass through i. Verify the absolute mass transported, the two
symmetry faces and the total face work against the original histories.
Check the recorded gas energy and the energy actually added by the
selected source. Require each absolute residual below 10⁻¹⁰ in
[G = H₀ = L = 1 units](../CROSSING.md).

For each plane, let m be its mass and q its canonical velocity.
Let d and e be the velocity changes in the first and last half kicks
from the actual 3D acceleration and exact Einstein–de Sitter factors.
Their required change in bulk kinetic energy is

    T = m_old d (q_old + d/2) + m_new e (q_new − e/2).

The face allocation W is half the work of the two adjacent fluxes
using the endpoint potentials. The exact thermal contribution due to
switching the energy source at fixed predicted fluxes is W − T.
For the velocity source it is zero. Convert to change of K = p/ρ^γ
by multiplying by (γ−1) n / ρ_new^γ, for γ = 5/3 and plane volume
1/n. The remaining change in K comes from hydrodynamic transport,
including truncation and mixing. Do not interpret that change alone
as shock heating.

To diagnose the spatial mismatch, repeat the kinetic calculation
with centred potential differences in place of g, holding both endpoint
momenta and masses fixed. Call it D. Split W − T into the measured
terms W − D and D − T. This is bookkeeping on frozen histories.
A different force would change the fluxes, particle motion and final
momenta. It cannot be qualified by this comparison.

For both sources report the first step, the last output a ≤ 0.3125
and the last accepted step shared by each pair. Sum changes in K
along each fixed plane. Identify the minimum-K plane, its accumulated
work and transport contributions, and the most negative single source
increment. Track the reconstruction of gas pressure immediately
before the last kick. Report any discrepancy or nonpositive pressure
in the reconstructed hydro states. Preserve all accepted inputs.
