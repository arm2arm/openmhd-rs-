# Divergence judged against the exact field on the same cells

`openmhd-paired-divergence-v1`, registered 22 December 2026. The owner asked
for this limit beside the strict one and for a check against the literature.

## What stays

The CF-SPACE rule that the raw RMS of three independent divergences falls at
every refinement is unchanged. Its failures stay failed, including both
shared-face ladders to 64³. This limit has its own name and verdict. It
cannot turn an old failure into a pass.

## Why the raw rule is not a test of the curl

An independent divergence D of sampled values is not zero for an exact curl.
All twelve sequences of the exact localized fields rose from 8³ to 16³. A
damped wave also has a small raw divergence, so a poor field can score well.

- Springel, Mayer & Pakmor (2026), p. 9: the curl gives a vanishing
  divergence "up to local discretization errors of the divergence operator",
  since "the form of the divergence operator is not unique".
- Tóth (2000), pp. 606 and 635: the choice of discretization "is always
  somewhat arbitrary". Schemes with a tiny divergence in one form were "not
  at all small" in the other, with "no straightforward relationship" to
  overall accuracy.
- Diskin & Thomas (2012), p. 5: on irregular meshes truncation errors can
  degrade or not converge while the solution keeps its design order.
- Hopkins & Raives (2016) and Pakmor, Bauer & Springel (2011) judge the
  dimensionless h|∇·B|/|B|. The former quote a worst case near 0.01, even in
  highly nonlinear problems (p. 27 of the preprint).

None of these papers uses the paired difference below. It is this project's
choice, built on their argument.

## Measure

B̄ is the exact cell average and B_h the computed field on the same cells.
For each of the three operators

E_i = D(B_h)_i − D(B̄)_i, h_i = V_i^(1/3), with volume-weighted RMS.

B_s is the amplitude of the varying field and L its length: 0.1 and
1/(2π√14) for the wave, 1/0.35 and 0.35 for the localized fields. The guide
field is left out of B_s, which makes the limit stricter.

For the two linear operators E is the divergence of the field error. A field
error of order h² loses at most one power of h, so h E must converge at order
two. Damping, a wrong phase and a monopole all enter E.

## Limits

On 16³, 32³ and 64³, for each of the three operators:

| Check | Limit |
| --- | --- |
| RMS of E | falls at both refinements |
| Order of RMS(h E), least-squares slope over the three meshes | ≥ 1.8 |
| RMS(E) L/B_s at 64³ | ≤ the field limit of the same test: 2% wave, 10% localized |
| Largest h\|D(B_h)\|/\|B_h\| at 64³, wave only | ≤ 1e-2 in every cell |
| Volume sum of the arithmetic-face divergence over B_s | ≤ 1e-12 |

The order limit is the one used for the field. The localized fields have
sharp cutoffs and weak background, where even the exact field can exceed
1e-2, so that value is only reported there.

Control: add B_s sin(2πx)/4 to the first component of B_h, less its volume
mean. For every operator the response must have gain 0.5–1.5 and correlation
≥ 0.75 with its derivative, as in the earlier control. The changed field
must fail the 2% wave limit, and its RMS(E) is reported for the localized
fields.

8³ values are reported without a limit. Two meshes give an interim reading,
not a verdict.

## Cases

1. **Static wave.** The compact shared-face curl of the exact centroid
   potential on displaced and regular cells, without projection or evolution.
2. **Localized fields.** `xy` and `xyz` on seed 1 with the certified
   averages. The compact quadratic stencil has no 64³ result yet. Its field
   must also pass the unchanged order ≥ 1.8 and 10% limits on 16³–64³. Its
   recorded 8³–32³ orders of 1.21 and 1.23 stay failed.
3. **Evolved waves.** All twelve C02 families at the end of the period, from
   stored states. A verdict needs their 64³ runs.

## Seen before registration

The end states of an earlier build at 8³–32³ were seen, where E fell in all
twelve families. Two of those runs had stopped at 52 of 64 intervals. The
scaled differences of the *cubic* stencil at 64³ were also known. Not seen:
the compact stencil on localized fields at 64³, the static wave, the largest
cell values and any 64³ family on displaced or deforming cells.

## Amendment, 22 December 2026: 128³ localized fields

Written after the first localized result and before any 128³ run.

On 16³–64³ the compact stencil failed. The paired orders were 1.62–1.78 and
the `xyz` field order was 1.785, all below 1.8. The `xy` field order was
1.803, and every size limit passed. **This verdict stays failed.**

At 16³ the field error is 28% and 31%, so that mesh does not resolve the
cutoff. Between 32³ and 64³ alone the paired orders are near 1.9. The
registered gate fits the finest three meshes, so the same limits are applied
once more to 32³, 64³ and 128³, with sizes read at 128³. This is a second,
separately labelled verdict. It closes nothing if any order is below 1.8.

The 128³ averages come from the same surface and volume integrals, split over
processes by `reference.py`. That script must first reproduce the certified
64³ averages to 1e-12 of the field scale. The two integrals must agree within
the unchanged 1e-5 uncertainty limit.

## References

- V. Springel, A. C. Mayer, R. Pakmor, 2026, [arXiv:2609.35989v1](https://arxiv.org/abs/2609.35989v1)
- G. Tóth, 2000, J. Comput. Phys. 161, 605, [author's copy](https://public.websites.umich.edu/~gtoth/Papers/Toth2000_divb.pdf)
- B. Diskin, J. L. Thomas, 2012, [NASA 20120001451](https://ntrs.nasa.gov/citations/20120001451)
- P. F. Hopkins, M. J. Raives, 2016, [arXiv:1505.02783](https://arxiv.org/abs/1505.02783)
- R. Pakmor, A. Bauer, V. Springel, 2011, [arXiv:1108.1792](https://arxiv.org/abs/1108.1792)
