# Additional predictability check

Registered separately after [the primary results](comparison.json)
at 4235b3c7c. The local fit has higher noise gain, yet it improves the
smooth transverse controls. Neither fact establishes that the saved
potential residual is noise. A common quadratic gives exactly zero
curl difference by construction. Check if the next complete order can
predict the samples it did not fit. No new input or gate.

On each of the same two stencils, with the same offsets and A/h,
leave out each row in turn. Use the other samples to predict all three
components there by unweighted total-degree two and three polynomials.
Do not select a scale or regularizer. Use all 10 or 20 terms with
an intercept and require full rank. Save maximum retained-system
condition number. Reject a missing prediction, nonfinite value, any
self-weight or failed degree reproduction (1e-10 at local scale).

For each degree use aggregate held-out squared error of the vector
predictions, divided by total components and square rooted. Repeat
with row weights proportional to the squared Frobenius norm of the
corresponding 3×3 block of hD. Compare the cubic RMS with the quadratic
RMS in both metrics. Give the theoretical RMS ratio for independent
equal-variance component noise from the row norms of the two error
operators. Also apply hD to the held-out predictions and report signed
projection onto the observed gap divided by its norm, and relative
vector error. The held-out predictions use different fits. These are
diagnostics of the saved samples, never proposed field operators.

Use the same periodic transverse pairs and frequencies from PLAN.md
to measure the cubic prediction error in the known N−W differences,
relative to their pooled RMS. Small error would demonstrate recovery
of the smooth contrast on that control. If held-out error improves
in both metrics on saved A and the predicted curl gap is closer to
the observed vector, this supports a smooth higher-order contribution.
Report inconsistent or weak evidence as such. A poor prediction cannot
distinguish noise from shorter-scale structure, gauge content or an
inadequate polynomial. Do not equate any result with physical truth.
