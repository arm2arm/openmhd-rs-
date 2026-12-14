# Gravity work on moving gas and live particles

13 December 2026 UTC · [Test plan](PLAN.md) ·
[Execution index](../../../../../tests/reference/m4_face_work/8d3cca55dc/index.json) ·
[Builds and archive checks](../../../../../tests/reference/m4_face_work/8d3cca55dc/checks.json)

**The transfer audit passed. Both candidate gas energy corrections
increased the worst local drop in the entropy proxy.** A separate
particle check located most of the changing-contact residual in the
difference between the applied force and the gradient of the deposited
potential. Changing that force for particles alone would break momentum
balance. Keep the existing update. Gravity work is still open.

## What was measured

Source `8d3cca55dc` adds an optional `advance_kdk_with_transfers` to
the moving and adaptive steppers. Each periodic face key carries a
signed transfer of mass, three momenta and total energy, its swept
volume and a count of committed transfers. Both owners use the same
entry with opposite signs. The history includes the geometric correction
and excludes temporary predictors. A failed closing kick discards the
history and rolls back the state. Checkpoints retain their normal format.

The [translating grid experiment](../grid/README.md) supplies the physical
control. Each periodic unit cube starts with **64 gas cells in total and
64 live particles**. G = 1, γ = 5/3, scale factor one, binary64 ideal MHD,
Lloyd motion, two gas clocks and four shared gravity intervals of length
2⁻²⁰. The adaptive paths have two splits and two removals. Vary only the
particle-mesh (PM) resolution in the 4³, 8³ and 16³ series. At 8³ also
test equal clocks, motion without edits, boosts ±(1, −0.5, 0.25) applied
to both species and the grid, and a midpoint restart of the positive boost.

Both systems ran eight cases independently with four Rayon workers,
one process, one BLAS thread and 6 GiB per case. All physical records
matched the corresponding prior build on each platform byte for byte.
Both restarts reproduced their entire same-build trace. The
[magnetic diagnostics](../grid/README.md) carry over for the identical
states, including linear least-squares cell divergence, face means and
limited face values. The absolute differences between the work reports
were at most 2.23e−16 across platforms and 8.89e−16 under the two boosts.

Across 14 trajectories, excluding restart duplicates, the replay checked
47,244 committed transfers. For each cell it independently reconstructed
volume and all five fluid integrals after both kicks. The largest errors
were 3.82e−17 in volume and 1.61e−17 in the integrals. At 8³, mixed clocks
produced 3,582 transfers over 2,164 face keys counted across four windows.
Equal clocks gave 2,164 transfers over those same keys.

## Gas work

Use grid-frame quantities. The [product rule](PLAN.md#product-rule-for-gas)
splits gas kick work plus the gas share of the potential change into
three signed terms. They compare kick work with transport of the first
mass moment, assignment changes with centroid translation, and potential
drops with linear extrapolation to each face. Retain the self binding
of the gas. Sum over the four intervals, excluding the edits themselves.
Values below use nnewl2 results in code energy units.

| PM and gas control | Kick minus transport | Assignment | Face drop | Gas residual |
| --- | ---: | ---: | ---: | ---: |
| 4³ mixed | −8.04704e−8 | +3.20538e−8 | +9.01921e−9 | −3.93974e−8 |
| 8³ mixed | −1.16049e−7 | +5.67362e−8 | +1.41138e−9 | −5.79012e−8 |
| 16³ mixed | −1.16557e−7 | +6.33063e−8 | −4.17019e−9 | −5.74207e−8 |
| 8³ equal | −1.16049e−7 | +5.67362e−8 | +1.41138e−9 | −5.79012e−8 |
| 8³ without edits | −1.19892e−7 | +5.88692e−8 | +1.89355e−9 | −5.91296e−8 |

The three terms reproduced the [independent gas residual](../grid/CONTINUITY.md)
within 1.23e−17 per interval. Replacing the mean face centroid with
the midpoint between the two cell centroids changed the first and last
terms at 8³ to −1.18498e−7 and +3.86082e−9 with the same sum. The split
depends on this geometric choice. Neither switching off edits nor
synchronizing gas clocks removed the residual.

Each alternative below assigns a single potential to each shared face
and includes the change in cell weights. Replace only the kick work in
an independent copy of each endpoint, keeping mass, volume, momentum
and field fixed. Both allocations sum to minus the gas share of the
potential change within 1e−10. For the 8³ mixed case, compare
K = P/ρ^γ with its value immediately after the edit at the start of
each interval. There were 258 cell measurements.

| Gas work | Minimum P | Minimum K(end)/K(start) | Count below 1 − 1e−12 |
| --- | ---: | ---: | ---: |
| Original kicks | 0.997860498 | 0.999999857496 | 113 |
| Mean cell potentials | 0.997860468 | 0.999999820602 | 124 |
| Mean extrapolated potentials | 0.997860498 | 0.999999845393 | 107 |

The extrapolated choice reduced the count but worsened the minimum.
The experiment never propagates a correction into the next interval.
Moving cells exchange entropy with the gas crossing their faces. A
decline in K for a cell alone cannot establish thermodynamic loss.
Next separate imposed mesh motion from fluid transport with stationary
and flow-driven controls and measure the entropy flux across faces.

## Particle work

Use the [27-cell changing-contact controls](../CONTACT.md) with 64 live
particles over two intervals of length 1/256. Each particle's own CIC
potential is removed at both endpoints before differentiation. Integrate
the gradient of the mean remaining potential along the straight drift
with two Gauss points on each piece between grid planes. Only the
manufactured check crosses planes and the periodic seam. The largest
error against an endpoint potential difference was 1.41e−17 across
the stored paths.

| Gas assignment | Particle residual | Kick minus drift work | Applied force minus gradient, as work | Peak unmatched impulse component per interval |
| --- | ---: | ---: | ---: | ---: |
| Volume | +4.27626e−4 | +4.75020e−7 | +4.27151e−4 | 9.77410e−5 |
| Centroid | +4.85429e−4 | +4.21697e−7 | +4.85007e−4 | 2.50860e−3 |

For volume assignment, 99.89% of the particle residual comes from the
difference between the spectral gather and the path gradient. The last
column predicts the change in total impulse if only particles used
the gradient on this stored path. A force comparison must include a
reciprocal response from the other sources. Neither these short tests
nor the gas replay qualifies expanding collapse or local gravity clocks.

The [reciprocal particle comparison](PAIR_RESULTS.md) separated the
gas contribution from particle interactions. Enforcing reciprocity on
the recorded particle paths reduced absolute work errors and reversed
their sign. A translated pair exposed the remaining grid dependence.
Averaging over the grid position reduced the particle-pair work error
but changed accelerations. Force accuracy still needs a separate test.

## Verification and reproduction

On nnewl2, 895 workspace tests passed across 70 suites, including all
893 previously enabled tests. All ten excluded release geometry tests
and a debug restart passed separately. REANA passed 25 MPI application
tests. Both builds passed the same 40 targeted release tests. The
evolutions here are single-process. Both platforms ran the independent
replay with nine workers on the combined archive.

Two earlier checker attempts failed. The first compared four native
checkpoint digests across builds even though the digests bind the
source and executable. The second interpreted a newly split cell's
wrapped position as its continuous position across the periodic seam.
The replay now restores the four build-specific digest lines before
checking every trace hash, and reconstructs the new generator's periodic
image from its donor geometry. It checks both oriented face fans against
the bisector. The same saved runs were used throughout.

From the repository root, use Python 3.10 or later with NumPy for
the archive replay. The compressed records contain the added transfers.
The replay joins them to the [grid records](../../../../../tests/reference/m4_pm_grid/2dee1ae974)
and reads the [contact controls](../../../../../tests/reference/m4_volume_cic/4fe11a1392).
The last command shows one of the eight registered runs.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B benchmarks/m4/adaptation/volume/work/replay.py --workers 9 > work.json
cargo test --locked --release -p mhd-vector-pot --lib committed_transfers
cargo test --locked --release -p cosmology --lib
cargo test --locked --release -p cosmology --example adaptive-gravity
RAYON_NUM_THREADS=4 cargo run --locked --release -p cosmology --example adaptive-gravity -- mixed 8 work 4
```
