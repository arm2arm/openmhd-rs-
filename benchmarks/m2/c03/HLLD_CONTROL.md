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

## Outcome

At `90a45ad6` all four full-weight outputs matched the one-expression
control after the schema token. All four baseline runs matched the earlier
unmodified implementation byte for byte. The interrupted vortex resumed
exactly with its own profile and refused the pressure-blend profile.
All four full-weight endpoints differed from their respective baselines.
The commit passed the extended face-reconstruction and restart test.
[Build identifiers, 17 REANA receipts and original outputs](../../../tests/reference/m2_hlld_control/provenance.json) ·
[Measurements for both methods](../../../tests/reference/m2_hlld_control/verdict.json)

| Full HLLD weight, 8³ | Min density | Min pressure | Max projection residual | Cell LS / mean face / limited face divergence RMS |
| --- | ---: | ---: | ---: | --- |
| Vortex, fixed | 0.22098 | 0.13337 | 4.53e−15 | 3.04e−4 / 3.04e−4 / 4.93e−4 |
| Vortex, rigid-rest | 0.22097 | 0.13334 | 9.08e−15 | 3.06e−4 / 3.06e−4 / 4.97e−4 |
| Blast, fixed | 0.99185 | 0.94586 | 2.00e−14 | 5.86e−3 / 5.86e−3 / 7.02e−3 |
| Blast, rigid-rest | 0.99171 | 0.94507 | 2.00e−14 | 5.86e−3 / 5.86e−3 / 7.01e−3 |

The largest absolute change in any box integral between the first
predictor and the recorded stages was 5.69e−14 in code units. Divergence
has units of B per unit length. The 64³ reference comparison and the
normalized C03 divergence threshold do not apply to these short controls.
The archived old and literal runs used separate builds at `560e6189`.
Recompute with `python3 benchmarks/m2/c03/check_hlld.py`.
