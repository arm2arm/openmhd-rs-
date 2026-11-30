# Quadratic face transport pilot

The compact-donor experiment changed the slope used in the linear face extrapolation. It reduced the magnetic-field error at both tested resolutions, while two divergence RMS values increased on refinement. This pilot changes the face extrapolation and the receiver's gradient fit together. [Compact-donor measurements](COMPACT_DONOR.md)

## Discrete operator

For a centroid point value $a_i$, the existing periodic quadratic fit supplies the gradient $g_i$ and Hessian $H_i$ for each component. The reconstructed increment at a face centroid displaced by $d$ is

$$
p_i(d)=g_i\cdot d + q_i(d),\qquad
q_i(d)=\tfrac12 d^T H_i d.
$$

The smooth-extrema limiter computes the allowed range using the same neighbour jumps and curvature allowances as the original donor reconstruction. It computes one multiplier $\theta_i$ per component from the full increments $p_i(d)$ at the faces. Both the gradient and Hessian terms receive this factor.

For receiver $i$ and face $f$, put $d_{if}=x_f-c_i$ in the receiver chart. Choose the donor $j$ by the existing sign of $(\dot c_i-v)\cdot d_{if}$, then use the face displacement $d_{jf}$ in that donor's lifted periodic chart. The scalar input to the receiver's face fit is

$$
r_{if} = (a_j-a_i) + \theta_j p_j(d_{jf}) - \theta_i q_i(d_{if}).
$$

For data from one quadratic polynomial on the lifted stencil, inactive limiting gives $r_{if}=g_i\cdot d_{if}$ for either donor. A linear face fit then recovers the exact gradient on unequal cells. Subtracting the receiver term matters because the linear fit otherwise treats curvature in its face samples as part of the slope. The donor uses a point value at the face centroid. The magnetic curl uses its registered face averages and polygon covariances.

The driver selects this transport with `"transport": "quadratic-face-v1"`. The two Heun stages use the registered centroid velocities and recompute the fits on their own geometry. The rigid comoving path has zero relative transport and retains the separate analytic harmonic gauge increment. The pilot uses the existing fitted-face step limit. Its numerical stability over a crossing is part of the experiment.

## Prospective comparison

The first pair is the fixed jittered geometry with seed 2026112701 and zero background field, at $8^3$ and $16^3$. Each workflow evolves the registered initial potential to $t=1$ with two CPU threads and 8 GiB. Compare against the original crossings on the same centroid and face inputs. Report the field and point-potential errors, harmonic mean, exact step history and the three dimensional divergence RMS values separately. [F01 inputs and convergence gates](EVOLUTION.md#geometries-and-measurements)

Check the native build and independent controls first. The manufactured quadratic predictor control uses unequal Cartesian-product cells and independent derivatives. The other transport controls cover a common velocity boost, a rigid gauge increment and rejection of mixed endpoint profiles. Release additional resolutions after both fixed pilot runs complete and all three divergence diagnostics decrease at this first refinement. A full F01 decision still requires the original three-resolution field, divergence and mean checks for the registered mesh and motion families.

## Initial preflight

The first REANA build passed formatting and stopped at strict Clippy. The new test fixture referenced `SampleKey3` without importing it. Revision `e7ec590` adds that import. The seven driver controls passed against byte-identical Python sources on the first revision. [Original failed build report](../../../tests/reference/m2c_one_box_transport/quadratic-face-v1/first-build-failure.json) · [Retained build logs](../../../tests/reference/m2c_one_box_transport/quadratic-face-v1/first-build-failure.tar.gz)

The corrected revision passed formatting, strict workspace Clippy, release compilation and test discovery on REANA. All 38 native controls passed in separate workflows. On the unequal-cell fixture the new predictor recovered the independent derivative of the manufactured quadratic. The second new control passed the boost, rigid gauge and mixed-profile checks. The public build logs mask REANA user paths and retain the original log digests. [Build and 45 control decisions](../../../tests/reference/m2c_one_box_transport/quadratic-face-v1/verified-controls.json) · [Execution receipts and executable](../../../tests/reference/m2c_one_box_transport/quadratic-face-v1/verified-controls.tar.gz)

## Measured fixed-mesh result

Both quadratic-face crossings reached time 1 and passed their per-run checks. Three independent REANA reviewers confirmed identical initial geometry, timestep histories and analytic samples for the pairs. The recompiled default at 8³ reproduced the original native output and observation archive byte for byte. [Review decisions](../../../tests/reference/m2c_one_box_transport/quadratic-face-v1/fixed-comparisons.json) · [Raw fields and workflow receipts](../../../tests/reference/m2c_one_box_transport/quadratic-face-v1/fixed-comparisons.tar.gz)

| Measurement | Original at 8³ | Original at 16³ | Quadratic face at 8³ | Quadratic face at 16³ |
| --- | ---: | ---: | ---: | ---: |
| Relative magnetic-field L1 error | 0.80508 | 0.23352 | 0.79695 | 0.21271 |
| Centroid potential L1 error | 0.59755 | 0.17099 | 0.58838 | 0.15486 |
| Dimensional cell least-squares divergence RMS | 0.55883 | 1.17796 | 0.64721 | 1.21810 |
| Dimensional mean-face divergence RMS | 0.70248 | 1.73547 | 0.80871 | 1.79274 |
| Dimensional limited-face divergence RMS | 1.14565 | 1.71942 | 0.98546 | 1.73461 |
| Magnetic field projected onto the analytic fluctuation | 0.20240 | 0.77718 | 0.21783 | 0.80297 |

All three dimensional divergence RMS measures increased at the first refinement. The pilot failed its expansion gate. The projection is the volume-weighted inner product with the analytic field fluctuation divided by that fluctuation's squared norm. It measures the part of the evolved field along the analytic reference and can respond to both amplitude and phase errors.

The first 16³ submission returned a network error during creation. Two all-version checks found the planned name empty before the single successful creation of version 1. The archive retains the failed transport and the recovery receipts.
