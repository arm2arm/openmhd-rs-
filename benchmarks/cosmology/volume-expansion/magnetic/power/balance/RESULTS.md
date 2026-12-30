# Do centroid motion and gas transfer explain the energy defect?

**No.** On the original four-step guide case the two terms predict
+2.76538e−10, over twice the observed +1.30394e−10. On six planes
they predict +8.81380e−11, the wrong sign for the observed −7.49209e−11.
Including the change of cell widths recovers the sign on both meshes.
The remaining errors are 0.342% and 2.773% of the respective
defect magnitudes. Both still fail the 1e−14 absolute arithmetic
comparison. No energy correction was applied.

## What changed with resolution and field

The change in binding due to mass transfer accounts for **87.06% of
the signed change** between the two four-step guide histories.
It shifts by −1.78751e−10 while the measured defect shifts by
−2.05315e−10. The width and centroid terms shift by −1.43908e−11
and −9.64976e−12. This distinction matters. Width changes are
essential to the absolute balance even though mass transfer changes
the most between the two meshes.

At three planes, removing the guide increases the four-step defect by
+3.46611e−12. The mass term changes by +3.46033e−12, or 99.83% of
that signed difference. These percentages describe cancellation on
these measured paths. They cannot establish a unique cause of the
resolution or field dependence in general flows.

## Quantity measured

The [protocol](PROTOCOL.md) compares signed work in the integrated
supercomoving box. For every interval we measure

    R = Δ(E*gas + Kdm) − W_B,open − W_B,close + t ΔU

where t is the arithmetic mean of the endpoint scale factors. U includes
long and short gas self-gravity, gas–particle binding and both point-pair
terms. The two magnetic source works are removed exactly once. Positive
R means an energy surplus. No measurement is applied to the simulation.

The [power fixtures](../PROTOCOL.md) use the displaced seed in a periodic
unit cube with 9n gas cells, 27 live dark particles and the same PM 30³
Gaussian split in each run. G = 1, total mass = 3/(8π), gas fraction =
0.16, ideal γ = 5/3, spline softening = 0.005, Gaussian length = 0.05
and cutoff = 0.4. The f64, synchronized Einstein–de Sitter histories
run from a = 1/4 to (2 − 1/2048)⁻² over drift 1/1024. The guide
has comoving amplitude 0.25√Mgas along y, with initially zero periodic
potential and cleaning scalar. The zero-field case uses the same
material pressure. See the [source order](../../PROTOCOL.md).

The three partial predictions use only accepted trajectories, their
geometry, masses, gravitational fields and measured face transfers.

* **C** measures the difference between translation with generator
  planes and translation with cell centroids, weighted by the
  derivative of the binding. The two velocities differ even on a
  fully fluid-driven mesh because each face is a perpendicular bisector.
* **M** is the binding change from actual signed mass exchanges.
  Each exchange from i to j is weighted by the potential at j minus
  that at i, integrated between boundaries. This sign follows the
  change of binding. The older `STEP face` quantity uses the opposite
  sign and endpoint potentials weighted by their own scale factors.
* **S** is the change from varying cell widths at fixed centroid
  and mass. The potential derivatives use the [integrated CIC
  projection](../long/PROTOCOL.md) and an [independent transverse
  short integral](layers.py) including both members of each slab pair.

The straight segment in mass, width and centroid specifies an
attribution of the finite binding difference. A different path can
redistribute terms. C, M and S are evaluated without using R as an
input. The complete comparison retains the native point-pair work.
It is an accounting check on measured trajectories. It does not test
the continuum accuracy of the force.

## Signed history sums

| Field | n | Steps | Observed R | Centroid C | Transfer M | Width S | R − (C+M) | R − (C+M+S) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Guide | 3 | 2 | +1.30430e−10 | +2.47228e−10 | +2.94340e−11 | −1.46618e−10 | −1.46232e−10 | +3.85533e−13 |
| Guide | 3 | 4 | +1.30394e−10 | +2.47182e−10 | +2.93563e−11 | −1.46590e−10 | −1.46144e−10 | +4.46504e−13 |
| Guide | 6 | 2 | −7.49120e−11 | +2.37097e−10 | −1.49310e−10 | −1.60996e−10 | −1.62699e−10 | −1.70331e−12 |
| Guide | 6 | 4 | −7.49209e−11 | +2.37532e−10 | −1.49394e−10 | −1.60981e−10 | −1.63059e−10 | −2.07763e−12 |
| Zero | 3 | 4 | +1.33860e−10 | +2.47190e−10 | +3.28167e−11 | −1.46597e−10 | −1.46147e−10 | +4.50782e−13 |

Adding M increases the absolute error on three planes and reduces it
on six. Adding S helps in all five histories. The same sign reversal
with n persists on both clocks. No partial prediction meets the
registered limit on any of the 16 intervals or five accumulated histories.

The remaining difference includes the spectral gather minus the rigid
binding gradient, changes from opening plane velocities to fluid
midpoint velocities, clock weights, variation of the gradient along
the interpolation and both native point-only terms. These are signed
contributions to the residual, without compensation. The last column
subtracts their sum from R − (C+M+S).

| Field, n, steps | Gather | Fluid | Clock | Gradient | Point pairs | R − complete |
|---|---:|---:|---:|---:|---:|---:|
| Guide, 3, 2 | +6.16942e−13 | −1.22001e−13 | −9.43e−18 | +1.89e−17 | −1.09418e−13 | +3.89e−19 |
| Guide, 3, 4 | +6.16942e−13 | −6.10134e−14 | −2.36e−18 | +4.73e−18 | −1.09428e−13 | +4.02e−19 |
| Guide, 6, 2 | −2.34216e−12 | +7.48117e−13 | +6.34e−17 | +1.73e−16 | −1.09501e−13 | +1.06e−19 |
| Guide, 6, 4 | −2.34219e−12 | +3.74018e−13 | +1.59e−17 | +4.32e−17 | −1.09519e−13 | +2.11e−19 |
| Zero, 3, 4 | +6.16974e−13 | −5.67674e−14 | −2.30e−18 | +4.74e−18 | −1.09427e−13 | +9.84e−20 |

## Checks against independent measurements

The [reduction](summary.json) covers 1,782 signed face records.
The volume and face forms of M agreed to 1.46e−21 per interaction
component. The maximum absolute centroid or width prediction error
was 1.89e−16. The largest change under quadrature refinement was
4.04e−24. Reconstructed component binding and kick work differed
from native values by at most 3.80e−19. Each of these checks met
the registered 1e−14 arithmetic limit.

| Comparison | Intervals within 1e−14 | Histories within 1e−14 |
|---|---:|---:|
| C | 0/16 | 0/5 |
| C+M | 0/16 | 0/5 |
| C+M+S | 0/16 | 0/5 |
| Complete accounting | 16/16 | 5/5 |

M reduced the absolute discrepancy in six intervals, all at n = 6.
S reduced it in all 16. The maximum absolute residual for the complete
account was 6.20e−19 per interval and 4.03e−19 per history. In the
four-step guide histories the largest remaining term after C+M+S is
the difference between spectral-force work and work from translating
the deposited binding. It changes sign with the gas resolution.

## Replay failure and paired comparison

The original checkpoint digest gate **failed in all five cases**.
The [failed readers](attempt.json) rejected the combined physical
and digest comparison before producing a reduction. The checkpoint
writer embeds the executable fingerprint, and adding logging changed
that fingerprint. The [paired follow-up](PAIR.md) therefore retained
the failure and compared the two modes of a single executable on the
same five cases. All 423 physical output lines matched the historical
ones exactly. The five final and three midpoint digests matched
between the logged and unlogged modes. Each four-step run also checked
resumed diagnostics and final bytes internally. The original build's
checkpoint payloads were unavailable for comparing unprinted state.

The [separate archive reduction](ARCHIVE.md) uses earlier first-interval
data and the volume form of M. It includes a higher particle count,
with no additional live evolution. The new logged histories supply
the signed face records missing from those archives.

## Build and evidence

The [reproduction guide](REPLAY.md) records the source revisions and
commands. The local offline musl release used rustc 1.101.0, LTO off
and 16 codegen units. Workspace formatting, locked offline Clippy for
all targets and features and strict example Clippy passed. Only the
scoped Rust and Python tests ran on REANA.

| Artifact | SHA-256 |
|---|---|
| Rust source archive at `98340d096b` | `8f7f801e3c0036d6e06f4d0e1eebf9da8c66452c7b7061fd8c871a690f3cde6d` |
| Release example | `aad06cb4ffd2a972cc38ed1594e176d31f8a9f5cda934240024d694af417a388` |
| Example tests | `561a2751d9791e75d7da37bda01e2683af30fba358560dd840978eb2342bfdfb` |

The manifests provide the workflow IDs, commands, input and output
hashes and resource settings for all 46 independent REANA jobs.
They cover [20 example tests](tests/provenance.json),
[six reader controls](controls/provenance.json),
[five logged histories](rows/provenance.json),
[five rejected attempts](attempt.json),
[five unlogged histories](unlogged/provenance.json) and
[five paired analyses](analysis/provenance.json). The original
four-step guide pair used `c2d30x-balruns1-guide-3-4.1` and
`c2d30x-balpair1-guide-3-4.1`. Its paired analysis was
`c2d30x-balread2guide-3-4-guide-3-4.1`. Service errors delayed
preflight. Interrupted uploads for three example tests and the
initial zero-field reader resumed under their original IDs. All
20 example tests and six manufactured controls passed.

Each job requested one CPU and used one numerical thread, with
2 GiB for Rust and 1 GiB for Python. The logged histories took
at most 121.23 s, with peak RSS across cases of 68,544 KiB.
The largest charged boundary cost was 168,199,635 of 500,000,000
short evaluations including the reserve. The reader used at most
391,840 of 4,000,000 radial nodes and 74 of 256 long solves per
interval. The full workspace test suite was not run.

## Scope of the result

Across all five histories the largest momentum norm was 1.48e−19,
the largest fractional comoving flux error was 7.78e−16 and the
largest geometric conservation error was 3.75e−16. The maxima of
V^(1/3) |div B*| / (√a Bguide) were 1.69e−19 for the cell
least-squares trace, 1.36e−19 for the arithmetic face flux and
2.03e−19 for the limited face flux. Even for the zero-field case,
the denominator uses the fixed nonzero reference guide.

The large cancellation between the centroid and width contributions
persists when the timestep is halved. In this geometry a moving slab
can change width while its center stays fixed. A work prescription
based only on center motion and face transfers would miss that change
in binding. The energy defect itself survives the accounting. No force,
energy update, physical limit or default was changed. Convergence of
the full dynamics, general three-dimensional motion, C2 acceptance
and eligibility for C3 remain unresolved.
