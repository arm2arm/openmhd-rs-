# Adaptive gravity during splits, merges and motion

13 December 2026 UTC · [Plan](PLAN.md) · [Displacement check](TRANSLATION.md) ·
[Run index](../../../../../tests/reference/m4_pm_remap/a555f1fc6c/index.json) ·
[Checks](../../../../../tests/reference/m4_pm_remap/a555f1fc6c/checks.json)

**The constrained weights removed almost all of the instantaneous
change in PM energy. A correction left on the grid also introduced
a dependence on how far the matter had moved.** Keep this version
experimental. Solver defaults and the scientific acceptance criteria
are unchanged.

## Forces on the actual trajectories

In the periodic unit box we began with 64 Lloyd-regularized 3D gas
cells and 64 live dark matter particles. Both species took gravity
kicks from the same field. We used two gas clocks, two insertions and
two removals over four shared gravity intervals of 2⁻²⁰. All values
are binary64 in code units with G = 1, γ = 5/3 and scale factor 1.
No tree force, expansion or magnetic cleaning change was included.

The [retained method](../../GRAVITY.md#retained-pm-sources) transported
a fixed set of 64 mass points. The [constrained method](PLAN.md)
used one factor per gravity node to preserve the node masses through
each edit. At each kick it integrated the shape of the current
Voronoi cells. Each method returned forces with the transpose of its
own assignment. Only gas deposition differed. Dark matter used the
usual point cloud-in-cell weights throughout.

We first [replayed](frozen.py) both methods on nine archived states per
case. Then we evolved each on its own trajectory. The table gives
RMS vector differences from the uncorrected piecewise-constant
volume integral on that same trajectory. Each frame has equal weight,
as does each owner of a species within that frame. These values
measure the effect of the assignment at a fixed force resolution.
They cannot establish continuum accuracy.

| PM grid | Retained gas | Constrained gas | Retained particles | Constrained particles |
| --- | ---: | ---: | ---: | ---: |
| 4³ | 0.07094 | 0.001976 | 0.006355 | 0.001646 |
| 8³ | 1.46388 | 0.006211 | 0.121019 | 0.003168 |
| 16³ | 3.91211 | 0.012059 | 0.955124 | 0.004236 |

With just 64 retained points, finer PM sampling resolves the points
as distinct sources. Their differences from a volume source grew
on each successive grid. The constrained method's differences also
grew. An independent integration with 4, 32 and 256 samples per
oriented tetrahedron approached the uncorrected volume integral
monotonically in trajectory RMS for both species in every case.
On the 8³ constrained path the finest differences were 5.16e−4
or less for gas and 1.39e−4 or less for particles.

## Energy and impulse

An edit changes the density inside recipients without advancing
time. The uncorrected column below evaluates that change on the
constrained path with the factors removed. The other jump columns
use the fields actually applied on each trajectory. Each jump is the
maximum absolute change across the four edits. The signed ΔE includes
gas total energy, particle kinetic energy and deposited PM energy
minus **only the dark matter self term**. This common definition
differs from the earlier all-point pair diagnostic.

| PM grid | Uncorrected jump | Retained jump | Constrained jump | Retained ΔE | Constrained ΔE |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4³ | 4.81e−5 | 0 | 1.05e−13 | −5.89e−8 | −3.94e−8 |
| 8³ | 2.75e−5 | 5.55e−17 | 3.15e−14 | −9.03e−8 | −5.76e−8 |
| 16³ | 5.97e−5 | 0 | 3.06e−14 | −1.69e−7 | −5.69e−8 |

The energy changes above are from the nnewl2 trajectories. A printed
zero means identical binary64 deposited energies. The other build
agreed in physical trace values to 1.36e−15 or better. The 8³
constrained run without edits gave ΔE = −5.90e−8. The remaining
work discrepancy therefore exists even at fixed cell count.
With kicks disabled, the *diagnostic* potential still evolved as the
gas moved. There was zero kick work. No thermal compensation was used.

Over both methods and platforms the largest absolute changes during
an edit were below 1.66e−14 in gas mass per PM node and 1.49e−12 in a
particle acceleration component. The largest kick-work budget
residual was below 1.36e−15. Minimum pressure exceeded 0.9978.
The maximum geometric conservation and projection residuals were
2.16e−15 and 9.76e−12 or less. Volume-weighted RMS magnetic divergence
peaked at 0.003828 for the linear cell least-squares fit, 0.005515 for
face means and 0.005711 for limited face values. These are separate
operators applied to the reconstructed field.

## Motion relative to the stored correction

The [one-spacing displacement](TRANSLATION.md) translated all matter
along each axis on four post-edit states. Translating the correction
with the matter preserved forces to 3.56e−15 or better, as did
transporting the retained points. Leaving the factors at their old
nodes changed the forces even for this integer shift.

| PM grid | RMS gas change | RMS particle change | Peak component change | Peak potential change |
| --- | ---: | ---: | ---: | ---: |
| 4³ | 0.002331 | 0.001745 | 0.01618 | 1.15e−4 |
| 8³ | 0.003829 | 0.003010 | 0.03056 | 3.60e−4 |
| 16³ | 0.009299 | 0.004271 | 0.07772 | 3.74e−4 |

The no-edit case retained unit factors and had only roundoff changes.
This displacement is a diagnostic on saved states. It leaves out the
intervening dynamics. Before a longer collapse, test how the correction
moves with the gas under bulk translation, shear and mass exchange.
Require reciprocal short-range forces, expansion, a converging energy
budget and independently refined motion. The separate [27-cell
contact](../CONTACT.md) has no owner insertions or removals. Its
energy residual remains open.

## Storage and replay

| PM grid | Peak sparse entries | Candidate bound | Stored factor bytes | Max updates per edit | Max factor ratio |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4³ | 2,745 | 3,408 | 512 | 30 | 1.023 |
| 8³ | 5,760 | 6,987 | 4,096 | 73 | 1.128 |
| 16³ | 16,846 | 20,250 | 32,768 | 162 | 1.268 |

The table covers the mixed constrained cases. Each fit also needs a
temporary sparse transpose, row normalizations and grid vectors.
Peak child-process RSS across all cases was 42,192 KiB. These tiny
problems do not bound resources for the 64³ target.

Both platforms ran seven cases per method at `a555f1fc6c`, one process
and four Rayon workers per case. At 8³ both methods reproduced full
traces byte for byte after a halfway restart on each platform.
The largest equal-clock versus mixed-clock difference in integrated
values was 2.23e−16 or smaller. The new retained controls also
reproduced the earlier 8³ retained diagnostics to 1e−10.

The [launcher](run.py) pins each command and executable. The archive
uses length-delimited ASCII records inside XZ, storing identical
restart traces once per build. The [verifier](verify.py) checks run
identities, compares physical records across builds and reconstructs
both force fields, the two kicks, drift and conservation budgets.
Run these commands from the repository root with NumPy installed.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
p=benchmarks/m4/adaptation/volume/remap
python3 -B "$p/frozen.py" --workers 4 > frozen.json
python3 -B "$p/verify.py" --workers 4 > active.json
cargo test --locked --release -p cosmology --lib
cargo test --locked --release -p cosmology --example adaptive-gravity
cargo build --locked --release -p cosmology --example adaptive-gravity
RAYON_NUM_THREADS=4 target/release/examples/adaptive-gravity mixed 8 balanced 4 > balanced.txt
```
