# Physical flux across the original transient triangles

On the registered periodic S20 paths the area, normal and velocity of the D–E face change while it exists. Even at one instant a flux evaluated at its centroid can differ from the average over its surface. This reference evaluates both on the polygons in the [original clipped-face certificate](README.md). It complements the measured [area exposure](AREA.md) and [integrated mass](MASS.md).

## Fields and face motion

In code units with magnetic permeability one, use the exact binary64 input words for density, pressure, adiabatic index, prescribed velocity $v$, vector-potential amplitude $a$ and mean field. For $u=x-vt$, let $s_i=\sin(2\pi u_i)$ and $c_i=\cos(2\pi u_i)$. Then

$$
\rho=\rho_0+\rho_x s_x+\rho_y c_y+\rho_z s_z,\qquad
 B_i=\overline B_i+2\pi a\,s_i(c_{i+1}-c_{i+2})
$$

with cyclic Cartesian indices. The normal points from the stationary site D towards E. Let $d=E-D$ and $S=w_E\cdot(E-x)$. Differentiating the bisector equation gives $S=|d|w_n(x)$. Define $L=v\cdot d-S$, $P_t=p+|B|^2/2$ and $e=p/(\gamma-1)+\rho|v|^2/2+|B|^2/2$. The eight flux components multiplied by $|d|$ are

$$
\rho L,\qquad \rho v L+P_t d-(B\cdot d)B,\qquad
 eL+P_t(v\cdot d)-(B\cdot d)(v\cdot B),\qquad L B.
$$

The induction expression uses the registered reference frame $V_{\rm ref}=v$. Multiplying the average of each expression by $A/|d|$ gives a rate in the oriented face ledger. Averaging $S$ gives the signed swept-volume rate with the same factor. [Physical flux specification](../../../docs/galaxy/MOVING_MHD_STAGE_SPEC.md#91-concrete-transient-face-fixture-inputs)

## Spatial enclosure at three times

Use the clipped triangle at one quarter, one half and three quarters of each actual contact. The cube is periodic, with edge length one. Enclose the triangle vertices, area, elapsed time and moving-site displacement using the original rational certificate. Tile the triangle into $n^2$ equal-area triangles for $n=8,12,16$ using positive barycentric weights. Bound each Cartesian coordinate by the hull of its tile vertices, and evaluate each flux over that tile. Sum signed intervals and pointwise absolute intervals separately. The absolute value of the signed surface average is a third observable. Compute the analytic centroid rate from the three vertices and intersect successive surface enclosures. These subdivisions give spatial enclosures; the time-integrated exchange requires independent quadrature over the event.

All arithmetic uses outward-rounded dyadic intervals. An 80-decimal-digit request uses 320 fractional binary bits. The same arithmetic accepts 160 or 320 decimal digits. Machin's identity bounds $2\pi$ using alternating rational arctangent series. Exact quarter-turn reduction and the first omitted Taylor term bound sine and cosine at a common anchor. The derivative and the explicit $|\delta|^2/2$ remainder then enclose each tile. The width of the physical time or position interval contributes to the final enclosure.

Run the import prerequisite and eleven independent controls, including a moving hydrodynamic face, transverse Maxwell stress and energy work, translated analytic curl, a sign-changing triangle with signed average $1/3$ and absolute average $1/2$, known trigonometric values at all three precisions, Gaussian polynomial moments and the triangle Jacobian. Then run the widest and shortest unshifted periodic triangles first. A successful calibration releases the other 52 independent paths. Each physical job requests one CPU, 4 GiB and 30 minutes. Retain every interval and compare the centroid and signed surface values for all nine channels against independent binary64 quadrature at the identical certified instants. The independent rule maps a tensor product of 8, 12 or 16 Gauss–Legendre nodes per direction onto the triangle with its Duffy Jacobian. On each snapshot require each measured rate to intersect its directed enclosure within 512 binary64 epsilons times the local area and the largest physical rate density (with a floor of one in the recorded code units). Reproducibility and the measured enclosure width will determine the scope of the result. The [full temporal and coupled gates](../../../docs/galaxy/MOVING_MHD_STAGE_SPEC.md#92-separate-event-coverage-exchange-and-reference-verdicts-e1e5) follow.

## Original polygon-area comparison

The first REANA run passed all eleven controls. Both physical calibrations produced their surface enclosures, then stopped during the independent area check. The certificate stores each area endpoint as an exact fraction. The reviewer attempted to parse that text as a decimal. The revised check parses the fraction directly and compares the binary64 cross-product area with the original 32-epsilon allowance. Its triangle control checks a fractional input, the exact inclusive boundary and the next binary64 value outside it. [Original calibration outputs](../../../tests/reference/m2_transient_surface_flux/dd0fe0433a/area-read-failure.json)

## Measured instantaneous flux

All 54 periodic paths passed. The three interior samples per path supplied 162 triangle geometries. For all nine channels, the largest gap between a Gaussian value and its interval enclosure was 0.00371 of the registered roundoff allowance. A separate REANA workflow repeated the Gaussian calculation from the retained inputs at orders 8, 12 and 16 and reproduced the full result. [Measurements and reduction receipt](../../../tests/reference/m2_transient_surface_flux/a78907b286/)

One original workflow encountered a database connection failure. Its replacement used the same checked inputs and returned identical surface and comparison files. The measurements cover instantaneous physical flux. Time-integrated exchange and the coupled evolution have separate validation gates. [Original and replacement records](../../../tests/reference/m2_transient_surface_flux/a78907b286/original-service-failure.json)
