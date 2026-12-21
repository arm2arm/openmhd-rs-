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
