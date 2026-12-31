# Short-range work and the particle load on moving magnetic cells

**The six-plane discrepancy survives independent integration.** With
27 particles, the short gas–particle work residual is −2.81406e−11.
Replacing the native quadrature in the diagnostic changes it by only
1.52e−20. Changing the live load to 135 particles shifts the combined
long and short cross residual by +2.50159e−11. Replaying the two loads
on the *same* sparse gas trajectory gives +2.50246e−11. The effect
already appears without changing that trajectory. The six-plane
absolute total improves by a factor of 4.09 and changes sign. **On
three planes it grows by a factor of 3.37.** Neither a quadrature fix
nor a change to the default force or energy update follows from this.

## Scope and comparison

The [registration](PROTOCOL.md) tests the two explanations left by the
[earlier full TreePM results](../RESULTS.md). We take only the first
interval of the four-step clock. The sparse runs reproduce every
`STATE`, `PART` and `STEP` row of that interval byte for byte at
[n = 3](../rows/tree-guide-3-4.txt) and [n = 6](../rows/tree-guide-6-4.txt).
Their **four-step** totals remain +1.30394e−10 and −7.49209e−11.
The first has a 76.73% contribution from gas self-gravity. This probe
addresses the short cross discrepancy on the second mesh.

Gas and particle counts are 9n and 9d. Only the x sampling changes.
At fixed n the initial gas checkpoint digest is identical across d.
The f64 unit periodic cube has G = 1, total mass 3/(8π), gas fraction
0.16, ideal γ = 5/3 gas, transverse guide, shared-face curl and
fluid-driven product planes without Lloyd iterations. We use 30³ PM
cells, integrated volume CIC, Gaussian width 0.05, cutoff 0.4,
softening 0.005 and the same displaced dark lattice with initially
zero q. The Einstein–de Sitter interval goes from 0.25 to
0.25003052316719754 with drift 2.441629799252604e−4 and kick factors
3.052176980144060e−5 and 3.052270137987240e−5. See the [seed and
source order](../../PROTOCOL.md) and [gas refinement](../PROTOCOL.md).
All signed energies below are integrated supercomoving box values.
Each interaction uses the actual total midpoint kick momenta in the
work plus the mean scale factor times its change in binding energy.
The full defect subtracts both magnetic expansion source terms.

## Signed residuals on the live trajectories

| Interaction | n = 3, d = 3 | n = 3, d = 15 | n = 6, d = 3 | n = 6, d = 15 |
|---|---:|---:|---:|---:|
| Long gas self | +2.41938e−11 | +2.41938e−11 | +3.35603e−12 | +3.35601e−12 |
| Short gas self | +7.95819e−13 | +7.95818e−13 | −2.40836e−13 | −2.40839e−13 |
| Long cross | +3.53414e−11 | +8.55964e−11 | +4.94119e−12 | +7.93816e−12 |
| Short cross | −2.77741e−11 | −7.17696e−13 | −2.81406e−11 | −6.12167e−12 |
| Long point pairs | −6.83584e−15 | −1.77096e−14 | −6.84006e−15 | −1.79310e−14 |
| Short point pairs | +2.11715e−22 | +7.90766e−19 | +3.39893e−22 | +7.78287e−19 |
| **Both cross terms** | +7.56730e−12 | +8.48787e−11 | −2.31994e−11 | +1.81649e−12 |
| **All six terms, direct account** | +3.25501e−11 | +1.09851e−10 | −2.00911e−11 | +4.91373e−12 |

The six-term sum matches the direct account within 4.78e−19 in every
case. The short cross magnitude shrinks on **both** meshes. At n = 3
this removes most of its cancellation against a long term that itself
more than doubles. At n = 6 changing d shifts the short term by
+2.20190e−11 and the long term by +2.99696e−12. Gas self terms change
by under 3.1e−17 each. A small net residual depends on cancellation
and cannot establish correct work per interaction.

## Independent integration

The [slab calculation](slab.py) collapses the periodic transverse
integral analytically and integrates radial moments. The native
[polyhedral rule](../../../../../../crates/cosmology/src/mesh/volume/short_cross.rs)
integrates over faces, edges and rays. Both use eight-point Gaussian
rules on different intervals and share the specified kernel. This is
a check of the integration and its projected force for planar data.
It cannot check the choice of kernel, general nonplanar cells or
the long PM force. Peak spread in the symmetry checks is 1.12e−16
or less. The [six manufactured controls](controls/provenance.json)
include a constant sphere, the force derivative across a slab edge,
periodicity, reciprocal forces, the binding partition and rejection
of invalid geometry or exhausted budgets.

Each ΔR is the first evaluation minus the second. The last two
columns give maximum absolute differences from the four-panel
reference at either endpoint, for the base rule. Forces here are
plane-averaged x accelerations for both species.

| n, d | 1−2 panels ΔR | 2−4 panels ΔR | Base−4 ΔR | Doubled−4 ΔR | max Δg | max ΔU |
|---|---:|---:|---:|---:|---:|---:|
| 3, 3 | +3.39e−21 | −6.46e−26 | +2.03e−20 | +2.54e−20 | 3.35e−17 | 3.60e−19 |
| 3, 15 | −1.69e−21 | −2.91e−26 | +6.61e−20 | +3.22e−20 | 1.10e−17 | 4.00e−19 |
| 6, 3 | +1.69e−21 | +2.58e−26 | +1.52e−20 | +3.05e−20 | 1.87e−16 | 3.39e−19 |
| 6, 15 | +1.69e−21 | −1.69e−21 | +2.51e−19 | skipped | 2.69e−17 | 8.67e−19 |

All 2→4 checks pass. The largest acceleration and binding differences
there are 1.39e−17 and 6.78e−21, against 1e−11 and 1e−14. The largest
absolute change of R is 1.70e−21 or less against 1e−14. The native
base error is under 9.21e−8 of |R| in every case. The doubled rule
does not consistently improve the residual difference at this scale.
Values use the REANA reductions. At n = 6, d = 3, the local reader
replay gives a base ΔR of +1.36e−20 versus +1.52e−20 on REANA.
Such last-place differences matter when subtracting nearly equal
bindings. No verdict uses their ordering.

The independent short binding changes split exactly into changes of
mass, width and relative centroid position, with both orders of the
last two changes averaged. The last column combines position and the
two actual midpoint works. Add it to the mass and width columns to
recover the independent residual.

| n, d | Gas work | Particle work | Scaled ΔU | Mass | Width | Translation + kicks |
|---|---:|---:|---:|---:|---:|---:|
| 3, 3 | −4.55568e−11 | +6.41743e−16 | +1.77820e−11 | +1.41649e−12 | +4.97484e−12 | −3.41655e−11 |
| 3, 15 | +4.24738e−12 | +3.42891e−16 | −4.96542e−12 | +4.34969e−13 | −4.33800e−12 | +3.18534e−12 |
| 6, 3 | −2.76636e−11 | +4.33475e−16 | −4.77502e−13 | −3.59781e−12 | −1.78434e−11 | −6.69945e−12 |
| 6, 15 | +1.20165e−11 | +4.06145e−16 | −1.81385e−11 | −2.49696e−12 | −6.63043e−12 | +3.00572e−12 |

At n = 6, d = 3 the width term is 63.41% of the signed residual.
Changing d shifts width by +1.12130e−11, mass by +1.10084e−12
and translation plus kicks by +9.70517e−12. The force measures
a rigid translation whereas accepted gas cells also exchange mass
and deform. These finite differences locate terms in the balance.
No term was added to the gas or used to rescale a force.

## Particle sampling versus trajectories

Freeze the particles at each load's initial positions and suppress
their work. Evaluate the integrated PM and projected short cross
terms against the same two gas states and the same gas midpoint
momenta. Each row below holds the gas path fixed. Its label gives
the d used to evolve that path. The final column gives the change in
the live cross sum at that n, with particles moving. All changes
subtract d = 3 from d = 15.

| n, path | Frozen 3 | Frozen 15 | Δ long | Δ short | Δ frozen sum | Δ live sum |
|---|---:|---:|---:|---:|---:|---:|
| 3, 3 | +7.56728e−12 | +8.48782e−11 | +5.02544e−11 | +2.70565e−11 | +7.73109e−11 | +7.73114e−11 |
| 3, 15 | +7.56675e−12 | +8.48787e−11 | +5.02550e−11 | +2.70570e−11 | +7.73120e−11 | +7.73114e−11 |
| 6, 3 | −2.31995e−11 | +1.82512e−12 | +2.99700e−12 | +2.20276e−11 | +2.50246e−11 | +2.50159e−11 |
| 6, 15 | −2.35242e−11 | +1.81646e−12 | +3.11402e−12 | +2.22267e−11 | +2.53407e−11 | +2.50159e−11 |

At fixed load the change from the sparse to the dense **gas path**
is −5.37e−16 and +5.21e−16 for n = 3 at d = 3 and 15 respectively.
At n = 6 it is −3.25e−13 and −8.66e−15. Before the first kick, the
gas cross power Σm q·g at n = 3 already changes from +6.06428e−7 to
+2.37680e−6. At n = 6 it changes from +2.32293e−6 to +3.25481e−6.
The [signed contrasts](contrasts.json) indicate sensitivity to the
sampled distribution itself. The frozen changes at n = 6 differ
from the live change by 0.035% and 1.30% respectively. The frozen
calculation is a diagnostic on accepted gas paths. It provides
neither a self-consistent orbit nor a continuum reference, and the
two lattices do not identify a unique alias.

## Cost and provenance

The peak charge below includes native force evaluation, replay,
search and the full two-million-node reserve per boundary. Actual
slab nodes count **both** boundaries, the binding partition and the
frozen loads together. Elapsed time and peak RSS are for the Rust
process. Each live workflow ID is paired with its own reader
workflow in the linked receipts.

| n, d | Live REANA workflow | Max charge | Slab nodes | Seconds | KiB |
|---|---|---:|---:|---:|---:|
| 3, 3 | `c2d30x-sfull3-n3d3.1` | 102,987,216 | 50,696 | 10.97 | 66,448 |
| 3, 15 | `c2d30x-sfull15-n3d15.1` | 347,655,342 | 116,296 | 18.45 | 66,748 |
| 6, 3 | `c2d30x-sfull3-n6d3.1` | 168,117,459 | 97,352 | 20.17 | 67,252 |
| 6, 15 | `c2d30x-sfull15-n6d15.1` | 225,794,874 | 226,376 | 22.63 | 67,124 |

The doubled native rule at n = 6, d = 15 would require reserving
553,459,029 and 554,566,101 evaluations at the two boundaries,
above 500,000,000. It was skipped at both. All other doubled
evaluations fit. The largest CIC bound was 55,728 against 1,000,000.

The [replay instructions](REPLAY.md) cover the 33 separate REANA
workflows with one CPU and thread, 2 GiB for Rust and 1 GiB for
Python. The [19 Rust tests](tests/provenance.json) and
[six reader controls](controls/provenance.json) passed before the
measurements. The force derivative upload was recovered under the
original workflow ID before execution. The [sparse runs](sparse/provenance.json)
and [reductions](sparse-analysis/provenance.json) passed the archive
and arithmetic checks before the [denser runs](dense/provenance.json)
and [reductions](dense-analysis/provenance.json). Each receipt records
the individual workflow ID, command, input and output SHA-256.
Workspace formatting and locked offline Clippy for all targets and
features passed, as did strict example Clippy. The workspace test
suite was not run.

| Build input or artifact | SHA-256 |
|---|---|
| Rust source archive at `34a8f04ba6` | `a6e89acafcdab31e790f365dcb4727b90fe8787824b59b60713c1a81e52eec94` |
| musl release example | `eb2b5b94bd32770a2259b0ae3851d2ee7e02bc1e043364849c95f2eeaeefd869` |
| musl release test binary | `1269a5fc3da9ddf33efc86d7e5fd6274da1a36388584221b1ad3dfc7a1110974` |

This single interval does not establish convergence of the full
gravity law, resolve the coarse gas self term, test a new restart or
remove the [earlier failures](../HANDOFF.md). A further discriminating
control would compare the instantaneous rate of change of the
integrated long binding with its spectral gather on these same gas
states, separating mass transport and shape changes while retaining
the physical force. No larger ladder, nonlinear matched volume or C3
run was attempted or authorized.
