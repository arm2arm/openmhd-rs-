# Pressure sensitivity of the accepted gas iterations

Retrospective analysis on 27 December 2026 UTC. The [coupled
histories](../RESULTS.md) used 32 Picard iterations at most.
The 64-layer run at 192 stopped attempting step 173. Its last
accepted step needed 32 iterations and the matched fine run
needed 15 at step 344. Use only accepted states in the six
final-group archives, including the 172 complete steps of the
stopped member. Do not retry the step or change the solver.

## What is differentiated

Write Bq for the periodic differences qᵢ₊₁ − qᵢ. A trial change
in the closing nodal velocities changes the widths by D Bδq/2.
With the gravitational loads held fixed, the next Picard update
changes by

    J δq = − M⁻¹ Bᵀ diag(w) B δq
    wᵢ = − (D²/2) ∂P*ᵢ/∂h₁.

M is the consistent periodic [linear-element inertia](../../PROTOCOL.md).
Differentiate the [two pressure terms](../../collision/PROTOCOL.md#force-and-heat)
at fixed mass, opening width, initial internal energy and D. Apply
the derivative on the accepted drift. Both slopes are nonpositive.
Use t = (h₁/h₀)^(1/3) to cancel the removable singularity in the
reversible pressure before differentiating. It is
I₀ (t+1) / [h₀ t² (t²+t+1)]. At equal width the negative
derivative is 5I₀/(9h₀²). The quadratic pressure and its first
derivative vanish at equality and during expansion.

Measure the largest magnitude eigenvalue of the pressure term
by solving the symmetric generalized eigenproblem for Bᵀ diag(w) B
and M. Also measure it with the reversible term alone at the
same recorded widths. The difference of the two eigenvalues
does not equal the eigenvalue of the omitted term in general.
Keep the periodic corner and both adjoining masses in each row.

## Interpretation and checks

This measures local sensitivity of the pressure part of the
iteration. It omits the derivatives of all gravitational loads
and the response of the particle coordinates. The value at an
accepted state cannot reconstruct or determine convergence of
the rejected update. No threshold, new simulation or release
decision is part of this reduction.

Check the six native digests and their recorded statuses. Preserve
each clock and require the exact termination, including the absence
of a complete step 173 for the stopped member. Use the complete
endpoint inventory from the balance replay. Record the spectrum,
iteration count, final velocity change and scale factor at every
accepted step. Compare both clocks at the last common accepted
boundary for each N, by matching j with 2j. Use no extrapolation
across a missing state. Run every Slope and Spectrum method
separately on REANA with one CPU and thread, including BLAS and
OpenMP, and 1 GiB. Stage the respective utility and test file
flat. Keep receipts and all failures.

The spectrum calculation uses bisection on the positive definiteness
of λM − Bᵀ diag(w) B. With H the largest diagonal ratio, use the
initial interval [H,4H]. The lower bound follows from unit coordinate
vectors. For the upper bound use M ≥ diag(M)/2 and
Bᵀ diag(w) B ≤ 2 diag(Bᵀ diag(w) B) as quadratic forms.
Use cyclic LDLᵀ with a final border row to account for the seam.
The numerical interval is a floating-point estimate. Its endpoints
are not certified interval arithmetic.

~~~sh
python3 -B test_slope.py Slope.test_NAME -v
python3 -B test_spectrum.py Spectrum.test_NAME -v
python3 -B pressure_modes.py
~~~
