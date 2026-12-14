# Which bytes should match across builds?

14 December 2026 UTC · [Plan](PLAN.md) · [Restart envelope](../../../../../../../../crates/mhd-vector-pot/src/moving3/checkpoint.rs) · [Executable hash](../../../../../../../../crates/mhd-vector-pot/src/checkpoint.rs)

The first ten completed 512-particle controls on `71de638e05` all
stopped at the cross-build comparison. The first 13,844 lines of each
matched `a24a57ec4e` byte for byte, including the complete resumed
trajectory. Only the final `MATCH` digest differed. No H/2 step was
released on those failures. Preserve each rejection and the failed
trace hash.

The digest is over the native checkpoint. Its inner state stores
the source and executable fingerprints. The latter is computed from
the contents of the running executable. The two releases necessarily
have different executable fingerprints. The driver requires a
same-build restart at H, rejects mismatches in the checkpoint
header and compares final checkpoint bytes before emitting `MATCH`.
There is no support here for loading another build's checkpoint.

## Revised control

Before accepting a 512-particle control, require all of the following.

1. Validate both trace hashes against their own receipts. Parse exactly
   one terminal `MATCH` line in each, with 64 lowercase hex characters
   and a final newline. Require different native digests across builds.
2. Compare **every byte** before that line between builds, including
   the two kicks, endpoint states, clocks, face histories, work and
   the entire continuation. Reject any earlier change. Record both
   digests and the common trace prefix hash. Matching printed fields
   alone cannot prove equality of unprinted internal state.
3. At H, compare a fresh run against the rejected trajectory from
   the **same executable**, including the native digest. At H/2,
   repeat twice on that executable and require the complete outputs
   to be identical. Keep every same-build restart check unchanged.
4. Also require the registered replay, entropy and energy checks at
   both steps. No trajectory with 4,096 particles takes part in the
   cross-build test. It has no matching predecessor on the old build.

This change concerns the comparison between binaries only. It
does not modify the solver, the native format or restart rules.
