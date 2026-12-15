# Independent B01 potential and cleaning update

Register on 15 December 2026 UTC before any results. Use the same
six periodic 8³ trajectories through W40 and the original five gas
integrals per cell at the old and predicted stages. Use the original
Heun clock, site velocities, accepted periodic geometry, signed
parent, catalogue, γ = 5/3, code units, unit permeability and
binary64. Preserve the previous [component checks](SCREEN.md).
The physical evolution, convergence and full-period requirements
are unchanged.

## Information available to the calculation

At each interval supply the old cell potential A and cleaning scalar
φ. Reconstruct the old magnetic field and the predicted A, φ and B.
Use those reconstructed predictor values with the five predicted gas
integrals in the second evaluation. Compare with the native predictor
and accepted endpoints. Restart this independent calculation from the
recorded old state on the next interval. Errors across many intervals
are outside this experiment.

The rate files may identify a signed trajectory by their hashes.
No recorded stage derivative, face flux, auxiliary-velocity sample,
defect or screened increment may enter the calculation. Check the
ordered gas means and advance the wrapped auxiliary-grid origin and
windings from the original W39 checkpoint. Confirm the W40 endpoint.
Reject missing owners, faces, clocks, traces or checkpoint links.

## Equations and bounds

* Use the [advective reconstruction](ADVECTIVE.md) for the auxiliary
  velocity, Jacobian, reference velocity and gradient of φ. Add the
  [limited donor](DONOR.md) and [physical electromotive force](FLUX.md).
  Evaluate the cleaning source with the independent [SVD fit](PLAN.md).
* Reconstruct B = C A + B₀ with the quadratic face integral.
  Use the independent [geometric derivative](MOVING_CURL.md) G and
  moving-face induction rate q. For each stage form d = q − G − C r,
  where r is the reconstructed raw potential rate.
* Assemble the full component-major 1,536 × 1,536 curl matrix, the
  weighted Gram matrix M = Cᵀ V C, and D = diag(M). Require positive
  finite D. Use a dense direct solve for (M + D) z = h Cᵀ V d. Use
  h = Δt at the first stage and h = Δt/2 at the second. Require zero
  z if the right-hand side norm is at most 1e−30. Otherwise verify
  the true relative residual against 2e−11 using independent actions
  of C and its weighted adjoint. Keep the solver's original 1e−11
  stopping rule unchanged.
* Form A* = A₀ + Δt r₀ + z₀ and
  A₁ = A₀ + (Δt/2)(r₀ + r*) + z₀/2 + z*. Use Heun on φ.
  Compare maximum absolute component errors to 2e−13 for A and
  φ and 2e−12 for B. Require all values finite and every gas
  density and pressure positive. Count the intervals in which
  omitting the correction or using a full second increment instead
  of a half increment is distinguishable at the A threshold.
  Report insensitive intervals separately.

Run analytic and fault controls before one pair of stages for every
trajectory. Run the six complete histories only after all first pairs
pass. Reserve one CPU and 4 GiB per independent Python job on nnewl2,
with BLAS limited to one thread. Keep failed results and stop at
the first discrepancy in each history. Do not extend coverage beyond
W40 from this test.
