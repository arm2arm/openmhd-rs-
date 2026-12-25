# Why all six localized divergence RMS values rise on the first refinement

**The analytic response grows and the reconstruction residual grows with
it. Their signed interaction cancels part of both.** The limited-face
increase is especially sensitive to spatial structure outside the pattern
obtained from the analytic averages. Even removing the whole component
parallel to that pattern at 16³ would leave each of the six raw RMS values
above its original 8³ value.

This [registered reduction](PROTOCOL.md) uses the seed-1 periodic Voronoi
fields on 512 and 4,096 cells, 2.5-width shared cubic curl and the same
[independent divergence operators](../../../crates/mhd-vector-pot/src/operators3.rs).
The xy and xyz potentials have only a z component. Both sampled fields
contain the imposed mean. The reference is the independently integrated
**cell average**. All results are in code units with each mesh's own volume
weights. The three diagnostics remain separate.

## Where the change comes from

For each signed response $a=D(T)$ on the reference and $b=D(B)$ on
the cubic reconstruction, put $e=b-a$. On each mesh the squared RMS
is $\langle a^2\rangle+\langle e^2\rangle+2\langle ae\rangle$.
Take each term's fine-minus-coarse difference and divide by the sum of
the two raw RMS values. The last three columns thus **add to the raw RMS
change**, up to rounding. These are signed contributions to that change,
not RMS values of separate fields.

<!-- replay: python3 ../irregular_tables.py budget-change -->

| Potential | Operator | Raw 8³ → 16³ | Change | Analytic | Residual | Interaction |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| xy | Cell LS | 0.33220 → 0.61192 | +0.27972 | +0.86971 | +0.36042 | −0.95040 |
| xy | Arithmetic | 0.38046 → 0.73640 | +0.35594 | +0.94626 | +0.34445 | −0.93477 |
| xy | Limited | 0.41228 → 0.85409 | +0.44181 | +1.00402 | +0.66536 | −1.22756 |
| xyz | Cell LS | 0.09216 → 0.16157 | +0.06941 | +0.10498 | +0.03131 | −0.06688 |
| xyz | Arithmetic | 0.10686 → 0.20204 | +0.09518 | +0.14231 | +0.03480 | −0.08192 |
| xyz | Limited | 0.15508 → 0.23202 | +0.07695 | +0.12595 | +0.08286 | −0.13187 |

The two positive terms each describe the change in their own squared
norm. They are coupled through the negative interaction. In particular,
a more accurate magnetic field can have a larger raw RMS as cancellation
weakens. The limited response uses the difference of two independently
limited results. Applying the limiter directly to the magnetic error
would give a different diagnostic.

## What changing the amplitude alone would miss

Resolve $b=g a+u$ separately on each grid with
$g=\langle a b\rangle/\langle a^2\rangle$. The next table partitions
the same RMS change using the symmetric product identity in the
[protocol](PROTOCOL.md). The columns give the effect of changing
analytic power at fixed average squared gain, changing squared gain at
fixed average analytic power and changing the power perpendicular to
the analytic pattern.

<!-- replay: python3 ../irregular_tables.py budget-resolved -->

| Potential | Operator | Analytic strength | Gain | Perpendicular | RMS of $u$ at 16³ |
| --- | --- | ---: | ---: | ---: | ---: |
| xy | Cell LS | +0.14670 | +0.03112 | +0.10190 | 0.39883 |
| xy | Arithmetic | +0.19229 | +0.04805 | +0.11561 | 0.45427 |
| xy | Limited | +0.11425 | +0.03528 | +0.29229 | 0.68406 |
| xyz | Cell LS | +0.02011 | +0.02262 | +0.02668 | 0.10353 |
| xyz | Arithmetic | +0.03306 | +0.03208 | +0.03005 | 0.12016 |
| xyz | Limited | +0.02358 | +0.00479 | +0.04858 | 0.16907 |

The last column exceeds the corresponding coarse RMS in every row.
This rules out repairing the first refinement by adjusting only the
fine component parallel to $a$ while holding the coarse response fixed.
A field update can change both components and both grids. This is a
calculation on archived diagnostic vectors, not an impossibility result
for other operators or a separation of continuum structure from mesh
irregularity.

There is a second practical distinction. At 16³, removing the best
volume-weighted multiple of the **cubic arithmetic-face** response from
the cubic cell-LS response leaves RMS 0.20432 for xy and 0.06532 for
xyz, both below their coarse values. Doing the same with limited-face
responses leaves **0.59379 and 0.15977**, both above coarse. This
comparison measures alignment. It cannot predict how a particular
change of magnetic field will affect the nonlinear limiter.

## Proposed next short check

Test one joint correction of the shared potential traces, retaining
the cubic field $B_0$. Stack the cell fit, arithmetic face and a linear
map using the limiter coefficients frozen at $B_0$ as $L$, with equal
weights in their common units. A frozen map reproduces the limited
response at the starting field and avoids differentiating ambiguous
extrema. Its transpose is a surrogate away from that field.

With $C$ the paired face-to-cell Stokes curl, use the cell volumes
and face pyramid volumes for adjoints. Check all three adjoints, face
orientation, the baseline limited response, constant fields and the
mean before any comparison. A single shared-trace direction
$G=C^*L^*LB_0$ admits a line minimum for the surrogate at
$\alpha=\langle LB_0,LCG\rangle/\|LCG\|^2$ when the denominator is
positive. Evaluate $B_0-\alpha CG$ with **fresh nonlinear limiting**
and the unchanged field error and all three raw diagnostic gates on
both meshes. Stop on any failed first refinement. This proposal needs
no analytic target in the update. It has not been run.

## Evidence

[Measurements and source digests](result.json) · [Reader](budget.py) ·
[Tests](test_budget.py)

The protocol at `ac5f6954` preceded the reduction at `5427f14c`.
Slurm job 7413 used one CPU, Python 3.9.25 and NumPy 1.26.4. The
calculation reproduced the [paired dimensional and scaled residuals](../../../tests/reference/m2c_shared_face_localized/paired-divergence-residuals/original/verification.json)
and matched the metric, reference and volume identities. The largest
scaled arithmetic disagreement was below 8.40e−15, the absolute
signed face means below 4.69e−17 and all cubic mean errors zero at
recorded precision. Cell-LS signed means are retained without forcing
a zero sum. The maximum scaled cell-average integration uncertainty
was below 1.19e−8. The splits apply to the saved binary64 responses
without a separate propagation bound through the nonlinear limiter.

Magnetic L1 relative to the analytic fluctuation fell from 49.91% to
19.10% for xy and 53.18% to 20.43% for xyz. All six raw divergence
checks still fail. The order and finest field-error gates are unchanged.
No native case or further refinement ran.

From the repository root with NumPy installed,

```sh
d=benchmarks/m2/irregular-divergence-budget
export PYTHONPATH="$PWD/reana" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
python3 -B "$d/test_budget.py" -v
python3 -B "$d/budget.py" > reproduced.json
cmp "$d/result.json" reproduced.json
```
