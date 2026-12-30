# Does the second increment matter at both weights?

**At the first cell crossing, applying the second increment raised energy
retention by 1.302 percentage points at λ = 1 and by 0.0073 points at
the mesh weight.** Its effect depended on the weight. No combination
reached either printed interval.

The [supplement](PROTOCOL.md) followed the short N = 16 result of the
[weight sweep](../README.md). Each pair uses the same fixed cubic mesh,
coupled gas history, magnetic face traces, time steps, discrete seed
and rectangular Fourier candidate. Each stage computes two potential
increments. The first-only case discards the second before advancing
the shadow, including at the predictor. Thus the comparison measures
applying that increment, with no change in operator or solve path.

## t = 1/16 at 16 × 16 × 32

Energy is in percent of the initial magnetic energy. Axial is mean
absolute field along the tube divided by initial RMS field. Translation
is the mean norm of the field error from translating the starting curl
by (1, 1, 2) cells, divided by the field scale of 0.001.

| Weight | Increments applied | Energy | Axial | Translation |
| --- | ---: | ---: | ---: | ---: |
| s = 0.00246078 | 1 | 99.9710% | 0.00050455 | 0.005156 |
| s | 2 | 99.9783% | 0.00051039 | 0.005171 |
| 1 | 1 | 98.0124% | 0.00018587 | 0.011574 |
| 1 | 2 | 99.3142% | 0.00028036 | 0.006386 |
| [Figure 15 interval](../../FIGURE15.md) | | 96.611–96.883% | 0.00087149–0.00101314 | |

Subtracting the second-increment effect at s from its effect at 1 gives
+1.2945 percentage points in energy and +0.00008865 in the axial ratio.
At λ = 1 the second increment nearly halved the translation error.
At s it increased that error slightly. The difference in the two
responses is consistent with the residual left after one solve. For a
single transverse mode with eigenvalue e of Cᵀ V C and screen diagonal
d = λD, the fraction remaining after the first increment is d/(e+d).
The second reduces it to the square of that fraction. The periodic
mode test checked both expressions across all six weights.

The earlier [coupled Screened run](../../faces/RESULTS.md#first-cell-crossing)
retained 97.4588% with axial ratio 0.0000937. The first-only λ = 1
replay here keeps the original **reference** magnetic traces in the
face calculation even as its own field changes. It also retains the
rectangular Fourier solve. The difference from that coupled run cannot
be assigned solely to the pass count.

## Verification and replay

All three controls and four trajectories used the same executable from
`42ac58410` in separate REANA workflows. The two repeated pairs reproduced
all six output files of the original two-pass runs byte for byte. All four
reference stage hashes and the saved gas and magnetic reference fields
match the short sweep. [Workflow receipts](runs.json) and
[results](report.json) retain the measurements, four pairs of divergence
diagnostics and the two differences of changes.

Follow the [rebuild and download instructions](../REPLAY.md) using
this folder's manifest, its solver revision and its four trajectories
`first-mesh`, `both-mesh`, `first-one` and `both-one`. Save each
workflow's three XZ files under its case key. In the first-only data
the solve header starts with `TUBE_FIRST_1`. Its second norm records
the discarded increment. With `$work` pointing to these four directories'
parent, run the following from the repository root.

```sh
d=benchmarks/m2/inclined-tube/weights/passes
python3 -B "$d/measure.py" "$work" | cmp - "$d/report.json"
```

Published intervals derived from Springel, Mayer & Pakmor (2026),
[Figure 15](https://arxiv.org/pdf/2609.35989v1#page=27), under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
