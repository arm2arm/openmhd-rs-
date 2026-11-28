# Oblique Alfvén wave reference

The [C02 specification](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies) prescribes a circularly polarized travelling wave and a standing wave in a periodic unit cube. This reference supplies point values at the moving cell centroid and volume averages over the cell's actual polyhedron. Both quantities matter on an irregular mesh.

## Fields and conserved quantities

Use code units with $\mu_0=1$, $\rho=1$, $p=0.1$ and $\gamma=5/3$. Let $\boldsymbol k=(1,2,3)$, $\boldsymbol n=\boldsymbol k/\sqrt{14}$, $\boldsymbol e_1=(2,-1,0)/\sqrt5$ and $\boldsymbol e_2=\boldsymbol n\times\boldsymbol e_1$. The transverse amplitude is $a=0.1$, and the parallel velocity $u$ is zero for the travelling wave and one for the standing wave. The common endpoint is $T=1/\sqrt{14}$.

$$
\theta=2\pi[\boldsymbol k\cdot\boldsymbol x+\sqrt{14}(1-u)t],\qquad
\boldsymbol b=a(\boldsymbol e_1\sin\theta+\boldsymbol e_2\cos\theta).
$$

$$
\boldsymbol B=\boldsymbol n+\boldsymbol b,\qquad
\boldsymbol v=u\boldsymbol n+\boldsymbol b,\qquad
\boldsymbol A=\boldsymbol b/(2\pi\sqrt{14}),\qquad\phi=0.
$$

In this periodic gauge $\nabla\times\boldsymbol A=\boldsymbol b$. With initial phase zero, the travelling wave rotates from $\boldsymbol e_2$ to $\boldsymbol e_1$ at the origin in a quarter period. The standing wave is stationary at every fixed physical point. A moving cell can still change its average. The total energy density throughout both solutions is

$$
E=\frac{p}{\gamma-1}+\frac{u^2+1}{2}+a^2.
$$

The conserved cell entries are $V(1,\langle\boldsymbol v\rangle,E)$. Thermodynamic pressure remains 0.1. The pressure recovered from cell-averaged velocity and magnetic field includes unresolved fluctuations and is reported separately. The evolved potential is sampled at the geometric centroid in this reference gauge. The volume-averaged potential has its own diagnostic field.

## Fourier integral over a polyhedron

Supply the vertices in a common unwrapped chart and the outward oriented face cycles of a convex cell. The code checks each face is a supporting plane, validates its convex traversal, and pairs every directed edge before integrating. It joins each face triangle to an interior point. Exact signed determinants give the tetrahedron volumes.

For one tetrahedron write $\theta=\sum_{j=0}^3\lambda_j z_j$ in barycentric coordinates after subtracting a common, integer number of turns. On that simplex the mean of the exponential is

$$
\left\langle e^{i\theta}\right\rangle
=\sum_{m=0}^{\infty}\frac{6\,i^m}{(m+3)!}\,h_m(z_0,z_1,z_2,z_3),
$$

where $h_m$ is the complete homogeneous polynomial of degree $m$. This follows by expanding the power and integrating each barycentric monomial. Coincident vertex phases are allowed. For $R=\max_j|z_j|$ the real-axis exponential remainder after degree $m$ is at most $R^{m+1}/(m+1)!$. The code combines this bound with a rational Machin interval for $2\pi$ and rounds each result outward to 128 binary fractional bits. Formation of the physical state vectors from the sine and cosine midpoints uses binary64. A second clock evaluation distinguishes the nominal fraction of the ideal period from the physical time actually represented by the binary64 endpoint.

## Registered reference checks

Run a source-hashed import preflight and each of the ten direct test methods independently on REANA. They cover the analytic simplex integral with coincident phases, separable sinc factors, a skew tetrahedron, periodic chart shifts, closure and orientation errors, pressure from cell averages, phase at a measured time, separation of point and mean samples, the sign of the curl and all eight conservative ideal-MHD residuals. The sign-reversed time derivative must fail the travelling-wave residual check. The central derivative uses a five-point stencil. Its absolute residual limit is $2\times10^{-8}$, and the deliberately reversed residual must exceed 0.1.

After the controls pass, export each solution in its own workflow for an asymmetric cell crossing the periodic seam and a skew tetrahedron. Retain the represented physical time, the symbolic fraction, exact vertices, volume, both harmonic enclosures, centroid potential, volume-mean field, five conserved quantities and pressure diagnostic at $0,T/4,T/2,T$. Require each sine and cosine enclosure to have width at most $2^{-90}$. Each job requests one CPU, 2 GiB and 15 minutes. This benchmark evaluates prescribed analytic states. C02 solver evolution still requires the registered kinematic field tests, coupled uniform state and face-exchange tests, and the full resolution/motion families.

## Measured analytic references

The import preflight, ten individual controls and both analytic exports passed on REANA at revision `a79e223`. In a quarter period, the travelling wave changed the volume-mean field by 0.11855 on the seam-crossing box and 0.11180 on the skew tetrahedron. The standing wave retained the same field at all four sampled times on each fixed cell. All values below use the unit system above. [Travelling-wave samples](../../../tests/reference/m2c_oblique_wave/a79e223d68/travelling.json) · [Standing-wave samples](../../../tests/reference/m2c_oblique_wave/a79e223d68/standing.json).

| Cell | Volume | Initial magnitude of the difference between centroid and volume-mean B | Initial pressure recovered from cell averages |
| --- | ---: | ---: | ---: |
| Seam-crossing box | 15/16384 | 0.01617 | 0.10198 |
| Skew tetrahedron | 31/32768 | 0.02095 | 0.10250 |

The thermodynamic pressure is 0.1 throughout both waves. The recovered pressures include the subcell velocity and magnetic variance in the exact total energy. Across both clocks, both cells and both waves, the widest sine or cosine enclosure was 1.45 × 10⁻²⁹ or less. The retained outputs include all four physical times and their ideal-period counterparts. [Original workflow records](../../../tests/reference/m2c_oblique_wave/a79e223d68/index.json) · [Raw logs and artifacts](../../../tests/reference/m2c_oblique_wave/a79e223d68/evidence.tar.gz).

The first local assembly stopped at the import-only checkpoint after the ten controls finished. Separate checkpoint directories allowed assembly to resume from the original workflow results. The two wave exports then each ran once. To reproduce the table from the retained artifacts, run

```sh
python3 -B benchmarks/m2/alfven/review_reference.py tests/reference/m2c_oblique_wave/a79e223d68
```
