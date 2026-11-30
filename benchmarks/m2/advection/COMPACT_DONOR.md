# Compact donor slope for F01

The original one-box crossings isolated an error in transport of the point potential. At 16³ on the deforming jittered mesh, the transported potential contributed 0.2184 in normalized magnetic-field error and the spatial curl contributed 0.0199. A fixed irregular mesh missed all three required divergence decreases between 8³ and 16³. [Original measurements](EVOLUTION.md#isolating-spatial-curl-and-potential-transport)

## Spatial update

The opt-in kinematic profile is named `compact-curvature-corrected-donor-v1`. For each component of the potential at a stage, let $H_i$ be the Hessian of the original unlimited quadratic fit around centroid $c_i$. On the first ring of face neighbours, fit an affine function of the lifted displacements $d_{ij}=c_{j,\mathrm{image}}-c_i$ to

$$
a_j-\tfrac12 d_{ij}^{\mathsf T} H_i d_{ij}.
$$

Use the existing linear stencil, its free intercept, face-area weights and baseline subtraction. Use the resulting gradient in the smooth-extrema limiter. Extrapolate the limited slope linearly from the chosen upwind centroid to the face. For quadratic point data the subtraction leaves an affine polynomial, so its fitted gradient recovers the derivative at the centroid. For general data the nearest neighbours determine the variation after the broad-stencil estimate of curvature is removed. The Hessian enters only that slope estimate. Both Heun stages refit at their actual epochs. The curl, flow, centroid motion, timesteps and all three diagnostics follow the original experiment. The coupled gas solver keeps its registered S6 profile.

## Prospective pilot

Each entry uses its own REANA workflow, two threads, 8 GiB, the original crossing time of 1 and its original Fourier reference. Compare against the archived original on identical generators, geometric epochs, timestep sequence and analytic endpoint. Validate the compiled profile from the native output header before calculating errors.

| Mesh | Motion and mean field | Resolution | Measurement |
| --- | --- | --- | --- |
| Jitter seed 2026112701 | Fixed, zero background | 8³ and 16³ | Both the magnetic and potential $L_1$ errors must improve at each size. The dimensional RMS from each of the three divergence operators must decrease from 8³ to 16³. |
| Jitter seed 20261122 | Deforming, zero background | 8³ | Both magnetic and potential $L_1$ errors must improve on the original full crossing. |
| Jitter seed 20261122 | Rigid comoving, imposed background | 8³ | Reproduce the original discrete potential and magnetic field and the harmonic gauge increment. |

All four cases must pass their registered per-case checks, including the stage and final mean-field bounds. A passing pilot permits the 32³ fixed comparison and the 16³ deforming comparison. The complete F01 decision still requires all meshes, means and motions against the published criteria. The separately named result format records the pilot identity in both successful and failed outputs.

## Executable

REANA built this pilot from revision `8c14512` with Rust 1.85.1. Formatting, workspace Clippy with warnings denied, release compilation and test discovery passed. The binary takes the profile name as its fourth argument after the input, output and thread count. The independent reader checks the recorded profile and uses the per-cell arrays to recompute the magnetic and potential errors. [Build records and Linux executable](../../../tests/reference/m2c_compact_donor/8c145121d0/build-index.json) · [Paired comparison](compare_donor_pilot.py)

## Fixed-mesh comparison

Two independent REANA reviewers matched the initial input, full trajectory and analytic endpoint arrays for each pair. The compact donor lowered the relative magnetic-field L1 error from 0.80508 to 0.53145 at 8³ and from 0.23352 to 0.12227 at 16³. The frozen pilot required all three dimensional divergence RMS values to decrease between these resolutions. [Reviewer decisions and original UUIDs](../../../tests/reference/m2c_compact_donor/8c145121d0/independent-fixed-pairs.json) · [Raw reviewer records](../../../tests/reference/m2c_compact_donor/8c145121d0/independent-fixed-pairs.tar.gz)

| Divergence diagnostic | Compact donor at 8³ | Compact donor at 16³ | Strict decrease |
| --- | ---: | ---: | --- |
| Cell least-squares | 1.29442 | 1.38272 | Failed |
| Mean-face | 1.62552 | 2.03913 | Failed |
| Limited-face | 2.94810 | 1.94188 | Passed |

The fixed-mesh criterion failed. The two remaining compact-donor crossings were still unstarted when this decision was recorded. A separate experiment evaluates the complete quadratic at the face and corrects for curvature in the receiver's fit. [Quadratic face transport](QUADRATIC_FACE_TRANSPORT.md)
