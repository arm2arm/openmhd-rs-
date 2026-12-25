# Why reducing divergence did not improve the field

**The first refinement failed all six comparisons.** This test asked
whether the previous [axial construction](../irregular-components/AXIAL.md)
could be replaced by a single procedure using only available simulation
data. The [screen](PROTOCOL.md) used the same rule for each grid.
The Rust cubic calculation regenerated both original fields at both
resolutions exactly. Only the subsequent review had access to the
reference fields. The earlier construction used those fields directly.

## Results

The entries give cubic → screened. The measurements are from the
original Rust observer. Magnetic L1 is relative to the integrated
magnetic fluctuation. The other columns are raw volume RMS divergence
in code units, with the limiter recomputed on the delivered fields.

<!-- replay: python3 ../irregular_tables.py screened -->

| Potential | Mesh | Magnetic L1 | Cell fit | Arithmetic face | Limited face |
| --- | --- | ---: | ---: | ---: | ---: |
| xy | 8³ | 49.91% → 53.23% | 0.33220 → 0.12527 | 0.38046 → 0.15686 | 0.41228 → 0.13082 |
| xy | 16³ | 19.10% → 26.39% | 0.61192 → 0.18591 | 0.73640 → 0.25625 | 0.85409 → 0.21139 |
| xyz | 8³ | 53.18% → 59.58% | 0.09216 → 0.03394 | 0.10686 → 0.03875 | 0.15508 → 0.04272 |
| xyz | 16³ | 20.43% → 28.13% | 0.16157 → 0.05401 | 0.20204 → 0.07264 | 0.23202 → 0.05906 |

The correction lowered every individual divergence measurement.
It lowered the coarse readings enough that every fine reading still
exceeded its own coarse comparator. The physical L1 increases were
0.00257–0.01266, with integration allowances below 4.81e−10. The
two-level physical orders fell from 1.182 to 0.808 and from 1.150
to 0.852. Each solve used all 64 iterations, so this is evidence
about the registered finite procedure. The optimum is unknown.

No 32³ run, time evolution or production change followed. The original
8³–32³ thresholds and failures remain in force. Even the independently
integrated [analytic samples](../../../docs/galaxy/M2C_SHARED_FACE_VALIDATION.md#divergence-response-on-the-analytic-samples)
show an initial rise. Conservation of signed face flux does not
imply small local RMS divergence.

## Where the error entered

This retrospective [breakdown](attribution.json) uses the recorded
16³ fields and the sampled potential. Each column sums the change in
physical L1 over one disjoint set of cells. Negative means improved.
The middle column covers a zero sample next to a nonzero sample across
a Voronoi face. The last covers all other zero samples. These sets
describe the discrete input, without assuming that any particular
cell lies entirely outside the analytic support.

<!-- replay: python3 ../irregular_tables.py screened-regions -->

| Procedure | 707 nonzero | 571 adjacent | 2,818 other | Total |
| --- | ---: | ---: | ---: | ---: |
| xy screened | +0.006723 | +0.001411 | +0.004518 | +0.012651 |
| xy using reference | +0.000448 | −0.001107 | +0.000629 | −0.000030 |
| xyz screened | +0.001699 | +0.000479 | +0.001455 | +0.003633 |
| xyz using reference | +0.000074 | −0.000277 | +0.000200 | −0.000002 |

The improvement with access to the answer comes from the adjacent
cells in both examples. The procedure without it adds error in all
three regions. Cells without a nonzero immediate neighbour account for
35.7% and 40.1% of the extra error. Reducing the reach of the correction
alone would still leave substantial losses on cells with a signal.

### Would damping the update work?

Write the field as $B_c+t\Delta B$, with the saved increment fixed.
At $t=0$ the right derivative of the physical L1 error is the sum
of $V_i e_i\cdot\Delta B_i/|e_i|$ for nonzero initial errors
$e_i$ and $V_i |\Delta B_i|$ at exact matches, divided by total volume.
On the stored references the 16³ slopes are +0.003026 and +0.000667.
Convexity precludes an L1 improvement along either positive ray.
The slopes with the earlier reference-dependent directions are
−0.004883 and −0.001414.

Independently, the difference between fine and coarse **squared** RMS
is a quadratic in a common multiplier for each linear diagnostic.
Its minima are +0.016759 and +0.025089 for xy and +0.001602 and
+0.002015 for xyz, in cell and arithmetic order. No common damping
factor on these directions reverses any of those four increases.
The limited response is nonlinear. A different direction would need
a new test. The [held-out potential test](PREDICTION.md#result) predicted the
correct direction in only three of six comparisons. It rules out
using that estimate alone to guide the next correction.

## Evidence and replay

[Raw outputs](observations.tar.gz) · [Measurements](audit.json) ·
[Error attribution](attribution.json)

Commit `3434c5ca` preceded the trial at `8dff8f72`. Slurm job 7534
passed 23 controls on nnewl2. Array 7535 used one core and 4 GiB
per case, two concurrent. Case time was 3.24–3.26 seconds at 8³
and 16.42–16.53 seconds at 16³. Peak process RSS was 118,592 KiB.
Job 7536 checked all signed fields, the axial constraint, the paired
exchange and the energy from the native responses. The maximum
scaled disagreement between independently recomputed and native
divergences was below 7.74e−15. Absolute scaled signed face means
and mean-field errors were below 1.04e−17. Job 7546 at `f5622b46`
passed 24 controls and repeated the full review before attribution.
The archived Rust binary digest identifies the build from `08919c5b`.

Use Python 3.9.25, NumPy 1.26.4 and SciPy 1.11.3 on x86-64 Linux.
From the repository root in an allocated worker, replay without a
new optimization.

```sh
set -eu
d="$PWD/benchmarks/m2"
j="$d/irregular-joint-trace"
l="$d/irregular-feasibility"
n="$d/irregular-nonlinear"
s="$d/irregular-screened"
export PYTHONPATH="$PWD/reana:$j:$l:$n"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
for t in "$j/test_joint.py" "$j/test_review.py" "$l/test_feasibility.py" \
         "$n/test_nonlinear.py" "$s/test_screen.py"
do
    python3 -B "$t" -v
done
python3 -B "$s/attribute.py" > reproduced.json
cmp reproduced.json "$s/attribution.json"
```

To regenerate after the controls, use one independent job for each
combination of family (xy, xyz) and N (8, 16) with a fresh output directory.

```sh
python3 -B "$s/run_screen.py" "$program" "$family" "$N" "$family-n$N"
```

The program is the release build of `mhd-vector-pot` example
`m2c-curl-profiles`. Package the four directories' `result.json`,
`native.bin`, `screen-native.bin` and `trace.bin` under their relative
names in a new tarball. Pass it to `audit_screen.py` to check the
physical results. Fresh builds and archive metadata may change hashes.
