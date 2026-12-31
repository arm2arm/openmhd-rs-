# A growing two-fluid mode on moving Voronoi planes

**30 December 2026 UTC. All four uniform controls passed. All eight
perturbed cases failed gas growth at 8³.** We stopped before 16³.
Each box evolves 512 gas cells and 512 dark particles from a = 0.25
to 0.3125 with live periodic gravity, magnetic expansion and the same
two gravity kicks. The [protocol](PROTOCOL.md) gives units, EOS, mesh,
field definitions, controls and thresholds.

## What changes with motion

At 64 equal steps in ln a the fundamental amplitudes relative to their
initial values were as follows. The decision uses the centroid mode.
The integral column integrates the piecewise constant gas density
exactly over all the changing rectangular Voronoi cells.

| Field | Motion | Gas centroid | Gas integral | Gas target | Centroid error | Dark matter |
|---|---|---:|---:|---:|---:|---:|
| Zero | Fixed | 1.156650 | 1.156650 | 1.195827 | 3.276% | 1.249284 |
| Zero | Planes | 1.147871 | 1.156747 | 1.195827 | 4.010% | 1.249234 |
| Guide | Fixed | 1.160143 | 1.160143 | 1.191718 | 2.649% | 1.249297 |
| Guide | Planes | 1.151600 | 1.160245 | 1.191718 | 3.366% | 1.249248 |

The guide **increased** gas growth by 0.003493 on fixed cells and
0.003729 with plane motion. The continuum prediction decreases by
0.004109. The [original fixed Cartesian Drift result](../RESULTS.md)
also decreases, by 0.004682. Motion affects the way a centroid sum
samples a nonuniform grid. The fixed and moving *integrals* agree
within 0.00011 in each field. Both still miss the growth target and
reverse the magnetic trend. Doubling the step count changed the
gas amplitude by under 0.005%. This implicates a spatial error common
to both paths. It does not isolate a particular Riemann flux.

With the moving guide, the integrated transverse response was
0.160434 versus integrated compression 0.160245, a difference of
+0.000189. Maximum relative volume change at the end was 0.000155.
The raw energy defect was +2.856 × 10⁻¹² in code units. The fixed
guide gave +7.703 × 10⁻¹³. These defects remain in the data.

## What passed

The only failed decision per perturbed run was the 2% gas growth
limit. All 268 checkpoint pairs agreed exactly. Across the 12 boxes,
maximum relative species mass error was under 1.14 × 10⁻¹⁴. The
geometric conservation residual stayed below 2.78 × 10⁻¹⁷ and the
linear residual below 10⁻¹¹. The largest normalized divergences
h |div B*| / (√a √ρg/4), with h = 1/8, were below 9.90 × 10⁻¹⁷
for the area-weighted least-squares trace, 2.00 × 10⁻¹⁶ for
arithmetic faces and 2.05 × 10⁻¹⁶ for limited linear faces.
A transverse wave with planar symmetry is a weak test of divergence.

## Replay

The [control receipts](controls/provenance.json) include 11 Rust and
eight Python checks. The protocol retains the two earlier failed
synthetic tests. The [physical receipts](rows/provenance.json) pin
the command and binary for each compressed stream. The solver is
the locked Linux release at `86f92ad15`, the corrected controls at
`789f60ac0`. Use Python 3.12 from this directory. The reader returns
status 1 for the recorded science failure. Status 0 would change
the result.

```sh
rc=0
python3 -B motion.py rows > /tmp/linear-growth.json || rc=$?
test "$rc" -eq 1 && cmp results.json /tmp/linear-growth.json
```

The example accepts `--fixed-linear` or `--planes`, then `zero 32`,
`guide 32`, or `warm-{zero,guide} 8 {32,64}` with one choice per
argument. Each physical command gets a separate REANA job.
The [compact follow-up](compact/PROTOCOL.md) changes the face method.
Both studies use synchronized steps and centroid gas gravity.
