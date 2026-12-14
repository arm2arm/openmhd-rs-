# Counting periodic contacts at the crossing

14 December 2026 UTC · [Parent protocol](PLAN.md) · [Integer clipping](geometry.py)

An independent geometry control used **only the endpoint difference**
to predict 20 retired keys and 20 new keys. Job 2377 failed that
assertion. There were 101 faces on both sides, with 12 unique to each
side. Counting only the endpoints omits temporary losses.

In H/4 units the exact crossing is at 769/512. The 27 generators
then form a product grid with 81 positive-area periodic faces.
Job 2378 evaluated this instant as well as all nine force epochs.
The sets immediately before, at and after alignment are A, B and C.
B is contained in both A and C. The counts are

| Periodic face keys | Count |
| --- | ---: |
| Present throughout, B | 81 |
| In A only, A ∖ C | 12 |
| In C only, C ∖ A | 12 |
| Vanish at alignment and return, (A ∩ C) ∖ B | 8 |

Each of the eight returning keys has one birth **and** one retirement.
Consequently 32 distinct keys change, with 20 transitions of each
sign. The earlier failed assertion is preserved as the endpoint-only
control. Use this independently constructed inventory for every
accepted trajectory, including both restart segments.

The displacement of generator 13 is below 1/1024 in box units.
A closest generator is within √3 × 3/16 + 1/1024 < 1/3 everywhere.
Two generators with a common face are therefore separated by less
than 2/3. Check all candidate periodic images within that radius.
In each bisector plane, project out the largest component of the
normal and clip the other coordinates against the remaining
half-spaces. Use integer homogeneous coordinates with a positive
denominator and require three non-collinear vertices. Only positive
area counts. No tolerance or solver geometry enters this comparison.

For the contact interval also report the signed transport of mass
in the two mean potentials by the four classes above. Count all
posts for a key over the interval. This measures a face's full
contribution over the gravity interval. It does not isolate a
singular impulse at the moment of contact.
