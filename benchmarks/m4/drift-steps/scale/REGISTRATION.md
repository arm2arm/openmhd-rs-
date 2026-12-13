# Natural local clocks on the 64³ Drift vortex

13 December 2026, following the two 16-event restart checks.
This is a new total-energy comparison for [#105](https://github.com/arm2arm/openmhd-rs-/issues/105)
and [#14](https://github.com/arm2arm/openmhd-rs-/issues/14).
The [earlier dual-energy results](../../mhd_local_steps/SCALE_RESULTS.md)
and [wave ceiling failures](../../mhd_local_steps/ISSUE_104.md) retain
their original verdicts.

## Candidate

Use the [local Drift build](../../../../tests/reference/m4_drift/0de1662a25)
from source `0de1662a253e1eb9ddb235d657f79f85f7836ca9`. Its binary digest is
`570447a69da7f1d38fa26217dbf524acb647fb1c50b5090b5d4e3956f9efa282`.
Use the same math runtime
`b5970fa979ca23d5ec0a8020b8e9dd28673e86efc0b8e7d1e3929dc28495a0fa`.
Both automatic 16³ runs reached t = 1/4. Both 64³ tests with this
binary reproduced all 16 events and final checkpoint bytes when
interrupted at event two with pending flux.

Use the [C03 projected initial vortex](../../../m2/c03/README.md)
with the Cartesian Drift face solver, mesh-scaled induction correction,
double precision, γ = 5/3 and μ₀ = 1 in the periodic unit cube.
Run fixed and rigid-rest charts separately with 32 Rayon workers,
one process, one BLAS thread, 48 GiB and 12 hours per job.
Use automatic dyadic CFL clocks, cap 1/384 and t = 1.
Keep the total energy formulation. No imposed half-box step split,
entropy injection, moving contacts, adaptation, gravity or MPI.

## Failure stops and measurements

1. Continue each verified direct 16-event checkpoint. Require the exact
   input hashes, command line, clock and runtime. Recheck the independent
   pending restart. Retain the checkpoint after each additional 512 events
   or the final shorter segment. Record the parent, count, trace, solver
   time and checkpoint digest. Stop on any broken chain or failed process.
2. On each segment verify increasing event times through t = 1, positive
   density and pressure, finite diagnostics, zero retries and zero entropy
   or energy injection. Require maximum absolute normalized budget ≤ 1e-10
   and projection residual ≤ 1e-9. Use the existing
   [natural-clock reviewer](../natural.py) for all complete intervals,
   including any interval crossing a segment boundary. Require at least
   two mixed intervals and pending flux. A segment may end with a partial
   register. The final time may not.
3. At the endpoint require unit volume to 1e-12, normalized mean field
   error ≤ 1e-10 and limited-face dimensionless divergence RMS ≤ 0.1.
   Report the separate least-squares and face-mean RMS, mixed fraction,
   face posts, actual Riemann solves and projection counts. A successful
   integration alone cannot pass the accuracy comparison.
4. Compare the candidate and the archived synchronized global Drift
   [endpoints](../../../../tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json)
   with the pinned Athena++ CT128 vortex at t = 1. Use the
   [original freeze](../../../m2/c03/freeze_v1.json), SHA-256
   `9f39fc1d5c6feaaa4d70553b8cf847058976fbd7079389fc56c56525203d8771`.
   Use the C03 conservative projection to a common 16³ grid, 12 absolute
   volume-weighted L1 norms and the resolved magnetic spectrum L1 norm.
   Report all 13 comparisons for each of local vs global, local vs CT128
   and global vs CT128. Require all limits in each chart. Preserve each
   failure and keep this result separate from the synchronized acceptance.

The synchronized reference is a different executable (`bdeda42e1f`,
cap 1/6144). The comparison measures the combined difference between
the two named profiles. It cannot isolate the time order, prove a
speedup or qualify irregular motion.
