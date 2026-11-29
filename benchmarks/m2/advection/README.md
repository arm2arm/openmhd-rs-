# F01 · One-box magnetic transport

A constant physical velocity **v** = (1, 1/2, −1/4) transports a periodic magnetic field through the unit cube in ideal-MHD code units. At time 1 its x displacement is a full period. The y and z displacements leave a measurable phase shift. This benchmark supplies the analytic comparison for fixed, comoving and prescribed deforming Voronoi cells.

For cyclic $(i,j,k)$ set $y=x-vt$, $s_i=\sin(2\pi y_i)$ and $c_i=\cos(2\pi y_i)$. The reduced vector potential and magnetic field are

$$
a_i=s_j s_k+t[(v-V_{\rm ref})\times B_0]_i,\qquad
B_i=B_{0,i}+2\pi s_i(c_j-c_k).
$$

The uniform gauge offset is $K=tV_{\rm ref}\times B_0$. The default reference velocity equals the flow. The two background fields are zero and $(0.3,-0.2,0.4)$ using the binary64 values supplied to the solver. The comparison uses **point $a$ at the volume centroid** and **volume-averaged $B$** for the shared-face curl. The field at the centroid and the volume average of $a$ are available as diagnostics.

Each endpoint is evaluated on its actual unwrapped polyhedron. The integrator resolves the six modes $e_i\pm e_j$ on tetrahedra spanning its outward face cycles, with exact rational volumes and outward-rounded Fourier intervals. The endpoint input accepts rational strings or the solver's binary64 JSON numbers. Running the following command from the repository root reads cells keyed by persistent ID and emits the two types of targets.

~~~sh
python3 -B -m benchmarks.m2.advection.one_box < cells.json > reference.json
~~~

The input schema is **openmhd-f01-cells-v1**. Supply time in $[0,1]$, mean named **zero** or **imposed**, and a list named **cells**. Each cell has its string **id**, a list of three-component **vertices**, and **outward_faces** indexing those vertices from zero. An optional three-component **frame** sets $V_{\rm ref}$. Vertex coordinates within each cell must share one periodic chart, including cells that cross a seam. Cell-average interval endpoints in the output are exact rational strings.

The Rust driver evolves this initial condition through one box crossing and saves potential at the centroids, cell-average magnetic fields and the three dimensional divergence measurements. [Evolution and validation protocol](EVOLUTION.md).

## Measured reference accuracy

Eleven reference tests passed on REANA. Six endpoint workflows covered the fixed, comoving and deforming meshes with both imposed fields. Across 48 cell snapshots, an independent quadrature agreed with the magnetic and potential components to a maximum absolute difference of $5.33\times10^{-15}$. The maximum interval width was $1.68\times10^{-28}$ and the comoving reference drift was zero. Substituting a centroid sample for a cell average changed one magnetic component by as much as 0.448. [Independent measurements](../../../tests/reference/m2c_one_box_transport/4eda701ef5/integral-comparison.json)

One original mean-preservation workflow had a REANA service failure. Its original workspace identity and logs are retained alongside the passing replacement on the same released inputs. These results establish the analytic targets. The moving-solver transport ladder has a separate physical acceptance gate. [Workflow records and raw reference archive](../../../tests/reference/m2c_one_box_transport/4eda701ef5/index.json)

The faster Fourier sampler used by the evolution driver also ran on all 48 snapshots. Across six separate workflows, its magnetic components lay at most $3.11\times10^{-15}$ outside the rigorous interval bounds. Its largest centroid-potential difference was $8.05\times10^{-16}$. [Per-snapshot sampler comparisons](../../../tests/reference/m2c_one_box_transport/4eda701ef5/fast-sampler-comparison.json)

The calibration has two independently defined local Voronoi cells in each of three motions at times 0, 1/4, 1/2 and 1. One rectangular cell has unequal sides and a separable sinc reference. A second cell has a diagonal neighbour cutting off a tetrahedral corner. Its volume and centroid follow by subtracting that tetrahedron from the cube. During deformation the rectangular cell changes height and the cut face moves relative to its six axial neighbours. Each local cell has its own generating sites.

The [F01 acceptance criteria](../../../docs/galaxy/MESH_3D_SPEC.md) require the evolved 8³, 16³ and 32³ fields, errors on the irregular meshes, rigid comoving drift, mean-field drift and dimensional divergence measurements. The analytic endpoint evaluator supplies reference values for those comparisons.

For the six calibration cases, the independent comparison integrates the rectangular field with its separable sinc factors. On the clipped cell it subtracts the field in the missing tetrahedron, using a six-node Gauss–Legendre rule along each collapsed coordinate. The comparison requires all 48 snapshots, exact volumes and centroids, an absolute difference below $3\times10^{-13}$ in each magnetic and potential component, and interval widths at most $10^{-25}$. It also checks zero rigid comoving drift and measures the effect of replacing a cell average with a centroid sample. [Independent comparison](review_reference.py).

F02 uses compact fields with a finite support boundary and a singular tube axis. [Compact sphere and tube references](COMPACT_FIELDS.md).
