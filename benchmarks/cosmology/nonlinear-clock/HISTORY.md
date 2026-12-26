# Halo membership across the matched 64³ histories

## Scope fixed on 26 December 2026 UTC

For [issue 66](https://github.com/arm2arm/openmhd-rs-/issues/66), measure
membership on the six original histories at all three registered epochs.
Use the [matched-box protocol](../../../docs/C1_PERIODIC_DARK_MATTER.md#replay-the-matched-gadget-4-verdicts)
and its five directed comparisons unchanged. Each history starts at
$a=1/64$ in the same periodic 100 comoving Mpc/h cube. All particles have
the same mass. Use the original binary64 positions, rounded only as in the
native snapshot, sorted by common particle ID. Recompute periodic
friends-of-friends with linking length 0.2 initial mean spacings. Require
agreement with the archived group sizes and minimum member IDs.

Keep every group of at least 64 particles for this diagnostic. For each
pair of runs at a fixed epoch, count particles entering and leaving the
retained set and unordered pairs that share a retained group. Compute the
common pair count by summing $n(n-1)/2$ over the nonempty intersections
of the two partitions. This is invariant to group numbering and detects
splits and mergers even if no particle leaves the retained set. A changed
pair is a difference between two simulations at the same time. It does
not measure physical accretion between epochs.

Report alongside the original direct Fourier power and coherence checks.
Keep the original resolution rules and mass-function decision at $a=1$.
There is no new pass threshold for membership. This analysis uses existing
outputs and does not qualify adaptive clocks over a full expansion history.
