# Projection experiment (#555, #552)

Frozen before new measurements on 30 December 2026. Incorporate the
[#553 protocol at 78750b0f8](https://github.com/arm2arm/openmhd-rs-/blob/78750b0f8/benchmarks/m2/shared-solve/profile/PLAN.md)
in full. No new allocation. Preserve all earlier failures, including the
launcher and AVX2 checkpoint comparison. Neither #509 nor #510 supplies
the slowest rank's breakdown. Leave the existing solver selected.

## Before timing

* On 1, 2, uneven 3 and more ranks than planes, compare distributed
  products to the original block order, bit for bit in both precisions.
  Include independent, interleaved and all-dependent rows, empty lists,
  repeated products and asymmetric stencils. Check rebuilt subscriptions
  after a stencil change, changed assignment, retry and restart.
* Check the owner interface with reuse disabled, empty and populated.
  Match both increments, iterations, RHS norm and recomputed residual by
  bits. Reject incompatible ranges, history lengths, tags and invalid
  input on every rank before publication. Keep the 1e-11 full-precision
  target, the same residual normalization and double fallback.
* Repeat the registered periodic 16³ C02 first interval on 1, 2 and
  uneven 3 ranks. Require #553 science, checkpoint, divergence, positivity,
  GCL, energy and layout gates, with separate no-reuse and rank-changing
  restart comparisons. Compare residual histories at every refresh.
  Retain failures. Do not infer full-period, gauge or collapse acceptance.

## Conditional experiments

Use the #553 profile of the unmodified schedule first. Attribute costs
to the rank with the longest MACRO, including setup, packing, posting,
completion, partial column returns, scalar products, FFT transposes,
true-residual work and correction gathers. Divide calls, directed bytes
and exclusive time by the matching iteration count. Keep initialization
and output separate. Rank-zero totals cannot select an experiment.

Only if the trace implicates input halo waits, compare a split schedule
without overlap against the same split during exchange. Preserve all
coefficient, transpose, block and reduction orders. Verify MPI progress
on its initializing thread and report the exposed tail after independent
work, without adding concurrent times. Also compare to the original
unsplit control. If reductions dominate, reassess dependencies before
changing synchronization. Keep owner-only corrections and workspace a
separate comparison with #557, without overlap.

Use the frozen warm-up and BA/AB/BA pairs for 64³ and 128³ at 192 and
384 physical cores with profiling off. Record all launches, signed
differences, ratios, median and range, maximum-rank MACRO, launcher
wall, per-rank and worst-node memory and four-node regressions.
Require three positive savings with median above both the control range
and absolute median profiling overhead for each duration. No promotion
without resolved end-to-end gain and unchanged accuracy. Keep negative
and inconclusive results visible.
