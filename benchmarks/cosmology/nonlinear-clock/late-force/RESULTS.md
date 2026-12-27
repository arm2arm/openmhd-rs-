# The late forces pass the tolerances without a decreasing error trend

All [registered force comparisons](PROTOCOL.md) passed for this
single a = 1 snapshot. The largest error against either softened
periodic reference on the 64 preselected targets was 0.02346% or
less. Yet the origin error rose from 0.01281% to 0.02294% on
refinement. The all-particle sensitivity to a half-cell shift also
increased. These measurements do not show monotone convergence.

All table entries are relative vector RMS differences, expressed as
percentages. The first two columns compare with the αL = 6 Ewald
reference on 64 particles. The last two compare translated forces
with the same mesh at the origin on all 262,144 particles.

| PM grid | Origin vs Ewald | Half shift vs Ewald | Whole vs origin | Half vs origin |
| --- | ---: | ---: | ---: | ---: |
| 128³ | 0.01281% | 0.01322% | 5.37e−12% | 0.02141% |
| 256³ | 0.02245% | 0.02345% | 4.31e−12% | 0.03660% |
| 512³ | 0.02294% | 0.02114% | 2.82e−12% | 0.04194% |

The all-particle origin changes were 0.02208% from 128³ to 256³ and
0.02930% from 256³ to 512³. The end-to-end change was 0.02382%.
The two Ewald splits agreed to 2.31 × 10⁻¹⁴ relative RMS. The
nearest neighbor among these targets was 0.03865 comoving Mpc/h
away. None lay inside the 0.028 spline radius. These targets
therefore miss the close pairs driving the [50.37% softening
response](../softening/RESULTS.md) on the full catalogue.

The [complete report](results.json) retains signed vectors, responses,
coherence and tail errors. See the [five reference controls, two direct
sums and eight mesh runs](logs/provenance.json) and the [shared
512³ capture](../softening/logs/provenance.json). The Rust release
was built at `1d7e6b3b46`. The two Python capture revisions are
`40b5becf9a` and `9b44a7ad8b`. The [reader](review.py) checks the
source, executable, arguments, native packet hashes, translated
positions and identities. For replay, follow the [staging
instructions](PROTOCOL.md#execution) and use Python with NumPy and
SciPy. The large raw packets remain in their REANA workspaces.

The snapshot is the result of earlier Rust evolution. Force agreement
on it cannot resolve the matched power and halo discrepancies, justify
a clock for a full history or qualify [#66](https://github.com/arm2arm/openmhd-rs-/issues/66).
