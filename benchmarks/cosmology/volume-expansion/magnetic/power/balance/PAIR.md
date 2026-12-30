# Does the diagnostic alter the saved state?

Registered before the additional comparisons on 30 December 2026 UTC.
The original [cross-build checkpoint criterion](PROTOCOL.md) fails.
In the first four returned cases the physical rows are identical,
but the END hashes differ. The checkpoint includes the source and
executable fingerprints [in the serialized data](../../../../../../crates/mhd-vector-pot/src/moving3/checkpoint.rs#L504).
The parent writer used executable 869e26d6… and the present one
aad06cb4…. Cross-build digest equality was an invalid expectation.
Keep the failed comparison and both sets of digest values on record.
Do not modify, strip or rewrite checkpoint bytes.

Test the narrower question of whether diagnostic observation itself
changes any records. Use the same verified executable from 98340d096b,
preflight, settings and five cases as the logged series. Run the
unmodified power command, one concurrent REANA workflow per case with
one CPU and thread, 2 GiB and 900 s. Require byte-identical physical
lines to the old archive in all five pairs, plus identical physical
lines, midpoint and final checkpoint hashes where available between
the two modes of this executable. Compare every output row of the
power command except wall time and peak RSS. The original within-run
restart and native energy checks apply to both modes. Keep these
tests distinct from cross-build checkpoint identity.

Only after these prerequisites pass, run the exact original balance
reader against the logged and unlogged results of this build.
Keep the same reader tests, commands, limits, cases and all scientific
criteria. No larger or changed physical model. Archived checkpoint
payloads from the original build are unavailable, so no direct
cross-build comparison of hidden state is asserted.
