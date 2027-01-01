# Authorization and execution of the shared-path diagnostic

1 January 2027, Berlin. This allocation supersedes only the local-only
restriction of [the registration](../PLAN.md) at 5399e1f96. Keep the
[coverage finding and stop rules](../README.md) at dd5231096.
One instrumented restart segment, 32³, no retry. No candidate or gate
changes. Prior cost 61,240 allocated core seconds.

* Newton pilot, separate clean serial source 2b2b74b8087cd685b87c49c2ffe336d149a3d725.
  Build and input checks at 12 CPUs, 32 GiB, six minutes maximum
  (1.2 core hours). One 48-CPU, 48 GiB job for the segment and its
  checks, two minutes maximum (1.6 core hours). Combined upper bound
  2.8 hours of allocated CPU. Estimates 2–4 minutes and 15–45 seconds
  respectively after launch. No separate jobs or automatic requeue.
* Require the recorded three step-130 file digests, restart binding,
  seed, motion, original printed history and catalogue checksum. Use
  a fresh restart folder and untouched originals. Assert step, a, size,
  damping, heat, force, careful flag, near variant and reconstructed
  initial field. Do not alter the previous unsaved Courant pace by
  inference. Use ordinary serial restart and the actual 1/6 boundary,
  then exit immediately after step 140. No sort, split, merger or
  change of domain. Check observer inputs against live centres, fits
  and state on every update. No advancing observers on failed attempts.
* The driver is the only solver. Introduce read-only observers before
  the first gas update and immediately after accepted field growth.
  Cache passive old fits. Use the same ordered geometry for all fits,
  a shared departure, Jacobian, seep and expansion for both passive
  vectors. Record the accepted sequence, ds, clock, shared input
  digests and registered contrasts in memory or compact text.
  Include an independent near duplicate against the driver, zero-slip
  interpolation, constant A plus mean at rest and initial equality.
  Reject any missed, nonfinite or fallback fit in this window. Require
  closure and the predeclared local roundoff rule on normalized fields.
* W and N identify the interpolation and readout in that order. Use
  Iw = NW − WW, In = NN − WN, Cw = WN − WW, Cn = NN − NW and
  X = In − Iw. Project onto the instantaneous NN direction at the
  driver peak. Record density divided by box mean, magnetic to thermal
  pressure ratio, old slip/h, limiter counts and stencil rows. The
  extrema of each norm can occur at different indices. Record the first
  resolved substep for each contrast. Use the measured initial curl
  contrast separately from accumulation during the segment.
* Before attributing results, compare the exact printed physical
  columns of step 140 with the 8168 row, excluding only wall time.
  On mismatch retain the data as a different measured path. Report
  the failed reference and uncertainty without claiming an explanation
  for 8168. Even agreement cannot validate unsaved historical substeps.
  No extrapolation to the pressure stop or z = 0.
