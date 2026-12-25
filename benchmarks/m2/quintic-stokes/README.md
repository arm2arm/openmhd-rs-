# What limits the first irregular refinement?

**All six localized divergence trends fail, even on independently
integrated magnetic averages.** A continuous quintic potential improves
magnetic accuracy over the cubic on all 12 inputs. Two families clear
both refinement steps. Three stop at 16³. This is a static reference
operator only. No evolution, default or earlier decision has changed.

[Registered experiment](PROTOCOL.md) · [Raw fields and signed diagnostics](observations.tar.gz) · [Measurements and decisions](review.json) · [Follow-up design](ATTRIBUTION.md)

## The six comparisons

The two localized potentials have only a z component. Its spatial
dependence is xy or xyz in the original centered and scaled coordinates,
multiplied by a smooth cutoff. The transition from radius 0.2 to 0.35
spans just 1.2 nominal cells at 8³ and 2.4 at 16³. Each row gives the
raw volume-weighted RMS of one discrete divergence in field per unit
length on the same pair of periodic seed-1 Voronoi meshes. A pass
requires a decrease. Each field includes the same imposed mean.

<!-- replay: python3 tables.py fields -->

| Field and measurement | Analytic cell averages, 8³ → 16³ | Cubic, 8³ → 16³ | Quintic, 8³ → 16³ |
| --- | ---: | ---: | ---: |
| xy, cell fit | 0.56543 → 1.06809 | 0.33220 → 0.61192 | 0.38426 → 0.79287 |
| xy, arithmetic face | 0.62302 → 1.20208 | 0.38046 → 0.73640 | 0.43693 → 0.92466 |
| xy, limited face | 0.86019 → 1.41824 | 0.41228 → 0.85409 | 0.51885 → 1.14868 |
| xyz, cell fit | 0.18584 → 0.24733 | 0.09216 → 0.16157 | 0.12112 → 0.20423 |
| xyz, arithmetic face | 0.20204 → 0.29117 | 0.10686 → 0.20204 | 0.13707 → 0.24779 |
| xyz, limited face | 0.28282 → 0.35881 | 0.15508 → 0.23202 | 0.20889 → 0.31001 |

The cell fit takes the trace of an independent area-weighted affine
fit to neighboring magnetic averages. Arithmetic faces average the
two adjacent fields. Limited faces extrapolate their affine slopes
to the face centroid, clipping each component against local extrema.
Both face operators sum the outward normal flux and divide by volume.
These are the [original Rust measurements](../../../crates/mhd-vector-pot/src/operators3.rs).
The [independent SVD calculation](attribution.py) reproduces the signed
values on both native fields within 1.90e−13 of field scale at each
cell for the six cases in the follow-up.

For the analytic column the input bypasses potential sampling and
curl reconstruction entirely. The analytic field obeys the continuum
constraint. Inferring the flux through a polygon from neighboring
cell averages can still introduce an error. Volume averaging loses
information about variation across the face. The spatial derivatives
also weight differences by an inverse cell length. A paired sum over
the box can vanish while individual cells have substantial residuals.

The reconstructed fields have a second problem. With $T$ the independent
cell averages and $B$ the delivered field, define $r=D(B)-D(T)$,
reapplying any limiter on each field. At fixed geometry,

$$
\|D(B)\|_V^2=\|D(T)\|_V^2+2\langle D(T),r\rangle_V+\|r\|_V^2.
$$

For the quintic xy arithmetic measurement the change in mean square
from 8³ to 16³ is $1.05685-0.69680+0.30405=0.66410$ in the order
of those three terms. The RMS of $r$ itself grows from 0.40390 to
0.68351. It grows on the other five localized measurements too.
The negative cross term partly cancels the growth. A smaller raw
RMS can therefore coexist with a less accurate magnetic field. Even
without clipping in the observer, the quintic extrapolated RMS rises
from 0.43016 to 0.87580 for xy and 0.14575 to 0.23389 for xyz.

## A different failure on the irregular wave

The smooth oblique wave has a known amplitude 0.1. Magnetic vector L1
as a percentage of that amplitude drops from 27.1543% to 4.7613%
at 8³ and from 2.4564% to 0.02484% at 16³ when changing cubic to
quintic. The first four rows use the same quintic field in each
column. The unlimited row is an observer control only.

<!-- replay: python3 tables.py wave -->

| Divergence RMS | 8³ | 16³ | Trend |
| --- | ---: | ---: | --- |
| Cell fit | 0.142949 | 0.085428 | Pass |
| Arithmetic face | 0.162061 | 0.120244 | Pass |
| Extrapolated face before clipping | 0.181995 | 0.060164 | Control |
| Limited face | 0.175023 | 0.191316 | Fail |
| Limited face on analytic averages | 0.202846 | 0.191362 | Control |

Clipping reverses the trend of the extrapolation. Its contribution
to the change in squared RMS is +0.03547 including the cross term,
offsetting −0.02950 from the unlimited extrapolation. The independent
analytic limited RMS decreases. The native coarse input suppresses it
by about 0.0278 while the fine input almost reproduces it. The RMS
of the signed native minus analytic limited response falls from
0.032541 to 0.000176. Replacing the registered diagnostic with that
difference would change the question.

## Accuracy and release decisions

The localized errors below divide vector L1 by the L1 of the analytic
cell-average fluctuation. At 16³, cubic gives 19.0954% and 20.4265%.
The observed order uses physical L1 from 8³ to 32³ divided over two
refinements. Two smooth static ladders offer no general order guarantee.

<!-- replay: python3 tables.py errors -->

| Family | Quintic relative L1, 8³ | 16³ | 32³ | Observed order | Decision |
| --- | ---: | ---: | ---: | ---: | --- |
| Localized xy | 47.1037% | 16.8621% | Held | — | Three increases |
| Localized xyz | 46.2653% | 16.3680% | Held | — | Three increases |
| Irregular wave | 6.9408% | 0.02722% | Held | — | Limited increase |
| Regular wave | 6.9949% | 0.02829% | 0.0002862% | 7.035 | Static pass |
| O02, seed 1 | 0.002907% | 0.00003849% | 0.0000006435% | 6.035 | Static pass |

The [Rust reference](../../../crates/mhd-vector-pot/src/operators3/quintic.rs)
uses one centroid per lattice bin and actual oriented Voronoi polygons.
The occupancy assumption can break during motion or adaptation.
Irregular fits used 20–22 residual corrections. The largest relative
sample residual was 4.65e−13 or smaller. The regular-grid field agrees
with the independent cardinal Fourier calculation within 1.28e−15.
The largest scaled Stokes replay gap was below 4.90e−15, mean drift
below 2.50e−17 and signed face sum below 6.13e−16. The largest scaled
reference uncertainty was below 1.19e−8. The original O02 failure,
the moving-wave and shared-face decisions remain in force.

## Evidence

Protocol `40aa7eb8` preceded Rust source `d9ffb72e` and measurement
driver `cbf2530e`. Slurm jobs 7650–7651 on nnewl2 ran formatting,
five targeted controls, strict all-feature workspace Clippy and
release workspace tests (1,164 passed and 10 ignored). Job 7665
passed 13 Python controls. Array 7666 ran ten two-CPU jobs with
8 GiB each and at most three active. Job 7667 verified the release
decisions. Array 7678 ran just the two eligible 32³ cases. Job 7679
replayed the full archive. End-to-end case times included both
native operators and independent references. They ranged from
1.45–2.17 seconds at 8³, 6.74–9.84 seconds at 16³ and 47.36–76.30
seconds at 32³. Peak process RSS reached 628,336 KiB. These are
diagnostic costs, with no production speedup inferred.

The [signed follow-up](ATTRIBUTION.md) at `590e65e2` preceded
implementation `afcdc26c`. Job 7693 reran all 16 Python controls,
regenerated both decisions and decompositions in 36.04 seconds and
produced [the review](review.json). Job 7712 checked the committed
review at `5e1ac1cb` in 33.31 seconds. The review pins the raw archive
and every binary reply. The Python replay uses the original
Linux x86-64 geometry environment (Python 3.9.25, NumPy 1.26.4,
SciPy 1.11.3). Exact input digests depend on that environment.

From the repository root in an allocated worker run

```sh
set -eu
d=benchmarks/m2/quintic-stokes
g=benchmarks/m2/irregular-quartic
f=benchmarks/m2/irregular-quartic-fields
export PYTHONPATH="$PWD/reana:$PWD/$g:$PWD/$f:$PWD/benchmarks/m2/alfven"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=2
python3 -B "$g/check_evidence.py"
python3 -B "$g/test_moments.py" -v
python3 -B "$f/test_fields.py" -v
python3 -B "$d/test_quintic.py" -v
python3 -B "$d/test_attribution.py" -v
python3 -B "$d/verify.py"
```

For a new measurement, use a fresh output directory and release builds
of the two examples. The native driver reads the original binary64
face data with an additional ring of vertex offsets on each face.
Run each independent family and resolution separately. For example,

```sh
cargo test --release --locked -p mhd-vector-pot --lib -- operators3::quintic::
cargo build --release --locked -p mhd-vector-pot --example m2c-quintic --example m2c-curl-profiles
work=$(mktemp -d)
cp target/release/examples/m2c-quintic "$work/quintic"
cp target/release/examples/m2c-curl-profiles "$work/curl-profiles"
python3 -B "$d/measure.py" "$work" --programs "$work" --family xy --n 8
```

Use the same work directory for the other nine initial cases. Replay
with `python3 -B "$d/measure.py" "$work"`. Only a family marked
`release_32` can run with `--n 32`. The driver rechecks its two
parent cases first. Rerun the same replay for the complete ladder.
