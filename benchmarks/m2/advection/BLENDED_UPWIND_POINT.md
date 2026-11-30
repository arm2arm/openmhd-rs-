# Blended upwind point transport

The compact upwind profile reduced field error and passed two divergence trends at the first refinement. Its mean-face RMS increased from 1.921 to 2.089. The same discrete curl applied to the exact translated potential gave a decrease from 2.742 to 2.199. Replaying the fitted Fourier potential reproduced the increase to within 0.001 RMS. The coarse run retained only 61–79% of the analytic mode amplitudes. [Physical pair and mean-face replay](COMPACT_UPWIND_POINT.md)

## Face sample

For each receiver and component retain the compact upwind point formulas for the two extrapolated face samples $p_u,p_d$ and the receiver curvature subtraction. Here the subscripts identify the S6 upwind donor and its downstream peer. Both samples use their own lifted displacement and the limiter scales $\theta_u,\theta_d$ on the full increments. Replace the single donor sample with

$$
p_f = p_u + \beta(p_d-p_u), \qquad
\beta = \tfrac{7}{16}\min(\theta_u,\theta_d).
$$

Unrestricted data use a centered sample with one eighth of the original upwind dissipation. Activating the existing extrema limiter reduces the downstream weight. If either scale is zero the face uses the upwind sample. With exact quadratics and inactive limiting the two extrapolations have identical values at the shared face, after the same chord curvature correction. The receiver correction then leaves the exact affine face stencil.

## Uniform-grid stability

On a uniform mesh with no active limiter, write $R(\xi)=(1-\cos\xi)^2/3$ and $I(\xi)=(4-\cos\xi)\sin\xi/3$. The two reflected point derivatives have the same imaginary symbol and opposite real symbols. The negative time rate for positive flow has imaginary part $-v I/h$ and real part $-v R/(8h)$. [Underlying point stencil](COMPACT_UPWIND_POINT.md#point-derivative-at-a-shared-face)

For multiple axes let $C_j=|v_j|\Delta t/h_j$ and $C=\sum_j C_j$. The existing face-weight limit gives $C\le 0.15$ on the orthogonal uniform lattice. For the mixed Heun argument $z=-x+iy$, $x=\sum_j C_j R_j/8$ and $|y|\le\sum_j C_j|I_j|$. The scalar bound $I_j^4\le13R_j$ and weighted convexity give $y^4\le104 C^3 x$. Also $0\le x\le0.2$. Expanding the squared amplification gives

$$
|1+z+z^2/2|^2=1-2x+2x^2-x^3-xy^2+(x^2+y^2)^2/4\le1.
$$

For the inequality use $2x^2\le0.4x$ and $(x^2+y^2)^2/4\le x^4/2+y^4/2\le(0.004+0.176)x$. The one-eighth factor satisfies this bound with the registered Heun step limit. The argument covers the unrestricted uniform operator. Irregular geometry and active limiter states are checked separately.

## Registered measurements

The independent tests check the cubic derivative in both flow directions, quadratic consistency on unequal cells, boost covariance and rigid gauge motion. Two frozen-rate workflows compare the compact and blended tendencies at eight analytic phases on the identical fixed grids. The phases are samples of one resolution's diagnostic. The executable emits the actual spatial rate before any timestep, with centroid and volume words. The six Fourier projections measure instantaneous decay and frequency error.

The driver selects `"transport": "blended-upwind-point-v1"`. After the build and numerical controls pass, run the 8³ and 16³ seed-2026112701 fixed crossings and the original default replay at 8³. Each crossing uses two CPU threads, 8 GiB and time 1. The 32³ release requires decreases in all three existing divergence measures. The first fixed ladder and the full F01 matrix retain the registered field and harmonic-mean criteria. [F01 gates](EVOLUTION.md#geometries-and-measurements)

## Measured frozen rates

The two REANA probes verified the archived initial geometry, velocities and potential before sampling the compact and blended rates. The reported decay is the mean over eight phases and six modes, in inverse simulation time. The frequency error is the largest absolute difference from the analytic angular frequency, in radians per simulation time.

| Jittered grid | Compact decay | Blended decay | Compact frequency error | Blended frequency error |
| --- | ---: | ---: | ---: | ---: |
| 8³ | 0.360821 | 0.045520 | 0.214079 | 0.211746 |
| 16³ | 0.051074 | 0.006418 | 0.016899 | 0.016836 |

The blend reduced the mean decay by 87.4% at both resolutions. Each probe held the grid fixed and sampled the spatial derivative without taking a timestep. The crossings determine the final field errors and divergence trends. [Verified rates](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/frozen-rates.json) · [Raw rates and workflow receipts](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/frozen-rates.tar.gz)

Two additional frozen probes on the Cartesian grid found blended rate residuals outside the registered Fourier modes of at most $1.21\times10^{-14}$ in potential units per simulation time. [Cubic modes and independent divergence checks](CUBIC_DIVERGENCE.md#frozen-rates-for-the-new-stencil)

## First verified crossings

The REANA parent at source `bcf5ff8` passed formatting, strict Clippy, release compilation and test discovery. All 44 native and nine Python controls passed in separate workflows. [Build and control records](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/verified-controls.json) · [Retained outputs](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/verified-controls.tar.gz)

At 16³ on the fixed jittered mesh with seed 2026112701, the normalized magnetic L1 error fell from 0.23352 to 0.02997. The normalized mean drift across stages was $7.08\times10^{-17}$. The paired REANA comparison verified identical initial-input and timestep-journal hashes and equal reference arrays. The 8³ original-profile replay reproduced the native endpoint and observations byte for byte. The first refinement also requires the 8³ blended endpoint. [Paired comparisons](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/first-verified-crossings.json) · [Raw arrays and workflow receipts](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/first-verified-crossings.tar.gz)

## Prepared F01 matrix

The 72 selections cover all 24 registered combinations of mesh, motion and background at three resolutions. The fixed seed-2026112701 zero-background ladder uses the three pilot cases. The other 69 stage the exact `bcf5ff8` build and driver with two CPU threads, 8 GiB and a two-hour limit per crossing. The 24 deforming cases use the single-tessellation geometry path. Its six timed epoch comparisons include two at 32³, and its two full 8³ replays matched the original trajectories and outputs byte for byte. [Geometry measurements](EVOLUTION.md#reusing-the-tessellation-at-each-epoch)

A REANA metadata workflow verified all 72 selections, the original grid and input identities, the executable and the three pilot routes. [Prepared plan](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/prepared-matrix.json) · [Complete input bundle](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/prepared-matrix.tar.gz) · [Verified metadata output](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/prepared-matrix-audit.json)

## First deforming comparison

Release the 8³ and 16³ seed-2026112701 deforming cases with zero background from the staged matrix. This short pair gives a separate measurement of transport on moving cells. Each endpoint is compared on REANA with the original stencil at the same resolution. Check identical initial-input hashes, all accepted and retried geometry and timestep records, and the final reference arrays. Report the recomputed field and potential errors, both stage and endpoint mean errors, and all three divergence trends. Each divergence RMS must decrease for the coarse deforming comparison to pass. The full fixed and deforming convergence decisions use three levels. [Independent comparison script](compare_deforming_transport.py)

Both REANA reviewers verified identical initial-input and trajectory hashes, equal reference arrays and 125 and 252 accepted steps respectively. The largest normalized stage mean error on the blended pair was $2.25\times10^{-16}$. [Independent endpoint results](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/deforming-pair.json) · [Raw outputs and workflow records](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/deforming-pair.tar.gz)

| Measurement | Original 8³ → 16³ | Blended 8³ → 16³ |
| --- | ---: | ---: |
| Normalized magnetic L1 | 0.79565 → 0.23027 | 0.22983 → 0.02693 |
| Centroid potential L1 | 0.58646 → 0.16969 | 0.11429 → 0.01053 |
| Cell least-squares divergence RMS | 0.39274 → 0.78644 | 1.42387 → 0.97678 |
| Limited-face divergence RMS | 0.66386 → 1.19435 | 2.35518 → 1.41333 |
| Mean-face divergence RMS | 0.59980 → 1.75804 | 2.15928 → 2.19638 |

Mean-face RMS rose by 1.72% on the blended pair. This misses the coarse gate, so the 32³ deforming case remains staged. Separate REANA replays curled the exact translated centroid potential on the same final geometries. That mean-face RMS fell from 2.27288 to 2.21387, leaving a small margin at the first refinement. The normalized spatial-curl errors from the exact potential were 0.15784 and 0.01999. [Exact-potential curl and independent divergence](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/deforming-reference.json) · [Reference arrays and receipts](../../../tests/reference/m2c_one_box_transport/blended-upwind-point-v1/deforming-reference.tar.gz)
