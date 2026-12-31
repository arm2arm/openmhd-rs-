# What makes the closing mismatch grow?

Registered at `0d6aef13d` for issue #492 before replaying crossed
opening choices, 30 December 2026 UTC. The [measured comparison](../RESULTS.md)
has all 8³ traces and squared errors. No interval clipped for the
stencil solution. Its closing error grew when the opening became exact.
The compact reports omit the individual velocities and directed force
differences needed to evaluate a different opening on a fixed transfer.

## Data and crossed accounting

Use the eight existing 8³ histories, both spins and fields. Preserve
each step's incoming state, accepted mass and momentum transfers,
endpoint masses, raw direct field, potential and face work. Recover the
native history identified by its previous three SHA-256 values before
any new reduction. If unavailable, regenerate from the *same* binary
and require those same digests. No extensions. Require the previous
two-grid comparison first.

On each of the two ledgers H (half reduction) and S (stencil), use
both opening choices. Reconstruct the raw closing momentum with that
opening and the recorded signed Heun transfers. The off-diagonal
choices are algebraic counterfactuals. Their mass transfers are fixed,
not predictions of what the MHD solver would do with altered momentum.
Retain h, units, EOS, discretization and all previous limits.

## Lower bound from work alone

At the raw endpoint consider each relative seam velocity v, centered
target c and reduced mass μ from the [prior prescription](../PROTOCOL.md).
Let D = K₀ + K₁,raw − W. Required squared relative speed norm is
B = Σ μ v² − 2D and the centered norm is A = Σ μ c². Any saving
meeting the work target, even without the pair intervals, has squared
mismatch at least

    E = (sqrt(B) − sqrt(A))² .

This follows from the reverse triangle inequality. If B ≥ 0 and
A > 0 equality is attained at y = sqrt(B/A) c. Check that witness
against every original interval between the raw velocity and the
velocity maximizing the pair saving. Report missing capacity, sign
failures, active bounds and overshoots. Keep the 10⁻¹⁰ guard on the
target, margin, interval and work residuals. Record the signed
centered-work mismatch (A − B)/2 and actual kinetic saving under
the equality witness. Require the diagonal D, capacity and original
opening and closing errors from the earlier records. Check the
stencil multiplier and its minimum whenever admissible. Do not infer
admissibility for a crossed state from its measured diagonal.

Sum E on each ledger for each opening. Split the measured change in
squared closing error into the change in excess above E and the
change in E. Attribute the latter symmetrically. Average both
same-ledger S-minus-H opening differences for the direct opening
effect. Average both fixed-opening S-minus-H ledger differences for
the transport plus history effect. Report their interaction and
the first step separately. Only the first incoming state is shared.
No error threshold or physical verdict is changed by this accounting.

Run independent synthetic controls on REANA first, one CPU, one GiB
and 120 s each. Then run one workflow per recovered history concurrently
with one CPU, 2 GiB and 600 s. Use a separate comparison workflow,
one CPU, 1 GiB and 120 s. All Rayon, Rust, OpenMP and BLAS threads
one. Retain all control and history receipts, summaries and failures.
