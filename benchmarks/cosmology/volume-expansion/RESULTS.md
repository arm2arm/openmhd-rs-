# Reciprocal forces on deforming cells during a short expansion

All eight [registered controls](PROTOCOL.md) passed on 27 December
2026 UTC. The combined force remained below 5.04 × 10⁻¹⁹ in box units.
Both midpoint restarts reproduced the remaining samples and final
checkpoint bytes. A signed energy discrepancy survived the shorter
step. The tests cover only 27 product cells and 27 live particles on
a shared clock, with no magnetic field, cooling or changes of topology.
They do not qualify adaptive collapse or physical heating.

## Motion and force

Both uniform cases had unchanged comoving density and pressure.
Maximum acceleration was 2.46 × 10⁻¹⁵ or less. In the offset seed
the initial gas force along x was +6.14002 × 10⁻⁷ on the 30³ PM
grid and +6.30063 × 10⁻⁷ on 33³, balanced by the particle force.
Maximum relative volume changes reached 1.26 × 10⁻⁴. Unsigned
transport through moving faces ranged from 5.886 to 5.900 × 10⁻⁸
in box mass units over the drift of 1/1024.

In the expanding 30³ four-step run the final to initial fundamental
density amplitude ratios were 1.0017753333 for gas and 1.0000001823
for particles. The corresponding fixed-scale ratios were 1.0017753910
and 1.0000007291. These modes include the prescribed gas velocity.

Each comparison below changes one input at a time. The clock rows
use four steps minus two on 30³. The grid rows use 33³ minus 30³
at four steps. The first two columns of measurements give the
mass-weighted RMS change in **acceleration** at the final matched
epoch, using the base masses. The other columns give signed changes
in gas force, the gas amplitude ratio and minimum comoving pressure.

| Background and change | Gas RMS | Particle RMS | ΔFgas,x | Δratio | ΔPmin |
|---|---:|---:|---:|---:|---:|
| Fixed, clock | 1.7104e−9 | 4.5713e−11 | −1.2886e−12 | −1.9493e−8 | −4.0043e−13 |
| Expanding, clock | 1.7103e−9 | 4.5823e−11 | −1.2885e−12 | −1.9490e−8 | −4.0057e−13 |
| Fixed, grid | 1.9558e−5 | 1.8885e−5 | +1.6089e−8 | +3.2433e−10 | −2.2879e−14 |
| Expanding, grid | 1.9558e−5 | 1.8885e−5 | +1.6089e−8 | +8.1091e−11 | −5.7206e−15 |

The PM change also alters the Gaussian split and cutoff. Its larger
force response cannot be attributed solely to spatial sampling.
Repeating just the short quadrature at depth one on the 30³ final
state gave gas and particle RMS differences of 6.85 × 10⁻¹⁷ and
2.41 × 10⁻¹⁸ at fixed scale, 6.81 × 10⁻¹⁷ and 2.61 × 10⁻¹⁸ in
expansion. This is a same-state comparison on nearly cubic cells.

## Energy and gas transport

The maximum absolute error in U = Σ mΦ/2 was 5.43 × 10⁻¹⁸ or less.
U includes gas self binding and removes the particle PM diagonal.
The geometric conservation error stayed below 3.75 × 10⁻¹⁶.
The largest accumulated absolute errors in face mass reconstruction
and mechanical kick work were 3.40 × 10⁻¹⁸ and 3.90 × 10⁻¹⁹ or less.
The sum of step defects matched the endpoint account to within
2.71 × 10⁻¹⁹. No energy correction was applied.

The defect itself is Δ(Egas + Kdm + aU) − Σ Ū Δa, where the bar
denotes the endpoint mean for each step. The initial gas energy was
1.08775 × 10⁻³ in every offset run.

| Background | PM side | Steps | Σ Ū Δa | Signed defect |
|---|---:|---:|---:|---:|
| Fixed | 30 | 2 | 0 | +5.34113e−10 |
| Fixed | 30 | 4 | 0 | +5.33979e−10 |
| Fixed | 33 | 4 | 0 | +5.36199e−10 |
| Expanding | 30 | 2 | +1.02941e−7 | +1.33894e−10 |
| Expanding | 30 | 4 | +1.02941e−7 | +1.33860e−10 |
| Expanding | 33 | 4 | +1.07368e−7 | +1.34361e−10 |

Halving the step reduced the defect by about 0.025% in both
backgrounds. In every offset step, nine of 27 owners had a negative
change in log(P/ρ^γ). Gas enters and leaves those control volumes.
A change tracked by owner cannot determine irreversible heating.

## Path work

The [path diagnostic](WORK.md) separates the effect of the chosen
site from the measured total. These are signed sums for the 30³
four-step runs in the [work record](work.json).

| Quantity | Fixed | Expanding |
|---|---:|---:|
| Gas impulse work Wg | +1.32030e−9 | +3.30147e−10 |
| Work T from mass crossing moving faces | −1.31217e−10 | −3.28167e−11 |
| Line work Lg along centroids | +3.30131e−10 | +8.25510e−11 |
| Line work Lg along generators | +1.32052e−9 | +3.30204e−10 |
| Wg − T − Lg, centroids | +1.12138e−9 | +2.80413e−10 |
| T + Lg + Ld + Σ ā ΔU, centroids | −5.87404e−10 | −1.46552e−10 |
| Wg − T − Lg, generators | +1.30990e−10 | +3.27598e−11 |
| T + Lg + Ld + Σ ā ΔU, generators | +4.02989e−10 | +1.01101e−10 |
| Particle impulse minus line work | +4.03811e−17 | +3.80544e−18 |

The factor near four follows from the geometry of the three planes.
Their centroid displacements are (δxᵢ₋₁ + 2δxᵢ + δxᵢ₊₁)/4 along
each axis. A zero-sum displacement of the three generators therefore
moves each centroid by one quarter of its generator displacement.
Neither site follows a gas parcel. Switching sites reallocates the
discrepancy between gas work and binding and leaves its total unchanged.
The [assignment diagnostic](ASSIGNMENT.md) examines the full gas weights.

## Cost and replay

The maximum reported CIC candidate bound was 64,000. Base short work
reached 40,012,126 charged evaluations per field. The refined endpoints
needed 156,720,670 at fixed scale and 156,612,510 during expansion.
The largest peak resident set was 58,880 KiB. The longest case took
74.865 seconds including the restart and finer evaluation.

The [manifest](rows/provenance.json) binds the five example controls,
nine reader controls and eight runs on REANA. The Linux executable
came from `7d5f42a774`. The [five path controls](work-controls/provenance.json)
preceded that separate reduction. From this directory replay the
cumulative [trajectory report](expanding.json) and work account with

```sh
python3 -B review.py rows --through expanding | cmp - expanding.json
python3 -B work.py rows | cmp - work.json
```

All earlier work, entropy, shock and resolution limitations remain.
Larger cell counts, longer histories, general polyhedra and mixed
clocks still require separate evidence.
