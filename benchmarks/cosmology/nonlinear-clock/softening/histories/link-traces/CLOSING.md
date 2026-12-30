# Does a selected acceleration grow past its opening clock choice?

Additional read-only comparison for #66 on 30 December 2026 UTC, after
`4bf6e9fb5`. The eleven Rust controls and four late replays have passed.
The intermediate and common-input cases are queued, running or uploading.
The three historical position and velocity differences are known. The
endpoint clock ratios below have not yet been reduced.

The [dyadic clock](../../../../../../crates/cosmology/src/block.rs)
uses the synchronized opening acceleration g₀ and fixed η and ε. Its
assigned particle width is w = (ln a₁ − ln a₀) / 2ᵇ. For each of the
19 particles at every recorded step compare the width with two limits
from the same expression. Report the ratios

* R₀ = w √(|g₀| / (2 η ε a₀³)) / H(a₁),
* R₁ = w √(|g₁| / (2 η ε a₁³)) / H(a₁).

R₀ reproduces the opening decision. R₁ substitutes the closing force
and scale factor, holding the width fixed. Report maxima, IDs and the
number above unity at closing by case. Record how many dyadic halvings
would fit the closing limit. Compare these IDs with those showing the
largest one-step q response when only η changes on common coarse input.

This is a way to identify candidates for a later end-of-step safeguard.
A large R₁ does not establish that an actual pair was kicked too slowly.
Its faster neighbour can set a shorter interval. The comparison also
misses interior extrema. Do not retry or edit any trajectory, change an
integration rule or add a new pass criterion.
