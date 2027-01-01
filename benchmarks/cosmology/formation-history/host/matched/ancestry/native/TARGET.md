# Which reference output would justify a longer pair?

Supplement registered on 30 December 2026 after the high-redshift
reference reductions and before analysing the two additional intervals.
The earlier work at `51fbcbc3e` reports a single eligible 64³ group
at 800 particles at z ≈ 2 and none at z ≈ 3. It does not establish
a reciprocal match to the 32³ history. The [z ≈ 4 parent test](../README.md)
already excludes both common mass selections at that epoch.

Measure exactly the next two archived outputs, 005 (a ≈ 1/4) and 006
(a ≈ 1/3), in each unrefined AREPO volume. Use the same ID reader,
two periodic component finders, opening parent relation, 0.005
maximum absolute log-scale gap, nominal and strict mass cuts and
strict reciprocal majority as in [the reference protocol](../PROTOCOL.md).
Report every qualifying and unmatched group and the full two by two
mass ledger. For each match, follow its members by dark ID to the
previously checked 011 output. Report how many reach the leading
destination, any tie and whether the two unique destinations also
match at the same floor. Do not select by proximity or by descendant.

The earliest of these outputs with at least one pair under each
of the four selections is the proposed next target. Report an
empty result if neither qualifies. This criterion determines a
reference epoch for future work only. It cannot confer native
identity, validate a halo finder or certify adequate resolution for
star formation. Keep all earlier failures. No further evolution.

Use one REANA job per snapshot in parallel, then an independent
reduction per epoch as both maps arrive. Request one CPU, one thread,
4 GiB and 900 s for each. Require the previous parent/ID controls,
reference input digests, checked z = 0 maps and existing comparison
tests before reducing. Reuse the checked MPI and C2 provenance only
for the separate z = 10 import and cost analysis.
