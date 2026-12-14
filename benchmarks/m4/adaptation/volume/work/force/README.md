# How accurate are the periodic particle forces?

14 December 2026 UTC · [Plan](PLAN.md) · [Earlier work residual](../PAIR_RESULTS.md)
· [Measured cases](../../../../../../tests/reference/m4_face_work/4ccf1cf756/cases.json.gz)
· [Run and test records](../../../../../../tests/reference/m4_face_work/4ccf1cf756/verification.json)

**The phase average passes the 8³ comparison.** On the saved trajectories
it reduced relative RMS acceleration error from 24.4% to 7.03% or less.
It also improved all four pair groups. A pair half a grid cell apart
still had 86.6% RMS error. Neither unsplit method improved consistently
with grid refinement.

**The existing fully opened TreePM with triangular-shaped cloud (TSC)
assignment gave the smallest acceleration errors** at both resolutions
where the split fits. On 64³ the peak relative RMS error on the paths was
0.00482%. Its work residual exceeded the phase average's by hundreds of
times. Preserve the phase average as a small work control. Test the TSC
split against a live, timestep-refined reference before changing the
coupled solver. No live trajectory or default changed.

## Two paths through a Voronoi contact

We reused the [three saved frames](../../CONTACT.md) of 64 particles
with 27 gas cells at fixed scale factor one. The two paths differ in how
the original run represented the gas. **Only particle–particle forces**
enter the comparison. Both REANA and nnewl2 inputs gave identical
measurements here. We recomputed all accelerations at the archived
positions without changing the saved velocities. Grid size counts
force nodes, while the particle count stays fixed.

At each frame, divide the RMS norm of the acceleration error by the
RMS norm of the direct acceleration, weighting each particle equally.
The table reports the largest of the three ratios as a fraction.
The column δU is the method's change in pair energy minus the reference
change over both intervals. For each interval compute

$$
D = U_1-U_0 + \sum_i m_i\,\Delta\boldsymbol{x}_i\cdot
(\boldsymbol{a}_{i,0}+\boldsymbol{a}_{i,1})/2.
$$

Use the nearest periodic displacement and each method's own forces and
energy with self-interactions removed. Sum D over the two intervals of
length 1/256. In these measurements the two terms in each sum had the
same sign, so the sum of absolute defects equals the magnitude of the
listed D. The archive retains all three errors, both defects and both
sums. Energy and work use code units with unit box length and G = 1.

| Grid | Method | Volume peak | Volume δU | Volume D | Centroid peak | Centroid δU | Centroid D |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 8³ | CIC | 0.244 | 1.80e-4 | 4.26e-4 | 0.244 | 1.67e-4 | 3.88e-4 |
| 8³ | Phase average | 0.0703 | -4.12e-5 | 1.19e-11 | 0.0703 | -4.72e-5 | 1.19e-11 |
| 16³ | CIC | 0.0847 | -2.77e-5 | 4.09e-5 | 0.0847 | -2.49e-5 | 4.80e-5 |
| 16³ | Phase average | 0.0412 | -2.41e-5 | 3.65e-11 | 0.0412 | -2.80e-5 | 3.58e-11 |
| 32³ | CIC | 0.134 | -6.65e-5 | -1.74e-4 | 0.134 | -7.00e-5 | -1.61e-4 |
| 32³ | Phase average | 0.0606 | 9.43e-6 | 1.46e-10 | 0.0606 | 2.66e-6 | 5.39e-11 |
| 32³ | TreePM CIC | 0.00295 | -6.58e-5 | -6.69e-5 | 0.00295 | -6.44e-5 | -6.53e-5 |
| 32³ | TreePM TSC | 0.000127 | 9.42e-7 | 9.40e-7 | 0.000127 | 9.19e-7 | 9.28e-7 |
| 64³ | CIC | 0.151 | 1.64e-4 | 1.81e-4 | 0.145 | 1.56e-4 | 1.85e-4 |
| 64³ | Phase average | 0.0573 | 6.03e-5 | 6.00e-10 | 0.0573 | 5.76e-5 | 2.74e-10 |
| 64³ | TreePM CIC | 0.00156 | 8.78e-6 | 8.76e-6 | 0.00156 | 3.22e-6 | 3.19e-6 |
| 64³ | TreePM TSC | 0.0000482 | 3.74e-7 | 4.22e-7 | 0.0000482 | 3.80e-7 | 4.24e-7 |

The direct reference itself gives D = 7.98e-11 and 5.65e-11, respectively.
The mean of two endpoint accelerations only approximates the path
integral. On the volume path at 64³ the phase average's small D coexists
with an error of 6.03e-5 in the energy change. The TSC split reduces
that error to 3.74e-7. The two diagnostics answer different questions.

## Unequal-mass pairs

The entries give **relative vector RMS / largest relative vector error**.
Each row combines the two particles, three orientations and four common
translations, including a periodic crossing. The masses are 1/8 and 1/4.
Compare separations in units of box length. The point target is singular
at coincidence. No sample is inside the spline support.

| Grid | Separation | Spectral CIC | Phase average | TreePM CIC | TreePM TSC |
| --- | --- | ---: | ---: | ---: | ---: |
| 8³ | 1/16 | 0.893 / 0.923 | 0.866 / 0.868 | — | — |
| 8³ | 1/8 | 0.487 / 0.642 | 0.411 / 0.414 | — | — |
| 8³ | 1/4 | 0.445 / 1.39 | 0.0335 / 0.0543 | — | — |
| 8³ | 3/8 | 0.455 / 1.75 | 0.0327 / 0.0607 | — | — |
| 16³ | 1/16 | 0.483 / 0.654 | 0.407 / 0.41 | — | — |
| 16³ | 1/8 | 0.498 / 1.56 | 0.0336 / 0.0534 | — | — |
| 16³ | 1/4 | 0.829 / 2.77 | 0.0186 / 0.0325 | — | — |
| 16³ | 3/8 | 0.928 / 3.51 | 0.0123 / 0.0244 | — | — |
| 32³ | 1/16 | 0.514 / 1.62 | 0.0337 / 0.0534 | 0.00703 / 0.0173 | 0.00025 / 0.000437 |
| 32³ | 1/8 | 0.943 / 3.12 | 0.0181 / 0.0312 | 0.0152 / 0.0347 | 0.000645 / 0.00125 |
| 32³ | 1/4 | 1.65 / 5.55 | 0.00943 / 0.0165 | 0.00462 / 0.0107 | 0.000283 / 0.000489 |
| 32³ | 3/8 | 1.86 / 7.02 | 0.0062 / 0.0123 | 0.00275 / 0.006 | 0.0000995 / 0.00019 |
| 64³ | 1/16 | 0.975 / 3.22 | 0.018 / 0.031 | 0.0151 / 0.0344 | 0.000641 / 0.00124 |
| 64³ | 1/8 | 1.88 / 6.23 | 0.00915 / 0.0159 | 0.0044 / 0.0101 | 0.000268 / 0.000465 |
| 64³ | 1/4 | 3.31 / 11.1 | 0.00471 / 0.00827 | 0.00132 / 0.00285 | 0.0000311 / 0.0000606 |
| 64³ | 3/8 | 3.71 / 14 | 0.0031 / 0.00613 | 0.000719 / 0.00151 | 0.00000888 / 0.0000206 |

Cloud-in-cell (CIC) with spectral differentiation can give errors
larger than the force itself for individual point targets. At 3/8
separation the largest relative error increased from 1.75 to 14.0.
TSC also has a reversal at the shortest separation between 32³ and
64³. Four translations do not bound every grid phase. None of these
point tests qualifies a continuum model of extended gas cells.

## Independent calculation

The [direct periodic sum](../../../../../../crates/cosmology/src/periodic_reference.rs)
uses a zero-mean potential in a unit cube. With wrapped displacement
**x** from source to target it evaluates

$$
\phi(\boldsymbol{x}) =
\frac{\pi}{\alpha^2} -
\sum_{\boldsymbol{n}} \frac{\operatorname{erfc}(\alpha r_n)}{r_n} -
\sum_{\boldsymbol{m}\ne 0}
\frac{e^{-\pi^2 |\boldsymbol{m}|^2/\alpha^2}}{\pi |\boldsymbol{m}|^2}
\cos(2\pi\boldsymbol{m}\cdot\boldsymbol{x}),\quad
r_n=|\boldsymbol{x}+\boldsymbol{n}|.
$$

We take the negative gradient analytically. Sum over five images per
axis and combine conjugate Fourier modes. Check the two choices of
(α, maximum mode norm), (3.5, 7) and (4.5, 9), for every pair. Require
each component to agree to 1e-11 times the larger of unity and the
absolute first result. Tests cover finite differences, the background
Laplacian, exchange, scaling, periodicity and invalid inputs.

The [Rust driver](../../../../../../crates/cosmology/examples/periodic-force-check.rs)
uses binary64. For the split, add the screened short energy once to
the mesh pair energy. Use a Gaussian width of 1.5 cells, a 12-cell
cutoff and a spline support of 2.8 × 0.0015. The cutoff exceeds half
the box on 8³ and 16³. Opening the mutual octree to individual pairs
eliminates any multipole acceptance error from this comparison.
No close softened pair, approximate opening, gas force, expansion,
time integration or scaling claim follows.

Across the measurements, NumPy reproduced the Rust unsplit CIC
accelerations within 1.14e-13 and pair energies within 9.23e-13.
The largest total internal force component was below 3.10e-14.
The direct and phase-averaged pair results changed by at most
2.14e-13 under common translation. The 8³ accelerations reproduced
the earlier RMS changes within 3.34e-16.

## Reproduce

The Rust source at `28bfc8e29b` passed 901 workspace tests on
Rust 1.85.1 in job 2082 (10 ignored). Job 2081 passed 97 release
tests of the cosmology crate (one ignored) and strict example Clippy.
Jobs 2083–2094 each used one nnewl2 core and 4 GiB. Jobs 2095–2106
repeated all twelve cases on the opposite node and reproduced the JSON
byte for byte. The [verifier](verify.py) checks the source, registered
plan and recorded output hashes, then compares a fresh run with
absolute tolerance 1e-10, tightened to 1e-14 for work defects.
It scores the twelve 8³ frame records (six per platform) and four
8³ separation groups. Job 2107 verified both sets of outputs and
rejected [six altered controls](test_verify.py), including substituting
zero for the first 8³ volume work defect of the phase average.
Use Python 3.10 or later with NumPy.

```sh
set -eu
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=1
cargo build --locked --release -p cosmology --example periodic-force-check
work=benchmarks/m4/adaptation/volume/work/force
exe="${CARGO_TARGET_DIR:-target}/release/examples/periodic-force-check"
out=$(mktemp -d)
for n in 8 16 32 64
do
  for case in pairs centroid volume
  do
    python3 -B "$work/measure.py" "$n" "$case" "$exe" > "$out/$n-$case.json"
  done
done
python3 -B "$work/verify.py" "$out"
python3 -B "$work/test_verify.py"
```
