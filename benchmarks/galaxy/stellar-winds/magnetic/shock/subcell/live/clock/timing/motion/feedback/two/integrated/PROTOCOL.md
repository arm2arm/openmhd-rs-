# Does the increased instantaneous discrepancy persist in the physical transfer?

Freeze [the two-spacing decision](../README.md) at e55d3b344.
Require all prior controls, all twelve paired decisions and the same
failed historical comparisons. This is a read-only measurement on the
existing gas-only histories. No solver change, new acceptance rule,
threshold adjustment or magnetic run is included.

Use N = 96, Courant 0.30 and the [identical original clock and setup](../PROTOCOL.md).
Run a translating and rotating patch test, a moving slab geometry
test and observation-on versus observation-off restart controls for
native, Area, Margin, Area split and Margin split on quiet tile 11.
Require all seven controls before the fifteen independent observers
on quiet seeds 104729, 130363 and 155921 in those five modes. Check
every historical record from START through ok, including the final
restart, after removing added diagnostics. Stop escalation on failure.
Submit each ready group concurrently on REANA with one workflow
per case, four CPUs and 4 GiB each, four Rayon workers and one thread
each for BLAS, OpenMP and Rust tests.

## Measurement

Follow the same original 128 central labels through the first
accepted gas step with s t/h ≥ 2. Compare their boundary faces and
their internal faces separately, counting each shared face once.
For each step take the union of faces present at either endpoint
or sampled in between, and zero transfer where absent. Verify one
image per pair. Retain all four existing windows by opening s t/h
([0, .30), [.30, .55), [.55, .65), [.30, .65)) and the full interval.
Different methods have different steps and polygons.

* Form the actual increment from both accepted flux rows times
  half a gas step and the closing donor correction. Check the
  opposite orientation including the donor. Report error before
  and after donor transport. Also retain the old sum of absolute
  endpoint discrepancies for a direct check on the comparison.
* Rebuild periodic cells independently of the candidate's moving
  face routine at absolute times along each actual straight site
  path. Use the full native cell clipper and the analytic shock
  speed, states and areas cut on those polygons. Integrate the
  normal velocity from the moving bisector on each patch. Use
  two-point Gauss on 16 and 64 equal time panels, without a fitted
  crossing, endpoint contrast or background flux. Check reversal.
  Report both and the summed absolute difference between rules.
  This difference is a sensitivity check, not an error bound.
* Break the signed error into accepted rows minus the exact
  endpoint trapezoid, that trapezoid minus the fine reference,
  and donor transport. Show signed mass and sums of absolute
  mass, Euclidean momentum and absolute total energy errors in
  units of 128 h³ with unit upstream speed and density. Distinguish
  upstream, downstream and mixed exposure over the step.
* Scatter shared transfers to each central label. Independently
  compare the actual change of its conserved contents with the
  **exact** change from endpoint volume cuts. Report that error
  and the error of each reference integral against those same
  endpoint changes. Check signed balance of the group against
  its external boundary, individual gas ledgers and reversals
  to 10⁻¹⁰ in their existing units. Retain positivity, zero retries,
  global drift and all increases, including reference sensitivities.

Compare split with native and its own unsplit tracker separately per
tile. Do not equate signed cancellation with an accurate face, an
improved final state with a smaller step error, or this gas test with
a magnetic resolution ladder. No longer run follows from this test.
