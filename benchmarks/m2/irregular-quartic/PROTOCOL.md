# Can one local shared trace reproduce quartic polygon averages?

Registered before measurement on 2026-12-20. The purpose is to test
geometric feasibility. Use the original periodic seed-1 Voronoi unit
cubes at 8³ and, conditionally, 16³ from the [localized cubic
comparison](../../../docs/galaxy/M2C_SHARED_FACE_VALIDATION.md#cubic-metric-reconstruction-comparison).
Use binary64. No target field, magnetic response, EOS or motion enters
the weights. The original profiles and physical gates remain unchanged.

## Geometry and basis

Rebuild the archived periodic polygon fans from the exact generator words.
Check the full native input and third-moment digests against the original
packets. Extract the actual [2.5-width cubic support](../../../crates/moving-mesh/src/three_d/operator_mesh/metric.rs)
and gradient, intercept and higher coefficient rows with the unchanged
Rust fit. Apply the full sample-minus-first convention and restore the
intercept. Integrate both owner polynomials on the stored polygon using
its covariance and third moments. Half of each trace gives the original
scalar shared row $a$, applied identically to each potential component.

Form the union of both supports by **owner and periodic image**. Translate
the right support by the face image into the left chart. In this common
chart use $u=(c-f)/h_f$ for volume centroid $c$, face centroid $f$ and
$h_f=(V_l^{1/3}+V_r^{1/3})/2$. Let $X$ contain the 35 unweighted
monomials through total degree four at these samples. Order by degree
then lexicographic nondecreasing products of axes x, y, z. Use all
1, 3, 6, 10 and 15 terms of degrees zero through four respectively,
without Taylor factorials. These are local lifted polynomial checks.

Average each homogeneous quartic over the face fan. A triangle from the
face centroid to two successive vertices has mean equal to one third
of its opposite edge average, by radial integration. Use the five-node
closed Newton–Cotes weights $(7,32,12,32,7)/90$ on that edge. Independently
check **every** degree through four by a 3×3 Gauss rule in the Duffy
triangle coordinates. The degree-four integrand times the Jacobian has
degree at most five in each coordinate.

## One correction with no field input

Choose $\delta$ with smallest Euclidean norm subject to

$$
X_{\le3}^T\delta=0,\qquad
X_4^T\delta=m_4-X_4^Ta.
$$

Use column-normalized, column-pivoted Householder QR and a triangular
solve for this minimum-norm correction. Set $w=a+\delta$. The support
and the face stay fixed. A single shared potential $w^T A$ gives a single
oriented Stokes exchange with opposite signs in the two incident cells.
This is a geometry-only audit of a new row. It does not evaluate a
physical field or change the accepted method.

## Rejection and stop

Freeze these checks before opening the 8³ result. Require every face,
including periodic seams. Apply the identical test to 16³ only after
the full 8³ report passes.

* Require finite data, a valid native cubic fit, more than 35 distinct
  lifted samples, positive column norms and rank 35. Follow the
  [periodic fit thresholds](../../../docs/galaxy/MESH_3D_SPEC.md#51-conditioned-linear-and-quadratic-fits)
  with the smallest absolute QR pivot at least $10^{-10}$ of the largest
  and $\kappa_1(R)\le10^8$. Require rank 35 also by SVD at relative cutoff
  $10^{-10}$. No stencil expansion, truncation or lower-order fallback.
* Check the original 20 moments and all 35 corrected moments against the
  Duffy reference to $10^{-10}$ absolute in dimensionless coordinates.
  Require the two quartic quadratures and measured preservation of the
  original 20 moments to agree within $10^{-12}$.
* Reverse ownership and translate all periodic keys, then use an SVD
  minimum-norm solution with the independent quartic integral. Require
  the two rows to agree in L1 within $10^{-12}\max(1,\|w\|_1)$ and
  $|\sum w-1|\le10^{-12}$. Check cancellation of the paired area-normal
  exchange with the reversed trace to the same scaled tolerance.
* Record absolute coefficient amplification, its increase versus the
  cubic row and the correction norm. Bound the binary64 dot-product
  error for unit inputs by $\gamma_m\|w\|_1\le10^{-12}$, where $m$ is
  the sample count, $\gamma_m=mu/(1-mu)$ and $u=2^{-53}$. This only
  measures application roundoff. Noise amplification and behavior under
  motion still need independent checks.

Stop on any failed gate. Use one single-threaded Slurm job per geometry.
No 32³ extension, evolution, support adjustment or threshold tuning.
