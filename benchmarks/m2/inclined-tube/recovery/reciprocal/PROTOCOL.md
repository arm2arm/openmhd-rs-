# Which part of the incoming state changes the Figure 15 response?

Registered 30 December 2026 UTC on top of `78563d351` for issue #9.
Keep the [previous protocol and amendment](../same-state/PROTOCOL.md)
including the earlier raw-field failure, limits, sampled initial potential,
fixed periodic mesh, f64 arithmetic, material traces, discrete curl,
gas, exchange and divergence tests, normalizations and time intervals.
Use the same two immutable pair files. Regenerate each frame exactly.
No new full histories, accepted limit changes or production choices.

## Design

Let D mean Drift and L mean Local. Use the first letter for the
incoming magnetic state and the second for the magnetic predictor
rule applied to that state. All four combinations use the coupled
Drift material predictor. For each combination use one predictor
for all three face treatments (Drift, Local, Jump) and recompute
each treatment's own magnetic rates at both stages. Use the second
letter's raw corrector curl as the common raw field for frozen
two-pass solves, exactly as for [LL](../same-state/README.md).

* Reuse the archived LL measurements at both times.
* Run DD on N = 16 and 32 at 0 and 1/16. On each compare Drift's
  native predictor, fluxes, targets, accepted potential and field
  directly with the coupled update. Check the first two Drift flux
  hashes and target, raw and accepted field moments against the
  archived stages. At 0 all opening fluxes must match LL.
* At 1/16 also run DL and LD on both grids. Require the opening
  fluxes to agree at fixed incoming state for every face rule.
  At 0 the two entering states are identical so DL and LD would
  duplicate LL and DD. Use field hashes from the archives at all
  times. The gas and auxiliary grid reconstruction are shared.

## Measurements and interpretation

Reuse the [same-state](../same-state/PROTOCOL.md) signed rates for
energy, absolute axial field and translation, plus the same target
compatibility, spectral, gas and final divergence diagnostics.
In parallel measure each native raw curl before screening and the
native final field. Split native changes into raw change and the
two-pass correction. Check consistency with the common-raw comparison
and record the residual influence of the raw input on the final
metrics. Neither split attributes a separate physical mechanism to
a projection computed after the flux.

For each face rule compare the fine minus coarse rates in DD and LL.
At the endpoint split DD − LL exactly into

* incoming state effect, [(DD − LD) + (DL − LL)] / 2,
* predictor effect, [(DD − DL) + (LD − LL)] / 2.

Also record the interaction DD − DL − LD + LL and the two conditional
differences for each effect. Report any sign reversal and retain all
treatments. A large incoming effect would motivate examining earlier
trajectory changes. A large predictor effect would motivate testing
stage consistency. These are one-interval responses. No inference of
accumulated convergence or agreement with the published points.

## Execution

Run formatting, strict targeted Clippy and the prior MUSL test build.
On REANA require independent controls for identity of material and
both magnetic rules, crossing, damaged frames, altered exchange,
spectral modes, changed weights, prior reader checks, signed effects,
archive identity and native corrections. Use one CPU and 3 GiB per
control. Once verified submit all eight paired probes concurrently,
one workflow per grid, time and distinct state/predictor pair, with
four CPUs, four Rayon threads and 16 GiB. One independent comparison
uses one CPU and 3 GiB. Ancillary libraries and test harness use one
thread. Apply a 600 s timeout per command. Preserve failures and
receipts.
