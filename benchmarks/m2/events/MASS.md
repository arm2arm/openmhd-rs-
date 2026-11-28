# Mass transported through a transient Voronoi face

The [S20 exchange experiment](../../../docs/galaxy/MOVING_MHD_STAGE_SPEC.md#9-operational-limited-topologyexchange-controller) prescribes a nonuniform density translated through the actual 69-generator geometry. The mass flux through the D–E bisector depends on the changing face area, its local normal velocity and the density there. This reference covers the 54 periodic, physical-time cases in the [area study](AREA.md). Each case uses its original binary64 input and its exact presence certificate.

Let $d=E-D$, oriented from D to E, $n=d/|d|$, and $w_E$ denote E's physical velocity. D is stationary. Differentiating the equal squared distances at a point $x$ on the face gives $w_n(x)=(E-x)\cdot w_E/|d|$. Define $L(x)=v\cdot d-w_E\cdot(E-x)$. In the code units of the original input, the outward mass flux density is $\rho(x-vt)L(x)/|d|$. All components of the fluid velocity and density coefficients come from the literal input words.

The [event-area derivation](AREA.md#independent-enclosure) gives the instantaneous area as $F^2|d|/(8|\det G|\prod\alpha_i)$. Multiplying by the relative flux cancels $|d|$. In normalized coordinates $z=(s-m)/w$ on the contact, $F=F_{\min}(1-z^2)$. Both centroid and surface reference integrals use the positive physical factor $\Delta t\, w F_{\min}^2/(8|\det G|)$ and the same quartic weight $(1-z^2)^2$.

## Centroid, surface mean and cancellation

Each time bin encloses the actual affine cone coefficients, triangle vertices, physical centroid, time, density and $L$. Sine and cosine of the translated coordinates use rational quarter-turn reduction, a Machin bound for $2\pi$, directed rounding and a degree-13 Taylor remainder. For the triangle let $g=\rho L$. Its mean differs from its value at the centroid $c$ by at most

$$
\frac12\left(\max_{\rm face}|L|\,\|\nabla^2\rho\|+
          2\|w_E\|\,\|\nabla\rho\|\right)
       \frac{\sum_{j=1}^3\|v_j-c\|^2}{12}.
$$

The covariance trace is exact for a triangle at a fixed time. The first-order term integrates to zero. Since $L$ is affine, its range is enclosed using all three vertices. When the point flux has a common sign across the entire face, the surface mean of its absolute value equals the magnitude of the signed mean. When its sign can change, the code bounds the surface absolute mean using its independently enclosed pointwise range and the triangle inequality. A manufactured linear flux with vertex values $(-1,1,1)$ has mean $1/3$ and surface mean of its absolute value $1/2$.

The five reported mass transfers retain the signed centroid and surface quantities $I_{\rm cent},I_{\rm surface}$ and three nonnegative exposures. $J_{\rm cent}$ is the time integral of the absolute centroid-rule rate. $J_{\rm face}$ takes the absolute value after spatial integration, and $J_{\rm surf}$ takes it before spatial integration. A numerical solver reporting one net flux per face can be compared to $I_{\rm surface}$ and can separately audit its own centroid-rule discrepancy.

## Registered execution

Use 32, 128, 512 and at most 2,048 uniform time bins in $z$. Integrate the quartic weight exactly on each bin against interval bounds for the remaining factor. Intersect the independent enclosures and require strictly positive mass bounds with relative width at most 0.001 for both $J_{\rm cent}$ and $J_{\rm surf}$ after at least two levels. Bound the contribution of both outer root brackets by at most 0.0001 of the positive lower mass bounds. Keep all five signed and absolute intervals, the actual levels used and both original workflow identities.

Run an import-only preflight and seven separate mathematical controls. Calibrate the widest contact and the shortest contact separately before running the remaining 52 cases. Each case is allocated one CPU and 4 GiB. The remaining momentum, energy and induction components, full-domain face budgets and the candidate's actual stage exchanges are separate measurements.

## Measured mass transport

All 54 periodic paths gave strictly positive bounds on the absolute mass transported through the transient face. The largest relative enclosure width was 0.0981%, below the registered 0.1% limit. The two root brackets contributed at most 1.92 × 10⁻⁹⁰ of the lower mass bound. Thirty-six paths reached the requested precision at 128 time bins, six at 512, and twelve at 2,048. [Family measurements](../../../tests/reference/m2_transient_face_mass/790d0cab73/family.json).

| Perturbation depth | Absolute surface mass, unshifted xyz (code mass units) |
| --- | ---: |
| 2⁻⁹ | 2.64071 × 10⁻¹² |
| 2⁻¹⁶ | 1.42459 × 10⁻¹⁷ |
| 2⁻²⁸ | 1.32675 × 10⁻²⁶ |

![Absolute transported mass across all paths and signed mass per integrated area for six axis orders](../../../tests/reference/m2_transient_face_mass/790d0cab73/mass.png)

The line follows one fixed orientation as the face becomes smaller and shorter-lived. The band includes all shifts and axis orders. The velocity is fixed in the laboratory frame. Rotating the geometry reverses the signed D-to-E transport on 18 of the 54 paths, while the other 36 carry mass in the positive direction. The right panel shows the signed surface transport per unit integrated area.

The import, seven controls and 54 physical-time references ran in 62 distinct REANA workflows. A further workflow independently reassembled the three original archives and checked their identities and numerical intervals. Offline replay reproduced its output byte for byte. [Original inputs and outputs](../../../tests/reference/m2_transient_face_mass/790d0cab73/index.json) · [Independent reduction](../../../tests/reference/m2_transient_face_mass/790d0cab73/reduction.json).

This establishes the mass reference for the transient D–E face. Full E3 still needs the momentum, energy and induction components, the prescribed triangle and time quadrature refinements, and normalized exchanges over the whole domain. E1–E5 also require the candidate to resolve the face during physical updates and reproduce its exposure. [Physical exchange gates](../../../docs/galaxy/MOVING_MHD_STAGE_SPEC.md#9-operational-limited-topologyexchange-controller).

```sh
python3 benchmarks/m2/events/review_mass.py tests/reference/m2_transient_face_mass/790d0cab73 tests/reference/m2_transient_face_area tests/reference/m2_transient_face /tmp/mass-family.json
```
