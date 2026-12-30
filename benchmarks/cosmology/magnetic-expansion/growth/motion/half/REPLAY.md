# Cross-build identity and the two same-build controls

Recorded on 30 December 2026 UTC after the baseline and homogeneous
controls and before any warm ε = 1/32 run.

**The original byte identity check failed.** The 8³, 32-step moving
guide from `4db0a0c1b` and the archived run from `9648eff1e` have
843,173 bytes each. All 17 RESTART rows differ. The other 2,281 rows
are identical, including every gas and particle record, every stage
diagnostic, all plane positions, the mode histories and the terminal
record. The original source and executable are part of the [stored
checkpoint](../../../../../../crates/mhd-vector-pot/src/moving3/checkpoint.rs).
The restart reader checks the writer fingerprints. A new executable
cannot reproduce that binary envelope by design.

The original full-output comparison remains failed. Retain the
new build's baseline as `controls/baseline.xz` and use the following
additional checks to separate executable provenance from physical
reproducibility. Use the two existing Linux binaries. Run one
independent REANA job for each in parallel, with one CPU, one thread
and 2 GiB and the identical original arguments.

1. Require the exact archived solver to replay every original output
   byte, including its 17 digest pairs.
2. Require the new executable to replay every byte of its first
   baseline, including its own 17 digest pairs.
3. Require all 2,281 other rows to agree byte for byte between the
   executables. Require an identical sequence of 17 restart indices,
   exact equality of the two digests within every pair and distinct
   cross-build digests. Require all physical checks on each baseline.
   Preserve both executable and output hashes and the failed original
   assertion.

Stop on any discrepancy. Require the four existing homogeneous
controls before releasing the eight small perturbed cases. Keep
the [physical limits and ordering](PROTOCOL.md), all original
checkpoint checks and the exact clocks. No cross-build restart
is attempted or permitted.
