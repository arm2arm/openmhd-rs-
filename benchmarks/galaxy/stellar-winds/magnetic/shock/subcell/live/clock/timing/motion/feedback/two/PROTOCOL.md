# Does split quadrature pass the two-spacing quiet-mesh comparison?

Freeze the [live preflight](../README.md) at `1a6ee12f5`. Require
the seven controls and both live probes with all eight descriptive
comparisons passed. Reuse their exact archived outputs and those of
the nine native, Area and Margin [quiet baselines](../../../../README.md)
at the original clock. Do not change solver code, limits or defaults.
Only extend the test driver. The preflight binary hardcodes seed
104729 and one outer interval.

Run only Area split and Margin split on quiet seeds 104729, 130363
and 155921 in the identical N = 96 periodic gas-only setup. Use
Courant 0.30 and four nominal steps per outer interval. Continue
through the first ordinary outer endpoint at or past s t/h = 2.
Measure at the **first accepted gas step** reaching two spacings.
Do not force a time boundary. Require the exact archived initial
restart and first cell geometry on each tile. On 104729 require all
first-interval gas records, first cell states and outer restart
hashes to match the corresponding [live probes](../rows/profiles/).

Keep the [previous crossing model](../PROTOCOL.md) on every gas
step and all supported faces. Use no analytic input for the flux.
Require positive states, zero retries, zero tracers, no floor
additions, and the same 10⁻¹⁰ limits on conservation including
owed energy, reversal, partition and gas ledger closure. Report
the separate swept-volume discrepancy. Retain the four existing
[boundary windows](../../../../../PROTOCOL.md), coverage and
the accepted step counts and times.

Apply the original two-spacing conditions separately to every
method and seed against native and its own unchanged tracked
control. Require at least 20% lower central mean absolute log
entropy error on the nearest 128 labels and at most 0.005
increase on the other 384. For each pairing also report density,
pressure and entropy biases and mean absolute errors against exact
conservative averages on the current cell. Record all increases
and failures. Compare with the corresponding earlier fixed-history
projection separately, retaining the actual times and geometry
differences. Projection comparisons have no acceptance threshold.

Submit the six short independent workflows concurrently on REANA
only after successful preflight verification. Each requests four
CPUs and 4 GiB with four Rayon workers, one Rust harness thread and
one thread each for BLAS and OpenMP. Stop on failed prerequisites.
No subsequent run, magnetic claim or wider qualification.
