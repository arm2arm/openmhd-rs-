# Can the same two states satisfy every jump condition?

Registered on 27 December 2026 UTC after the [second release](../through-128.json)
and before the common-state calculation. On that release the native
flanks admit separate interval overlaps at every epoch. The shared
64-layer intervals rule out all 60 measured epochs per side. Test
whether the native intervals contain any single pair of gas states
that satisfies the mass, momentum, energy and entropy relations
together. Keep all earlier verdicts and the distinction between
necessary conditions and resolved shocks.

## Inputs and units

Use only the six [isolated Mach-two controls](../../../collision/RESULTS.md)
and the two original and two paired 128-layer histories through the
last fully released paired endpoint. If released, use END 192 once
without counting its prefixes twice. Require digest-pinned decisions,
original verified receipts and matching archived counts. Use every
recorded epoch and both sides of each native screen. Preserve missing
flanks and incompatible jumps. Apply this check only to candidates
with [entropy overlap](../../jump/PROTOCOL.md). Retain both the
total and post-particle-reversal counts where available.

Use the original positive density ρ, pressure p, K = p/ρ^(5/3)
and outward velocity q. In the sheet these are the comoving gas
variables and canonical velocity of the earlier jump test, at
one epoch. Use the same two samples on each flank. Treat their
four ranges as a box. A point in that box need not occur in a
sampled layer. Do not mix the two clocks, change a stencil, choose
a different front or fit a shock velocity.

## Elimination at fixed pressure ratio

With u and d denoting upstream and downstream, take P = p_d/p_u > 1.
For the ideal γ = 5/3 jump,

    r = ρ_d/ρ_u = (4P+1)/(P+4)
    E = K_d/K_u = P/r^γ
    W = (P−1)(1−1/r) = 3(P−1)²/(4P+1)
    (q_d−q_u)² = W p_u/ρ_u .

All three of r, E and W increase with P. Write x = log ρ_u,
y = log p_u. Intersect the log ranges from the two flanks for
x, y and y−γx after subtracting log r, log P and log E respectively
from the downstream bounds. Bound y−x with the log range of
(q_d−q_u)² minus log W. This last interval uses the smallest
and largest positive outward differences across the two flanks.

There is one x interval and there are three strips of the form
Lᵢ+mᵢx ≤ y ≤ Uᵢ+mᵢx for mᵢ = 0, 1, γ. Intersect x with the
nine linear inequalities Lᵢ+mᵢx ≤ Uⱼ+mⱼx. If nonempty choose
the midpoint x then the midpoint of the feasible y interval.
Recover both states, choosing q_u in the intersection of its
own range and the downstream range shifted by the positive
velocity difference. Check the actual states against all eight
bounds and the jump equations. Record both states and the
largest residual. No independent choice of density, K or velocity
is allowed after solving.

## Search and reporting

Use binary64. Start at the extremal pressure ratios. Bisect log P.
For each pressure interval, subtract the **upper** endpoint of
each monotone log factor from a lower bound and the **lower**
endpoint from an upper bound. This gives an outer enclosure.
Reject the whole interval only if the resulting linear system
is infeasible. Pad each of the four log constraints on both
sides by 10⁻¹² for exclusion, and retain the original 10⁻¹² relative
guard in the physical check. Test both initial endpoints and
each surviving midpoint for an actual pair. Stop at a witness,
after exhausting the intervals, or at 48 bisections along a path
or 8192 visited nodes per sample. Report a surviving interval
at either limit as undecided. Any near-boundary ambiguity stays
visible. These numerical bounds only control the diagnostic.

For every earlier overlap keep the reason, node count, residual
and witness when available. Distinguish an exclusion, an undecided
search and a pair inside the observed ranges. A witness can still
combine values from different parts of a flank. It establishes no
shock speed, spatial convergence or acceptance of a cosmological
gas solver. Release no evolutions from this calculation.

Run each synthetic reader check independently on REANA with one
CPU, one thread and 1 GiB. Exercise a known ideal shock, Galilean
offsets, unit changes, incompatible conditions, degenerate bounds,
the search limit and malformed inputs before reducing any histories.
Only archived data enter the local replay.
