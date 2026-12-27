# Do the density and entropy ranges admit the same jump?

This is a retrospective diagnostic on 27 December 2026 UTC. The
first six histories through END = 128 were inspected before the
test was written. On 64 layers the [original pressure screen](../PROTOCOL.md)
found compatible density and velocity intervals even while the
chosen material face moved inward. Their entropy ranges appeared
too close together to support the implied compression. Keep that
screen, every original outcome and all physical requirements.
The following test changes no release decision.

## A necessary relation for γ = 5/3

In an ideal gas shock with smooth external forces, write r = ρd/ρu,
P = pd/pu and K = p/ρ^(5/3). The [mass, momentum and energy
relation](../../../shock-profile/PROTOCOL.md) gives

    1 < r < 4
    r = (4P+1)/(P+4)
    Kd/Ku = (4r−1) / [(4−r) r^(5/3)].

The logarithmic derivative of the last expression with respect
to r is 20(r−1)² / [3r(4r−1)(4−r)], positive for 1 < r < 4.
Intersect the measured density-ratio interval with the one from
the measured pressure ratios. Map the endpoints through the last
expression. Compare this required entropy interval with the ratios
formed from the extrema of the sampled entropy on the two flanks.
Retain the original 10⁻¹² relative roundoff allowance. A disjoint
interval rules out these sampled ranges for the same ideal jump.
Overlap can still be spurious because correlations within each
flank and the speed have been discarded. Neither result determines
whether a shock exists elsewhere or is smeared over several layers.

## Data and scope

Recheck both sides at every original sample in the six [isolated
collisions](../../collision/RESULTS.md). The exact discontinuity is
known in this control. Also recheck the six [expanding sheets](../RESULTS.md)
at every recorded post-fold epoch through END = 128, and through
192 only if released. Compare each duration separately. In the
latter report do not double count the earlier prefixes. Check the
solver and receipt identities, reconstruct the original observations
from their recorded cells and require the same pressure-drop sites
and jump decisions. Keep the two-sided counts, every reason, the
last sample and the steps where both flanks on both sides still
allow a jump. Apply the entropy test only to candidates that were
already compatible by both original tests.

Do not infer a shock speed from face changes. A pressure-drop
location can move inward with a layer and then jump outward as
the selected index changes. Record the selected index and x
throughout each uninterrupted segment. In the expanding sheets
also distinguish candidates before and after the measured reversal
of dark matter labels. The entropy identity places no constraint
on the existence or timing of that reversal.

Run the independent EntropyJump controls on REANA with one CPU,
one thread including BLAS and OpenMP, and 1 GiB per workflow.
Submit the controls concurrently, each method with its module and
test file staged flat. Preserve the receipts. Use only archived
histories for this comparison. There are no new evolutions.

Stage entropy_jump.py, test_entropy_jump.py and front.py together.
Replay from this directory. The final command requires a released
END = 192.

~~~sh
python3 -B test_entropy_jump.py EntropyJump.test_NAME -v
python3 -B recheck.py --end 128
python3 -B recheck.py --end 192
~~~
