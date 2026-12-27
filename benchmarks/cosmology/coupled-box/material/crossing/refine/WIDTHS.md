# How much of the jump discrepancy depends on the sampled intervals?

This retrospective measurement was specified on 27 December 2026 UTC
after inspecting the [native refinement](PROTOCOL.md) through END = 128
and before reducing any fixed intervals. The native entropy shortfall
decreased on refinement, while the peak pressure drop moved and the
sampled widths changed. The 64-layer relaxed run supplies the reference
intervals because it predates the refinement. Use no other offsets,
widths or peak selectors. Keep all earlier outcomes.

## Fixed physical support

Read the [released 64/384 history](../relaxed/RESULTS.md) and both
128-layer relaxed histories at clocks 384 and 768. Check the original
manifest, decision and entropy pins, refined receipts, reports, initial
identities, both compressed and native hashes and all previous prefixes.
Rebuild the native screens from the recorded gas and compare them with
the reports. Reuse the published force and energy checks. No new
evolution or fit is involved.

At each common boundary j/384 with a > 0.4 take j on both 384 clocks
and 2j on 768. Retain each side separately. Use the original 64-layer
maximum outward log pressure drop and its exact four moving physical
intervals. If the peak lies at face f on the right, take layers
f−3, f−2 downstream and f+1, f+2 upstream. On the left take f+2,
f+1 downstream and f−2, f−3 upstream. Keep the two adjacent layers
out of the sample. Missing support stays missing even if a different
peak is available. The independently selected native 128-layer peak
is recorded separately.

For each of those four intervals integrate every overlapping layer
of the trajectory being sampled. For overlap length l and endpoints
x₁, x₂ use mass ρl, integrated thermal pressure Pl and momentum
ρl[q(x₁)+q(x₂)]/2. Evaluate q by linear interpolation of the native
nodal canonical velocities. Keep its original outward sign convention.
Divide mass and pressure integrals by interval width, and momentum by
mass. Keep the profile in the original comoving code units. Do not
convert within-bin velocity variance into heat.

Use K = ⟨P⟩/⟨ρ⟩^(5/3) for the primary fixed-interval comparison.
Repeat on the same intervals with K = exp(Σρl log Kᵢ / Σρl), where
Kᵢ uses the original layer state. This second statistic preserves
mass-weighted log entropy and diagnoses mixing by spatial averaging.
It need not describe the thermodynamic state of the averaged gas.
Check both reductions on the original 64 layers against the native
values, flank tests and decisions. Require the exact same categorical
results, allowing 10⁻¹² relative or 10⁻¹⁴ absolute for arithmetic.

## Quantities and scope

Reapply the original [flank](../profiles.py) and [entropy](../jump/PROTOCOL.md)
tests, including compression, velocity and the 10⁻¹² relative boundary
guard. Keep every failure. Only when the original density and velocity
checks both admit a jump, report the signed lower-bound gap
G = min(required K ratio)/max(measured K ratio) − 1. Also report
the same expression using the smallest pressure-implied compression
alone. Positive values measure a shortfall. A nonpositive lower-bound
gap alone does not establish overlap. Retain the joint verdict.

For each grid, support and side report reason counts, number with a
defined gap, minimum, median and maximum. Report paired changes only
where both gaps exist, with counts. Use all common samples through
each of END = 128 and 192. The latter summary includes the earlier
times once. Store a single row per epoch and side so neither the
longer run nor pooling can double count a prefix. A fixed interval
can sample a different part of a moving transition. This diagnostic
cannot identify a shock, provide its speed, or change a release.

Run each synthetic Widths method independently on REANA with one CPU,
one thread and 1 GiB. Stage widths.py, test_widths.py,
../../collision/front.py and ../jump/entropy_jump.py flat. After the
controls pass, replay from this directory. The first command below
selects a method. Use the shorter endpoint for an interim review only.

~~~sh
python3 -B test_widths.py Widths.test_NAME -v
python3 -B widths.py rows --through 128
python3 -B widths.py rows --through 192
~~~
