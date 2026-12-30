# Uniform ultraviolet radiation in expanding gas (#546)

Frozen before the first coupled checks. Separate, complementary
[one-zone tests](reference/PROTOCOL.md) address the ion fractions and the EOS.

## Model

Use proper source time and physical density. With q = log10(1 + z) = −log10(a),
interpolate log10 of each positive rate linearly in q. Evaluate at the accepted
hydro endpoint, after limiting the **whole** gravity/gas step at each knot,
Δq ≤ 0.005 and |Δlog10(rate)| ≤ D, default 0.05 dex. The same limits apply
with shared or individual gravity clocks. The three photoionizations are per
atom per second and the three photoheating rates are erg per atom per second
for H I, He I and He II. Include signed CMB exchange once in the existing
primordial solver. No additional heat injection, rescaling, patchy transport
or self-shielding. Retain the ionized G3 threshold calibrated at z = 0 with
zero UV in every matched run. Do not infer continuity of the dense EOS.

- `stars-zero-uv` retains the historical source and byte format.
- `stars-test-uv` uses the public five-knot synthetic history in
  [radiation.rs](../../../crates/galaxy-ism/src/radiation.rs). The step ending
  at a = 0.1 and all preceding steps are dark. This is a numerical control.
- `stars-fg20` requires the registered unscaled effective FG20 member and
  rejects starts earlier than q = 0.970. `stars-fg20-dark` explicitly extends
  backward with zero rates through that onset, including z = 63. This added
  prehistory is a modelling choice. Neither mode extrapolates the member.
  Follow [the input policy](../../../docs/galaxy/COOLING_RATES_SPEC.md#6a-private-input-api-and-artifact-boundary).
  No private data in these runs. Each operator-authorized reader would need
  a private read-only file via `OPENMHD_FG20_FILE` on every start and resume.
  A public receipt binds the member hash, policy, normalization, interpolation,
  epoch, threshold and clock. The checkpoint stores only a tagged digest.

## Prerequisites and limits

Build locked Linux root and standalone MPI manifests on REANA. Run each
Rust method in `cosmic_uv` separately. Require all five to pass. The six
synthetic knot and midpoint rates must agree within 5 × 10⁻¹⁴ relative.
Allow 10⁻¹² dex for roundoff on the slope cap. Require exact knot visits,
rejection of malformed, changed and missing inputs, exact dark budget and gas
at onset, greater heating of the dilute illuminated gas, equality of G3
thresholds and byte-identical serial restart. For MPI require a rejected
rank mismatch, missing private input and changed restart policy/receipt.
Check a changed rank count against the uninterrupted trajectory, requiring
equal final step and particle counts, finite budgets, and gas mass and
thermal energy within 10⁻⁹ relative. Record any bit differences.

## Evolved-volume experiment

Retain the C2 z = 4 parent, SHA-256
`ad00da80139ff88a8ec16dd4b2630e0c45b5b96e21e17953e176166f99f173f8`,
and [dense continuation](../formation-history/host/dense/CONTINUATION.md)
conventions. The periodic 50 Mpc/h box has 64³ gas cells and 64³ dark
particles. Select anchor 126830, a = 0.202 K08 seed, 245 kpc/h, h = 0.678,
star target 0.1, seed 17, wind fraction 0.25, loading 2 and particle blocks
with η = 0.001 and maximum bin 8. Require exact initial transfer of the
catalogues to the accuracy of the existing transfer test before evolution.
Use matching non-radiative parent bytes, with no attempt to reconstruct
illumination before a = 0.2. Run zero UV, public synthetic D = 0.05, and
D = 0.001 to a = 0.205 on 8 ranks, one thread each, 24 GiB per case.
Use a prefix ending at the compulsory seed epoch and continue on a different
rank count to check restart. Independent cases run concurrently on REANA.

Require positive final thermal energies, finite diagnostics, and absolute
relative baryon error ≤ 10⁻⁹. Report thermal change, net heating/cooling,
gas and stellar fractions, integrated formation, draws and SFR. Measure
sensitivity to D without claiming convergence from two settings. No minimum
birth, halo retention or BH activity is required for this radiation check.
This experiment tests a short, selected continuation. It cannot establish
a physical reionization history, a cosmic SFR curve or resolution convergence.
