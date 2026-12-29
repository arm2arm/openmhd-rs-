# Gas self-gravity and the sign of the moving-box energy error

**The original +1.304 × 10⁻¹⁰ defect is reproducible.** On the
four-step guide trajectory 76.73% comes from gas self-gravity.
Long- and short-range gas–particle terms cancel substantially.
Doubling the gas resolution along the compression changes the sign
of the total. Halving the time step at either resolution changes its
magnitude by less than 0.03%. This is evidence for a spatial work
discrepancy. The interacting magnetic volumes still lack a converged
total energy result.

## What cancels

These are signed sums of kick work plus mean scale factor times
the change of binding energy, in integrated supercomoving box units.
Each component uses the same accepted states and the actual total
midpoint kick velocities. See the [registration](PROTOCOL.md),
[first release](first.json) and [full reduction](results.json).
n counts gas cells along x. Both transverse dimensions retain three
cells and the dark matter has 27 live particles.

| Full TreePM with guide | n = 3, 2 steps | n = 3, 4 steps | n = 6, 4 steps |
|---|---:|---:|---:|
| Long gas self | +9.68533e−11 | +9.68542e−11 | +1.35002e−11 |
| Short gas self | +3.19156e−12 | +3.19165e−12 | −9.58914e−13 |
| Long gas–particle | +1.41570e−10 | +1.41561e−10 | +2.17857e−11 |
| Short gas–particle | −1.11075e−10 | −1.11103e−10 | −1.09138e−10 |
| Both point-pair terms | −1.09418e−13 | −1.09428e−13 | −1.09519e−13 |
| **Total** | **+1.30430e−10** | **+1.30394e−10** | **−7.49209e−11** |

At n = 6 the two-step total was −7.49120e−11. At n = 3 the
four-step long terms alone give +2.38305e−10 on the full path,
182.76% of the net. Evolving with long forces alone gives
+2.38312e−10. Removing the field in the full solver gives
+1.33860e−10. The guide reduces the defect by just 2.59%. The
[independent field difference](archive.txt) locates −2.69834e−12
of the −3.46611e−12 reduction in the deposited PM binding change.

The residual compares two different discrete quantities. The force
gather uses a spectral gradient. The short gas force differentiates a
rigid translation. The binding samples cells that exchange mass, move
and change width. The original [shape measurement](../../SHAPE.md)
found a large width term. Here the actual relative face work minus
gas kick work is −3.59488e−10 at n = 3 and −7.78384e−10 at n = 6
on four steps. Adding relative face work again would double count
transport and omit shape work. Changing the force to close a different
instantaneous identity previously [shifted the RMS by 34.72%](../../adjoint/RESULTS.md).
These controls support neither that change nor an extra heat source.
They leave the physical forces, fluxes, defaults and energy update intact.

## Spatial and temporal checks with the smooth long force

The [independent strip integral](material.json) uses the displaced
surfaces in [MATERIAL.md](MATERIAL.md). The mode error compares the
measured fractional comoving field response to the first-order
short-drift prediction 3.68155389e−4. The last three columns use
four steps. The strip RMS is relative to each strip's initial
physical flux. The last column uses the moving gas boxes instead.

| n | Defect, 2 steps | Defect, 4 steps | Mode error | Strip RMS | Mesh box RMS |
|---:|---:|---:|---:|---:|---:|
| 3 | +2.38320e−10 | +2.38312e−10 | 71.885% | 1.8930e−4 | 4.7253e−7 |
| 6 | +3.39509e−11 | +3.39514e−11 | 12.302% | 4.6838e−5 | 3.3545e−5 |
| 12 | −1.00244e−10 | −1.00244e−10 | 2.677% | 1.3904e−5 | 2.1544e−5 |
| 24 | −6.36490e−12 | −6.36478e−12 | 0.784% | 3.4575e−6 | 6.9069e−6 |

The final 12 to 24 comparison passes on both clocks. Absolute
defect ratios at successive doublings are 7.02, **0.339** and 15.75.
The 6 to 12 reversal is real. The cross interaction alone changes
from +2.056e−11 to −9.739e−11 on four steps. Field error ratios
are 5.84, 4.59 and 3.42. Halving the step changes the fundamental
by at most 2.05e−10 in absolute units. The n = 24 maximum
fractional strip error is 5.62e−6 or less. Its RMS is 1.344% of
the 2.57362e−4 uniform-field null error. The very small coarse
mesh-box RMS hides a large strip error. Gas crosses those faces.
The material path and the mode reference both neglect terms of
order drift squared. The full n = 6 four-step strip RMS is 4.684e−5.

## Gauge, induction and accounting

The uniform φc damping ratio differs from the analytic exponential
by 2.3082e−13 and 5.8731e−14 at two and four steps. The eight paired
pure-gradient perturbations generated peak |φc| from 2.94e−8 to
1.56e−7. The largest paired final Euclidean change in q or Bc
was below 6.94e−18 against 1e−10. This tests a longitudinal
gauge and an initially transverse guide. The [general cosmological
scalar choice](../../../magnetic-expansion/CONVENTIONS.md) and
oblique modes remain unresolved.

Across 23 baseline histories, 70 accepted intervals and 12 exact
midpoint replays, the largest fractional baryon and dark mass errors
were 1.12e−15 and 4.45e−16 or less. Peak total momentum was below
1.48e−19, individual interaction recoil below 7.10e−19, relative
mean flux error below 3.11e−15 and stage GCL error below 1.50e−15.
The largest per-step errors in gas energy less the two expansion
sources and kick work, and particle kinetic energy less kick work,
were below 1.77e−18 and 1.77e−28. The worst difference of the summed
work partition from the direct whole-history defect was below
1.87e−18. Corrected face incidence including induction targets had
accumulated absolute error below 1.32e−17.

The largest cell Euclidean difference of the accepted B* from
the conservative target was 2.956e−7 or less. At n = 24 it fell
from 1.7563e−7 to 8.7922e−8 when halving the step. The three
independent peaks of V^(1/3)|div B*|/(√a Bguide) were at most
9.97e−17 for the cell least-squares trace, 2.26e−16 for arithmetic
face fluxes and 2.26e−16 for limited face fluxes. Planar symmetry
suppresses these divergences even when the field amplitude is wrong.

## Why the long-force error rises at twelve gas planes

The [sampling follow-up](SAMPLING.md) changed only the particle
lattice along x, from three to fifteen planes, keeping the total
dark mass fixed. The [27-particle repeat](repeat.json) reproduced
the original n = 12 physical rows byte for byte up to the restart
record. The new [135-particle histories](sampling.json) pass all
four registered improvement comparisons. Signed integrated defects
for the long law follow.

| n | Gas self, 4 steps | Cross, 4 steps | Point pairs, 4 steps | Total, 2 steps | Total, 4 steps |
|---:|---:|---:|---:|---:|---:|
| 3 | +9.68547e−11 | +3.42408e−10 | −1.52500e−13 | +4.39106e−10 | +4.39110e−10 |
| 6 | +1.34999e−11 | +3.18780e−11 | −1.56200e−13 | +4.52214e−11 | +4.52217e−11 |
| 12 | −2.74189e−12 | −5.87505e−12 | −1.57435e−13 | −8.77458e−12 | −8.77438e−12 |
| 24 | −1.71432e−12 | −3.62326e−12 | −1.57755e−13 | −5.49553e−12 | −5.49534e−12 |

At n = 12 on four steps the denser particle load reduces the absolute
cross error by a factor of **16.58** and the total by **11.42**.
Gas self changes by under 6.0e−16. At n = 24 the total improves by
only a factor of 1.16. **Both coarser totals get worse.** The n = 24
mode error stays near 0.784%. Particle sampling can remove the
nonmonotone absolute error in this particular smooth-force ladder.
It also changes the sampled mass distribution. This does not isolate
a single alias frequency or justify a correction to the force, kicks
or gas heating. The full short-range cross discrepancy at n = 6
remains. A further control needs independent short quadrature and
particle refinement on the full law at fixed physical scales.

## Evidence and scope

[Reproduction instructions](REPLAY.md) include source archive and
build commands, verification of all archived digests and direct
reductions. All 74 workflows ran separately on REANA with one CPU
and thread, 2 GiB for Rust or 1 GiB for Python. The two Linux musl
release builds used rustc 1.101.0, LTO off and 16 codegen units.

| Build | Source archive SHA-256 | Evolution executable SHA-256 |
|---|---|---|
| `1d9d0e861b` | `55f00d9c873812d44557afe266afcc144de71acf2903c7bbc308816e859c339d` | `869e26d6efa2a56e0104d5de21646fc40b8aae217b8214c3df3e0f0e39bb49c2` |
| `a673ce1579` | `5b94108eba58fe850b3afac0e00bf259b6ebb11f680c753faf824e2d6090c86f` | `6020e2fa76626c2f3650417d0d91b9e2cbd0d9066b48740d756955e4e4f5c812` |

Exact workflow IDs, commands, binary and output hashes are in the
[16 Rust tests and 23 baseline histories](rows/provenance.json),
[four power tests](controls/provenance.json),
[three strip tests](material-controls/provenance.json),
[17 Rust tests and nine sampling histories](sampling-rows/provenance.json)
and [two sampling tests](sampling-controls/provenance.json).
The original four-step comparison is
`c2d29-powm1first-tree-guide-3-4.1`, the finer full comparison is
`c2d29-powm1second-tree-guide-6-4.1` and the denser n = 12 comparison
is `c2d29-powm2all-dense-guide-12-4.1`. Three interrupted uploads
were completed under their original IDs before execution. The longest
history took 111.08 s or less, with peak RSS across cases of 72,700 KiB.
Workspace formatting and Clippy with all targets and features passed.
The scoped example and reader tests ran on REANA. The entire workspace
test suite was not run.

These synchronized product cells do not qualify a matched nonlinear
volume or C3. See the [handoff](HANDOFF.md) for missing gas-only
evidence, the magnetic comparison and which source controls pass.
