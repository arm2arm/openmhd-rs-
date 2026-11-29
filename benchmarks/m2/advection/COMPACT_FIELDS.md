# F02 · Compact magnetic-field transport

The spherical magnetic potential and three axial tubes travel with $\mathbf v=(1,1/2,-1/4)$ in a periodic unit cube. At $t=1$ the center has crossed one full period in $x$. The fields use ideal-MHD code units, zero imposed field and $A_0=10^{-3}$. The registered moving-mesh comparison stores $\mathbf A$ at the volume centroid and $\mathbf B$ as a cell average. [M2c fixture and physical gates](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies)

## Point values

Let $\mathbf d$ be the nearest periodic displacement from $(1/2,1/2,1/2)+\mathbf v t$. For the sphere set $R=1/5$, $\mathbf e=(1,2,3)/\sqrt{14}$ and $q=|\mathbf d|^2/R^2$. Its potential and interior curl are

$$
\mathbf A=A_0(1-q)_+^4\mathbf e,\qquad
\mathbf B=-\frac{8A_0}{R^2}(1-q)^3\,\mathbf d\times\mathbf e
\quad (q<1).
$$

Both fields vanish on and outside the sphere. For each axial tube, $\mathbf e$ is its Cartesian axis, $R=3/10$ and $\mathbf d_\perp=\mathbf d-(\mathbf d\cdot\mathbf e)\mathbf e$. With $r=|\mathbf d_\perp|$,

$$
\mathbf A=A_0(R-r)_+\mathbf e,\qquad
\mathbf B=-A_0\frac{\mathbf d_\perp}{r}\times\mathbf e\quad(0<r<R).
$$

The point curl is undefined on the tube axis and the circular surface. The output keeps the potential and labels these locations `axis` or `surface`, with `null` for the point curl. The integral over a cell crossing either set remains defined because the potential is continuous.

## Cell averages

For a cell of volume $V$ with outward normal $\mathbf n$, the reference uses

$$
\langle\mathbf B\rangle_V=\frac{1}{V}\int_{\partial V}\mathbf n\times\mathbf A\,dS.
$$

Each face is triangulated in the cell's original, unwrapped coordinate chart. The reference includes every periodic support image that can intersect a triangle. Inside the sphere it integrates the degree-eight polynomial exactly using barycentric moments. On crossing triangles, both scalar potentials are convex functions of squared distance. Jensen's inequality gives a lower bound and a secant gives an upper bound. A bounded fourth-order square-root expansion tightens intervals inside the tube away from its axis. The evaluator subdivides triangles until all three components meet the requested absolute width. Exhausting the per-cell budget raises an error.

The volume integral of $\mathbf B$ over the periodic cube is zero. The continuum box magnetic energy $\int |\mathbf B|^2/2\,dV$ is $\pi A_0^2R^2/2$ for each unit-length tube. For the sphere it is

$$
E_B=\frac{256\pi}{3}A_0^2R\int_0^1 u^4(1-u^2)^6\,du.
$$

This gives an independent normalization when comparing the evolved magnetic energy.

### Sampling a solver mesh

The mesh sampler integrates the same surface formula on each oriented face and applies its contribution with opposite signs to the two cells. It uses the stored periodic image to place the face in each owner's chart. Before reporting a field it checks face areas, the vector sum of the outward areas and the volume enclosed by the faces against the stored volume. [Mesh sampler](../../../reana/m2c_compact_mesh.py)

The batched evaluator uses a degree-eight triangle rule inside the sphere. At a tube axis or support edge it refines the triangles and accumulates bounds on the scalar surface integral. Each face uses the tighter of its two cells' volume-to-surface-area ratios to allocate an error budget. Each returned magnetic component must fit in an interval of width at most $10^{-7}$ in code units. The controls include an analytic quarter-disk flux, a triangle intersecting two periodic images, and the box mean on a translated irregular mesh. [Quadrature](../../../reana/m2c_compact_quadrature.py) · [Controls](../../../reana/test_m2c_compact_mesh.py)

## Running the reference

~~~sh
python3 -B -m benchmarks.m2.advection.compact_cell < cells.json > reference.json
~~~

Supply `schema` equal to `openmhd-f02-cells-v1`, `time` between zero and one, and `field` equal to `sphere`, `tube_x`, `tube_y` or `tube_z`. Each element of `cells` has a distinct string `id`, its three-coordinate `vertices`, and `outward_faces` indexed from zero. Supply rational strings for exact fixture coordinates or the original binary64 values for solver coordinates. All vertices of a cell must share a single unwrapped chart spanning at most one period in each direction.

`absolute_width` defaults to `1/10000000` for each magnetic component. `max_triangles_per_cell` defaults to 200,000 triangle evaluations. The output records the centroid potential, the masked point curl, exact volume and centroid, enclosing intervals for the cell-average field, and the actual triangle count. Interval endpoints are rational strings.

Physical F02 acceptance requires an evolved resolution ladder at $8^3$, $16^3$ and $32^3$ after F01 and the geometric conservation checks pass. The targets are smooth-field order at least 1.8, decreasing tube errors, extrema, magnetic energy, topology diagnostics and comoving drift at most $10^{-10}$.

## Measured reference checks

All 11 tests passed in separate REANA workflows. They include independent volume integrals, cells cut by the edge of the support, all three tube orientations, and explicit checks at the tube axis and edge. Eight additional workflows evaluated the sphere and the three tubes at the beginning and end of one crossing. Each used an interior cell and a cell outside the support. Their comoving centroid fields and cell-average intervals matched exactly between times 0 and 1. [Executed tests and workflow identities](../../../tests/reference/m2c_compact_fields/ded4e17440/index.json)

For those cells the widest magnetic component interval was $2.94\times10^{-39}$ for the sphere and below $5.00\times10^{-8}$ for every tube, against the requested absolute width of $10^{-7}$. The periodic box magnetic energies in code units were $2.15092\times10^{-7}$ for the sphere and $1.41372\times10^{-7}$ for each tube. These are analytic endpoint measurements. The moving-solver transport errors require a physical evolution. [Sixteen cell snapshots and exact bounds](../../../tests/reference/m2c_compact_fields/ded4e17440/endpoints.json)

The mesh sampler passed nine independent controls. Eight further REANA workflows compared it with the original rational reference on all 16 archived cell snapshots. The two methods' component intervals overlapped for every cell. [Workflow records and inputs](../../../tests/reference/m2c_compact_fields/3d5f3a2dd0/index.json)

At the final analytic time, eight workflows sampled each field on both a Cartesian and a jittered $8^3$ tessellation. The Cartesian mesh had 1,536 shared faces and the jittered mesh had 4,063. The widest magnetic component interval across all eight cases was $1.09\times10^{-8}$, below the requested $10^{-7}$. The volume-weighted box integral enclosed zero in every component. These measurements establish reference accuracy for the ensuing transport comparisons. [Per-mesh widths, flux bounds and face counts](../../../tests/reference/m2c_compact_fields/3d5f3a2dd0/measurements.json)
