# Closed magnetic flux and the six irregular divergence failures

**Two different sets of normal magnetic fluxes reproduced the same
Rust cell averages.** Both balanced flux locally to roundoff on
every cell. The three diagnostics evaluated on those cell averages
still increased with refinement for both localized fields. This
[static control](PROTOCOL.md) separates the solenoidal flux identity
from the error of inferring derivatives from a finite set of cell
averages. It gives no new spatial or moving-mesh acceptance.

The [physical flux comparison](accuracy/README.md) tests a continuous
cubic reconstruction against two independent integrals. It also
measures the effect of recovering the cell averages with and without
the first normal moment.

## What the cells retain

A Voronoi polygon is shared by two cells. The shared cubic method
uses its area average of the vector potential to reconstruct each
cell's average field. That average of the potential leaves its
values around the boundary unspecified. Yet the circulation around
the boundary gives the normal magnetic flux through the face.

For the first construction each corner takes the mean of the four
defining generators' potential samples. For the second each corner
has zero potential. The two constructions choose different values
at the face centre to preserve exactly the same polygon average.
Each assigns a single continuous linear trace on every shared edge.
With zero corners the fluctuating net flux through each whole face
is zero. Individual triangles on that face can still carry nonzero
flux. Neither construction is proposed as the physical face value.

Triangulate each face from its centre, then join each triangle to
the cell generator. The piecewise linear potential extends through
these tetrahedra with any common value at that generator. Its curl
is constant per tetrahedron. Normal flux agrees on internal
triangles because both sides use the same circulation. Thus the
independent flux-moment formula for either construction is

$$
\bar B_i=\frac{1}{V_i}\sum_{T\subset\partial i}
       (x_T-c_i)\,\Phi_{iT}.
$$

Here $x_T$ is a triangle centroid, $c_i$ the cell centroid and
$\Phi_{iT}$ the outward magnetic flux through the triangle,
including the imposed field. In the right cell the two centroids
must be in the same periodic image. The formula follows by
integrating $\nabla\cdot((x_k-c_{ik})B)=B_k$ on each tetrahedron.
Using only one flux and one centroid per polygon would discard
the variation within the face.

## Measurements

The first column of values gives the larger RMS of net flux divided
by cell volume between the two constructions. The middle three are
the **original** volume RMS measurements using the cell least-squares
gradient trace, arithmetic face interpolation and limited face
extrapolation. All four columns use field per unit length. The
last column gives the largest absolute difference of integrated
face flux between the constructions, in field times area.

| Potential and mesh | Flux balance | Cell fit | Arithmetic | Limited | Face flux difference |
| --- | ---: | ---: | ---: | ---: | ---: |
| [xy 8³](observed/xy-n8/result.json) | 2.70e−15 | 0.33220 | 0.38046 | 0.41228 | 0.015087 |
| [xy 16³](observed/xy-n16/result.json) | 8.31e−15 | 0.61192 | 0.73640 | 0.85409 | 0.006431 |
| [xyz 8³](observed/xyz-n8/result.json) | 2.64e−15 | 0.09216 | 0.10686 | 0.15508 | 0.002383 |
| [xyz 16³](observed/xyz-n16/result.json) | 7.91e−15 | 0.16157 | 0.20204 | 0.23202 | 0.001826 |

The 8³ mesh has 3,555 vertices, 7,110 edges and 4,067 faces.
The 16³ mesh has 28,133 vertices, 56,266 edges and 32,229 faces.
Every edge had three incident faces. The integer product of the
cell–face and face–edge incidence matrices was exactly zero. Across
both constructions and all four inputs the maximum scaled cell
imbalance was below 1.59e−14 and the largest scaled discrepancy
from the native cell field was below 9.10e−15. The separate
arithmetic-face replay differed by at most 8.42e−15 scaled.

The [six negative comparisons](observed/verdict.json) remain in
force. This example establishes a loss of information in going
from face data to cell means. It cannot determine which face
fluxes a coupled solver should use. A physical candidate needs an
independent normal-flux reference, accurate field evolution and
the original [spatial and moving tests](../../../docs/galaxy/M2C_SHARED_FACE_VALIDATION.md).
The experiment does not imply that the production Riemann fluxes
obey this identity.

## Evidence and replay

Protocol `9aabd4d1` preceded implementation `25e9ebb3`. Slurm job
7577 passed the geometry receipts, five moment tests, three
Stokes controls and four new tests, including a deliberate reversal.
Array 7578 ran each case independently with one CPU and 4 GiB,
at most two concurrently. Times were 1.94–2.00 s at 8³ and
9.16–9.26 s at 16³. Peak process RSS was 213,468 KiB. Job 7579
replayed the four signed traces in 5.48 s.

Use Python 3.9.25, NumPy 1.26.4 and SciPy 1.11.3 on x86-64 Linux
and run the following from the repository root in an allocated worker.

```sh
set -eu
g="$PWD/benchmarks/m2/irregular-quartic"
f="$PWD/benchmarks/m2/irregular-quartic-fields"
d="$PWD/benchmarks/m2/irregular-edge-flux"
export PYTHONPATH="$PWD/reana:$g:$f"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
python3 -B "$g/check_evidence.py"
python3 -B "$g/test_moments.py" -v
python3 -B "$f/test_fields.py" -v
python3 -B "$d/test_flux.py" -v
python3 -B "$d/flux.py" "$d/observed" > reproduced.json
cmp reproduced.json "$d/observed/verdict.json"
```

For a fresh calculation build the [Rust support exporter](../irregular-quartic/README.md#checks-and-reproducibility).
Each case needs a new subdirectory under a common output directory.
Supply one of xy and xyz and one of 8 and 16 in each job, then
replay all four from the common directory after they finish.

```sh
python3 -B "$d/flux.py" "$out" --support "$work/support" --family "$family" --n "$N"
```

Each `trace.bin` contains one little-endian binary64 potential
average per polygon in the native face order. Replay verifies the
digest, signed moments and original native field, without requiring
a second support build.
