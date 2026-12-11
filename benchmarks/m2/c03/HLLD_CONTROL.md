# Full HLLD weight on compact faces

## Short integration check for issue #105

This is a new opt-in face profile, independent of the frozen C03 verdict.
The [solver review](../../../docs/SOLVER_REVIEW.md) describes the earlier
64³ experiment. Retain the C03 cell averages, projected initialization,
limited fallback traces, common normal B, signal-weighted face completion,
upwind and HLL fallback branches, mesh-scaled curl correction and total-energy
closure. Set only the pressure blend's HLLD weight to one. The example uses
`--projected-initial-v1 --hlld-weight-one-v1` for evolution or segment/restart
of the blast and vortex. It assigns distinct schema and restart identifiers.

Keep the [original blast and vortex fixtures](RESULTS.md), binary64, periodic
unit box, gamma 5/3. At 8³ run the fixed and rigid-rest cases to 1/4096 in
two steps capped at 1/8192. Use a single thread. Require a positive predictor
and corrector, correct final clock and 512 cells. Report the largest absolute
change in each conserved box integral from the first stage, maximum solve
residual, minimum density and pressure, and endpoint volume RMS of all
[three independent divergence operators](../../../docs/SOLVER_REVIEW.md).
Record differences from the pressure-blend baseline without an accuracy gate.

* Compare all scientific output following the schema token to a separate
  control build at `560e6189` with the single expression
  `ratios[l].min(ratios[r]).powi(3)` replaced by `1.0` in the coupled stage.
  Compare baseline output including the schema byte for byte with the
  unmodified build at that revision. Run one REANA workflow per case with
  one CPU and 2 GiB after the release build and restart regression.
* For the full-weight fixed vortex, interrupt after step one, reject a
  pressure-blended resume, then resume with the matching selector. Require
  the combined stage and endpoint records to reproduce the uninterrupted run.
* Check the code with workspace formatting, strict Clippy and the extended
  exact-restart test. Do not infer the long 64³ result, accuracy, convergence
  or general positivity from these two-step controls.

```sh
cargo build --release --locked -p mhd-vector-pot --example m2c-c03-initial
target/release/examples/m2c-c03-initial --projected-initial-v1 --hlld-weight-one-v1 \
    evolve periodic-orszag-tang-v1 8 1 fixed 0.000244140625 2
```
