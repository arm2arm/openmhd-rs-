# Which UV histories are admissible here?

The [public calculation](PROTOCOL.md) tests coupling to a
manufactured changing background. It uses no private input.
It cannot establish that the real intergalactic medium followed
this thermal history.

## FG20 provenance and early times

The [adopted input contract](../../../../docs/galaxy/COOLING_RATES_SPEC.md#6-selected-fg20-history-bytes-interpretation-and-license-audit)
selects the unrescaled effective default member of the
[author's FG20 release](https://galaxies.northwestern.edu/uvb-fg20/).
The archive name mentions rescaling, but its default, heating
rescaled by 0.68, and optically thin members are different models.
The [recorded source review](../../../../docs/galaxy/ISM_COOLING_POLICY_REVIEW.md)
pins the author README, member, paper and versions. The author
download page could not be revalidated from this session.
The scientific interpretation below uses the author's
[arXiv v2 paper](https://arxiv.org/abs/1903.08657v2).

* The effective history describes a spatially uniform background
  in photoionization equilibrium. It encodes simultaneous H I and
  He I reionization and a later He II transition. The start of
  the compact H I transition is z = 7.8 + 0.5 = 8.3. See
  [FG20 §3.1, equations 22–24](https://arxiv.org/pdf/1903.08657v2#page=12)
  and [§3.3, equations 33–34](https://arxiv.org/pdf/1903.08657v2#page=14).
* The registered table covers q = log₁₀(1 + z) through 0.970,
  or z ≈ 8.33254. Before that support, setting the external
  background to zero is a **separate model choice** supported by
  the nominal onset. It is not a measured table value. A start at
  z = 63 must explicitly select a dark prehistory or be rejected.
  The CMB continues to evolve. The dark-through-onset convention
  includes the interval whose right boundary reaches the first
  knot in cosmic time. The table still defines the limiting value
  on the illuminated side. Never interpolate in log space across
  an exact zero, extrapolate the first segment or interpret a
  failed lookup as darkness. The synthetic switch at z = 9 is
  independent of the FG20 axis.
* The three heating inputs already incorporate reionization
  heating. Multiply each by the density of its own absorbing
  species once. The result is a volumetric gain. Do not apply a
  second ionization or temperature impulse, an electron factor
  or a second amplitude rescaling. See [FG20 equations 7–8](https://arxiv.org/pdf/1903.08657v2#page=4)
  and [§3.2](https://arxiv.org/pdf/1903.08657v2#page=13).
  Keep the signed CMB term separate from the KWH atomic losses.
  This model omits radiative transfer, residual cosmological
  ionization at very early times, a spatially varying local field,
  non-equilibrium ionization and self-shielding.

## Private execution remains blocked

On 30 December 2026 a metadata and digest check located an
existing regular file with the selected member name. Its 15,210
bytes matched the [published project digest](../../../../docs/galaxy/COOLING_RATES_SPEC.md#6-selected-fg20-history-bytes-interpretation-and-license-audit).
A matching file establishes identity. It grants no redistribution
rights. The earlier G3 [one-zone report](../../../g3/one-zone/README.md#density-above-which-stars-form)
records derived FG20 densities at z = 0 and 2. Those values do
not establish authorization or storage controls for a new job.

The [third-party policy](../../../../THIRD_PARTY.md) and
[private-input requirements](../../../../docs/galaxy/COOLING_RATES_SPEC.md#6a-private-input-api-and-artifact-boundary)
record operator-supplied scientific use and unresolved redistribution
rights. No project execution packet could be identified that
verifies the REANA reader principals, read-only capability, log
and artifact visibility, retention, backups, scratch cleanup
and allowed exports. The local mode alone does not establish
private access. General permission to run tests covers no such
storage or distribution decision.

**PrivateInputPolicyUnverified.** No archive or member went to
REANA. No rate samples, private path or secrets enter this
evidence. A future private run needs the controls above,
the same immutable member checked again on restart and an
allowlist covering only derived scientific output and public
identity. A checkpoint cannot substitute a cached rate vector
for the external input.

## Star formation and the effective equation of state

[Springel & Hernquist (2003), equations 15–23](https://arxiv.org/pdf/astro-ph/0206393#page=6)
obtain the onset density by requiring continuity of effective
pressure with ordinary gas at 10⁴ K, using a density-squared
scaling for net cooling. External heating changes the ionization
state and loss function. The CMB term also has a different
density dependence. Both invalidate a general cancellation of
density in that scaling.

For the matched comparisons the **mass eligibility** gate is
the existing G3 ionized 10⁴ K reference calibrated with zero
UV and z = 0 CMB. The fixed choice isolates the effect of
radiation at identical eligibility. It cannot guarantee pressure
continuity when the background changes. The actual two-phase
calculation still uses hot-phase density and the current source
law. Density alone does not guarantee entry into the cloud
regime. The [G3 source](../../../../crates/galaxy-ism/src/source.rs)
also checks energy and the obtainable hot equilibrium.

The [independent calculation](reference.py) takes S as net
supernova gain per formed mass divided by the onset formation
time. For hot mass fraction f and total density ρ the condition
is

    f [atomic loss + signed CMB loss − photo gain] at fρ = (1 − f) S.

Each bracketed term is per hot mass. For a newly calibrated gate
solve for ρ at fixed f = (u₄ − u_c)/(u_hot − u_c). For the
existing gate keep ρ and solve for f. The mean energy relative
to u₄ is the same ratio as effective pressure at fixed density.
Also report the actual ionization-equilibrium thermal energy
at 10⁴ K. A fully ionized reference at 10⁴ K is a convention.
It need not agree with the ordinary gas. No inferred gate enters
the simulation, and the synthetic optically thin response cannot
calibrate shielded, enriched or molecular gas.
