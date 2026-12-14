# Gas work and reciprocal forces on a periodic density wave

14 December 2026 UTC · [Plan](PLAN.md) · [Measurements and hashes](../../../../../../tests/reference/m4_face_work/90b15e9ce7/checks.json) · [Method](../../../../../../docs/NUMERICS.md#reciprocal-gas-and-particle-forces-on-periodic-cells)

**Keep the spectral solver as the reference.** Enforcing a work
identity for interpolated momentum reduced the gas work residual by
a factor of 56 on a fixed mesh with constant reconstruction. The gain
fell to 2.66 on a translating mesh, and the initial gas force error
rose from 21.46% to 50%. The linear reconstruction recovered much of
the force accuracy but left a large difference between the mass fluxes.
Neither experiment qualifies for collapse.

![Force errors and absolute work and energy residuals for the three methods](forces.png)

## Experiment

The [earlier contact replay](../force/live/transfer/README.md)
showed that a correction to gas energy alone lowered the resolved
mean entropy. Here both kicks retain their kinetic energy change.
The trials change the gas acceleration **and** the particle reaction.
The self forces remain spectral. The reference uses spectral forces
for all terms. All three use the same periodic particle mesh with
volume-integrated cloud-in-cell (CIC) weights for gas and point CIC
for particles.

The unit cube has 4³ gas cells, 4³ live particles and 4³ force
nodes. The gas carries a sinusoidal density and velocity perturbation
and a uniform longitudinal field of 0.25. Particles start at rest
with cosine-modulated masses. We use binary64, γ = 5/3 and
G = a = μ₀ = 1. The [plan](PLAN.md) gives the full initial state.
The generators are stationary or translate at 0.125 along x in
the same physical initial state. This changes mesh motion only.
There is no expansion, refinement or contact change.

Each run reaches 2H = 1/128. Synchronized gravity advances by
h = H or H/2, where H = 1/256. Alternate gas layers use h and h/2.
The two fine intervals contain four scheduler ticks, each interval
having a midpoint and a closing tick. Per gravity step there are
192 periodic faces and 320 committed transfers, including 128 across
unequal clocks. At H we restart the joint state and compare the entire
remaining trajectory and final native digest.

## Force accuracy and energy

For the initial continuum sources, gas sees the cell average of
−0.5 sin(2πx) and particles see +0.24 cos(2πx), both along x.
The force columns give the relative RMS error of each cross force.
The work and total columns are signed changes over 2H in units of
10⁻⁶ of the code energy unit. Gas work includes the gas contribution
to the change in interaction potential. Total energy also includes
the particle contribution, both self terms and both kinetic kicks.

| Mesh | Force | Gas error | Particle error | Gas work at H | Gas work at H/2 | Total at H/2 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Fixed | Spectral | 21.46% | 36.34% | +20.8248 | +20.8220 | +21.7479 |
| Fixed | Constant | 50.00% | 59.47% | +0.3727 | +0.3699 | +1.3924 |
| Fixed | Linear | 25.00% | 39.21% | +18.2612 | +18.2584 | +19.1912 |
| Translating | Spectral | 21.46% | 36.34% | +32.7469 | +32.7439 | +31.5979 |
| Translating | Constant | 50.00% | 59.47% | +12.3024 | +12.2992 | +11.2366 |
| Translating | Linear | 25.00% | 39.21% | +30.1842 | +30.1812 | +29.0404 |

The discrete Fourier test checks a different question. For one
wavelength across n cells, put θ = 2π/n. Relative to the spectral
cross force, constant reconstruction multiplies the response by
sin(θ)/θ. Linear reconstruction adds a factor 1 + sin²(θ/2).
Both gas and particles obey those symbols at n = 4 and 8. Agreement
with the discrete symbol is compatible with a large continuum error.
The 8³ result is an operator check only.

## Why mesh motion matters

The [replay](audit.py) splits the gas contribution into the difference
between kick work and the work of interpolated momentum, the effect of
using a time-averaged potential, the combination of swept mass and
changing volume weights, and the difference between the recorded
relative mass flux and the interpolated one. For the spectral reference
the comparison uses the constant face interpolation. At H/2 the four
terms in the same units as above are

| Mesh | Force | Force mismatch | Time weighting | Mesh motion | Flux difference |
| --- | --- | ---: | ---: | ---: | ---: |
| Fixed | Spectral | +20.4472 | −0.000002 | 0 | +0.3748 |
| Fixed | Constant | <1e−12 | −0.000004 | 0 | +0.3699 |
| Fixed | Linear | <1e−12 | −0.000004 | 0 | +18.2584 |
| Translating | Spectral | +20.4388 | −0.000068 | +11.8273 | +0.4779 |
| Translating | Constant | <1e−12 | −0.000070 | +11.8274 | +0.4719 |
| Translating | Linear | <1e−12 | −0.000103 | +5.8903 | +24.2910 |

On the translating mesh the motion term accounts for 96.2% of the
constant residual. For linear reconstruction the flux difference
accounts for 80.5%. Halving the step changes the gas residual by
less than 0.8% in each pair. The next comparison needs independent
spatial refinement of the force and gas meshes and a check of the
swept mass against the changing assignment weights. Include
fluid-selected motion before returning to repeated contacts.

## Checks and reproducibility

[The independent calculation](modes.py) integrates the CIC basis on
each translated box and evaluates the periodic Green function by
direct Fourier summation. It reconstructs both species' accelerations
and potentials at every force sample. The largest error in any
replayed identity was 5.67e−15, including total energy accounting.
That measures the consistency of the budget. The table above reports
the physical energy drift. The maximum measured combined force was
4.52e−17 or smaller in each component. The mass-weighted mean of
log(P/ρ^γ) increased in all 36 gravity intervals. Its smallest
increase was 1.07e−5. Positive mean entropy production alone gives
no bound on numerical heating.

All 12 restarts matched. The maximum absolute magnetic divergence
was below 2.94e−18 over the recorded endpoints for all three diagnostics.
These are the trace of the independent linear least-squares field fit
and two finite-volume flux sums per volume. The latter use respectively
the arithmetic face mean and the mean of the two reconstructions
limited by neighbor extrema. This field is uniform.

REANA used source `90b15e9ce7bdc9d6a082b684c65207e043595f8c` and
the locked dependencies. The release suite passed 38 library and 12
example tests, including the near-zero periodic drift regression.
Each evolution requested four CPU cores and 8 GiB with one Rayon
team and single-threaded BLAS. Independent cases ran concurrently.
The raw ASCII records are in the [compressed archive](../../../../../../tests/reference/m4_face_work/90b15e9ce7/waves.json.gz).

Two checks needed repair. The original general geometry constructor
exhausted its predicate budget on the 8³ lattice. The exact product
constructor used for regular meshes passed at both resolutions.
The irregular shifted tests still exercise the general geometry.
The first six workflows completed the evolutions and restart checks
but the Python review expected two ticks. The scheduler advances by
one half of the finest step. We verified the saved bytes against the
original outputs, corrected the tick count to four and replayed the
unchanged records in six separate jobs before allowing refinement.
The checks still require every face history and the original 1e−10
tolerance. A corruption test now rejects a count of two.

From the repository root with Python 3.11, run the archived checks
and optionally reproduce the figure with Matplotlib.

```sh
d=benchmarks/m4/adaptation/volume/work/flux
python3 -B "$d/test_flux.py" -v
python3 -B "$d/plot_flux.py" forces.png
```

For a new run, build the locked release example from the recorded
source. The driver accepts `smooth MOTION-FORCE LEVEL THREADS`.
The two motions are `fixed` and `drift`. Use `spectral`, `constant`
or `linear` for the force. Level 1 uses H. Run level 2 only after
the corresponding level 1 replay and entropy checks pass.
[run_case.py](run_case.py) checks the source, binary and prerequisite.
The [Slurm launcher](submit.py) stages independent dependency chains
on two nodes when the pinned build and input manifests are available.
