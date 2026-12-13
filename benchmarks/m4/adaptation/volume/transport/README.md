# Moving gravity weights on adaptive 3D cells

13 December 2026 UTC · [Plan](PLAN.md) · [Grid displacement test](GRID_PHASE.md) ·
[28 runs](../../../../../tests/reference/m4_pm_transport/46fb6a0b41/index.json) ·
[Verification](../../../../../tests/reference/m4_pm_transport/46fb6a0b41/checks.json)

**The correction can follow a whole grid spacing without changing the
forces. A fractional shift still changes the forces on the fixed gravity
grid.** Moving the weights also left a measurable energy drift. This
option remains experimental.

## What moved

The [earlier assignment](../remap/README.md) preserved the gas mass at
each particle-mesh (PM) node when an owner split or merged. Its correction
then stayed on that grid. The [Rust implementation](../../../../../crates/cosmology/src/mesh/volume/balance/transport.rs)
now saves the factors, owner IDs, centroids and periodic windings after
an edit. At each kick it estimates node displacements using the current
masses and volume-integrated cloud-in-cell weights. It samples the saved
factors once at the displaced coordinates. The next edit uses that
instantaneous assignment as its target. The origin changes only if the
edit succeeds. The midpoint restart restores the original factors and
their reference geometry along with the two species.

This estimate follows the centroid of each Lloyd-regularized cell.
Mass changes affect the displacement estimate. The method does not
track the transfer of individual material elements through gas faces.

## Four shared gravity steps

Each periodic unit box began with **64 gas cells and 64 live dark matter
particles**. We used two gas clocks, two insertions and two removals over
four shared gravity steps of 2⁻²⁰. All values use binary64 code units,
ideal MHD, γ = 5/3, G = 1 and scale factor 1. The resolution in the table
is the PM grid. There is no tree correction or cosmic expansion.

Acceleration differences compare each species with the uncorrected
volume integral on the same trajectory and PM grid. We give each frame
equal weight and average the squared vector norms equally over the
owners of each species. The jump is the largest absolute change in
deposited potential at an edit. ΔE is the signed change in gas total,
particle kinetic and deposited potential energy, subtracting only the
dark matter self term. The table uses nnewl2 mixed-clock results.

| Weights | Grid | Gas RMS | Particle RMS | Peak jump | ΔE |
| --- | ---: | ---: | ---: | ---: | ---: |
| Moving | 4³ | 0.001976 | 0.001646 | 1.04e−13 | −3.938e−8 |
| Moving | 8³ | 0.006211 | 0.003168 | 3.15e−14 | −5.780e−8 |
| Moving | 16³ | 0.012059 | 0.004236 | 3.11e−14 | −5.741e−8 |
| Stationary | 8³ | 0.006211 | 0.003168 | 3.15e−14 | −5.760e−8 |

The edit jump remained small while the force differences grew with PM
resolution. The 8³ no-edit control had ΔE = −5.903e−8. The imposed
kicks matched the mechanical work to 1.56e−15 across both platforms,
so this agreement alone cannot establish closure with potential energy.
Disabling kicks gave zero mechanical work while the diagnostic potential
changed as the gas moved. Equal and mixed clocks at 8³ agreed in the
integrated values to 4.45e−16.

Across the transported cases, minimum pressure exceeded 0.9978.
Volume-weighted magnetic divergence RMS peaked at 0.003828 for the
linear cell least-squares fit, 0.005515 for face means and 0.005711
for limited face values, in field per length. Geometric conservation
and projection residuals stayed below 2.16e−15 and 9.76e−12.
The largest assignment stored 16,846 entries within a 20,250 candidate
bound. Peak child process RSS across all cases was 42,676 KiB. These
short tests give no memory bound for the intended 64³ gas mesh.

## Whole and fractional displacements

The [native tests](../../../../../crates/cosmology/src/mesh/volume/tests/transport.rs)
check integer shifts through periodic wraps, shear with changing masses
and a smooth sinusoid displaced by half a spacing. The RMS interpolation
errors of the normalized sinusoid were 0.013456, 0.003397 and 0.0008512
at 8, 16 and 32 nodes per axis, giving orders 1.986 and 1.997. This
measures interpolation of the factors. Physical force convergence
requires a separate test.

In the [independent replay](measure.py), shifting both species by one
PM spacing in each coordinate and recomputing the transported factors
changed an acceleration component by at most 4.00e−15 and deposited
energy by at most 2.23e−16 over the nine frames of each moving case.
The [stationary 8³ comparison](../remap/README.md#motion-relative-to-the-stored-correction)
had a maximum change of 0.03056 with factors held at their old nodes.

For an active fractional shift we added ±(1, −1/2, 1/4) to both
species and the MHD frame velocity while retaining the laboratory PM
grid. The total displacement was less than 0.00004 PM cells. After
undoing the boost the largest position and velocity differences were
3.34e−16 and 1.74e−10. The transported 8³ ΔE changed to +4.632e−8
and −1.620e−7 respectively.

The [phase replay](phase.py) evaluates the following maximum absolute
acceleration component differences against the corresponding rest
runs, over both signs, both assignments, both platforms and all times.
The correction row compares differences of fields before taking maxima.

| Gravity calculation on saved states | Gas | Particles |
| --- | ---: | ---: |
| Applied forces | 7.120e−5 | 9.082e−5 |
| Uncorrected volume integral | 7.112e−5 | 9.095e−5 |
| Change in the correction alone | 1.078e−6 | 3.767e−7 |
| Uncorrected, shift only particles back | 7.102e−5 | 3.241e−6 |
| Uncorrected, 256 samples per tetrahedron, laboratory grid | 7.075e−5 | 9.094e−5 |
| Same sampling, shift both species back | 7.994e−15 | 1.354e−14 |

At 4, 32 and 256 samples per tetrahedron the maximum gas difference
between the sampled and integrated boost responses fell from 9.97e−6
to 2.75e−6 to 1.05e−6. Both species agree to roundoff on the aligned
samples at all three resolutions. The main effect here is the position
of each species relative to the PM grid. The aligned calculation changes
no trajectory and fits no factors. Next, prescribe a translating grid
during both kicks and the intervening edits, save its origin at restart
and repeat both signs. Check gravity work separately, including on the
[changing-contact case](../CONTACT.md). General boost invariance, local
gravity timesteps and coupled collapse remain open.

## Reproduction

At `46fb6a0b41`, each platform ran nine moving and five stationary
cases, one process, four Rayon workers and 6 GiB per case. The four
midpoint restart comparisons reproduced their full traces byte for
byte within the same build. The [archive checker](check.py) also
replays the earlier stationary records. Physical trace values across
builds agreed to 1.14e−15. Both platforms reran both Python reviews
with ten workers and one thread per BLAS library. NumPy is required.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
p=benchmarks/m4/adaptation/volume/transport
python3 -B "$p/check.py" --workers 4 > active.json
python3 -B "$p/phase.py" --workers 4 > phase.json
cargo test --locked --release -p cosmology --lib
cargo test --locked --release -p cosmology --example adaptive-gravity
cargo build --locked --release -p cosmology --example adaptive-gravity
RAYON_NUM_THREADS=4 target/release/examples/adaptive-gravity mixed 8 transport 4 > moving.txt
```
