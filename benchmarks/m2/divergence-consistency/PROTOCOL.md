# What should a divergence refinement test require on irregular meshes?

Registered 21 December 2026 UTC, before the runs described here. The owner
asked for the best way to treat the strict requirement that all three raw
divergence RMS values fall at every refinement. This study changes no
threshold, verdict or default. The original failures remain.

## Known before registration

The [face-location study](../../../docs/galaxy/M2B_STATIC_OPERATORS.md#where-the-irregular-face-flux-is-sampled)
measured 2.359, 1.802 and 1.609 for the arithmetic-face RMS of **exact**
samples at 8³, 16³ and 32³. The [retained localized ladders](../../../tests/reference/m2c_shared_face_localized/paired-divergence-residuals/extended/verification.json)
already contain exact and reconstructed responses to 64³. Any criterion
applied to those ladders here is therefore retrospective.

## Expected consistency

Let D be one linear diagnostic, T the exact samples and B = T + e a computed
field. Averaging two cell samples misses the face centroid by an offset
proportional to h on a mesh whose cell shapes do not approach a lattice.
The flux error is then O(h). Dividing by the O(h) volume to surface ratio
leaves O(1). An affine fit removes that term and leaves O(h).

## Measurements

Use the periodic O02 field with wavelength one, zero mean and exact values
at cell centroids. It has at least eight cells per wavelength. Use the M2b
periodic Voronoi builder with jitter 0.15, the seeds 20261122, 2026112701
and 2026112702, and the regular grid. Run 8³, 16³, 32³ and 64³. Evaluate
the cell fit, arithmetic face, limited face and unlimited affine face with
the audited evaluator in [quintic-stokes](../quintic-stokes/attribution.py).
Require the archived 2.359, 1.802 and 1.609 to three decimals and a signed
face sum below 1e-12 before using the results.

Predictions for the order between 32³ and 64³ on each jittered seed:

1. arithmetic face between −0.25 and 0.25;
2. cell fit and unlimited affine face at least 0.8;
3. regular grid, arithmetic face at least 1.8, or at roundoff.

The limited face has no registered prediction.

## Candidate criterion and controls

The candidate, `paired-divergence-residual-v1`, measures
r = D(B) − D(T) on the same mesh and samples. Every one of the three
operators must have a volume RMS of r, in field per length, that falls at
both of the finest two refinements. Physical accuracy, order, mean and
signed-sum requirements still apply. Raw values are always reported.

Construct B on the finest three grids from the same T:

| Control | Field | Correct decision |
| --- | --- | --- |
| second order | T + h² P/L² | accept |
| first order | T + h P/L | reject |
| fixed error | T + 0.01 P | reject |
| decaying amplitude | T times 1, 0.7, 0.45 at 16³, 32³, 64³ | reject |

P has the compressive components sin(2πx), sin(2πy), sin(2πz) plus an
independent cell noise of unit variance, scaled by 2π. L = 1 and h = 1/N.
The noise makes first-order errors as rough as reconstruction errors.
Record both the candidate and the raw strict decision for every control.
Recommend the candidate only if all four decisions are correct on all three
seeds. A failed prediction or control is retained and reported.

Run one Slurm task per mesh with one numerical thread.

## Second registration, 21 December 2026 UTC

The first run is in [v1.json](v1.json). Both jittered predictions held.
The candidate **failed**: it accepted the first-order control on all three
seeds, whose residual falls slightly toward a constant. The regular grid
was at roundoff as allowed above, but the reducer omitted that clause and
recorded `false`. `paired-divergence-residual-v1` is withdrawn.

If the physical field error has order p, a first derivative of it has order
p − 1. The existing accuracy requirement p ≥ 1.8 therefore implies 0.8. The
second candidate, `paired-divergence-residual-v2`, requires together:

* physical volume-weighted L1 order at least 1.8 over the finest three
  grids and relative L1 at most 0.1 on the finest, as already registered;
* for all three operators, an RMS of D(B) − D(T) that falls at both
  refinements with order at least 0.8 over the finest three grids.

The order is log2(r16/r64)/2. The retained localized shared-face ladders
give 0.816 to 0.914 by this formula, which was known when 0.8 was chosen.
They cannot count as an independent confirmation.

Use the new seeds 2026122101, 2026122102 and 2026122103 at 16³, 32³ and
64³, and a new field from A = (sin 4πz sin 2πy, 0, sin 2πx sin 4πy) with
zero mean. Its shortest wavelength is one half. Write T for its centroid
samples and P for the smooth compressive field plus noise defined above.

| Control | Field | Correct joint decision |
| --- | --- | --- |
| rough second order | T + h² P | accept |
| rough order 1.5 | T + h^1.5 P/4 | reject |
| smooth first order | T + h times the smooth part of P | reject |
| sparse spikes | T + 2π noise in round(N³h²) random cells | reject |
| decaying amplitude | T times 1, 0.7, 0.45 | reject |
| recovering amplitude | T (1 − 128 h²) | accept |

The sparse field has second-order L1 error, so only the divergence part can
reject it. The recovering field loses half its amplitude at 16³. For each
control record the decision with the raw strict rule in place of the
paired rule. Adopt v2 as the recommendation only if all six decisions are
correct on all three seeds. Repeat the prediction that the arithmetic face
order on exact samples from 32³ to 64³ is below 0.5 on every seed.

## Third registration: the Rust curl on new meshes, 21 December 2026 UTC

The second candidate made all 18 synthetic decisions correctly. Apply it
without change to `periodic-shared-face-cubic-curl-v1` with the 2.5-width
metric support, built from this commit. Use the M2b mesh builder with the
unused seeds 2026122201, 2026122202 and 2026122203 at 16³, 32³ and 64³. Use
the O02 field with mean (0.3, −0.2, 0.4) and the oblique wave of amplitude
0.1 with its guide field. Compare with independently integrated cell
averages. Require a reference bound at most 1e-5, a mean error at most 1e-9
and a signed face sum at most 1e-12, all in units of the field scale. The
Rust diagnostics and the Python evaluator must agree within 2e-11 there.

Relative L1 uses the analytic fluctuation. All six ladders must pass the
joint rule. Record the raw strict result beside it. A failed ladder stops
the recommendation. Passing covers smooth static fields only. The localized
fields, moving meshes and evolution remain separate.
