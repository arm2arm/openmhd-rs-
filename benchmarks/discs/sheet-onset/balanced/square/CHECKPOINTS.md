# Cross-build comparison of radial controls

27 December 2026 UTC, after the [first submissions](launch-6.json)
and before the first completed history. Source review found a
problem with the comparison of the two executables. The [checkpoint
encoder](../../../../../crates/mhd-vector-pot/src/shearing/checkpoint.rs)
writes a restart fingerprint and a [digest of the executable](../../../../../crates/mhd-vector-pot/src/checkpoint.rs)
into the bytes sealed at every checkpoint, including rollback checks.
The two executable hashes differ. The original reader required
the same checkpoint hashes in both executables.

Keep the [original protocol](PROTOCOL.md), launch, first reader
revision and literal comparison verdict. Add the following separate
physical comparison, following the [stage-work comparison](../../extended/stages/PROTOCOL.md).
This correction changes no solver input, physical record or tolerance.

* For the 128² runs with cap 1/512, check each executable header and
  both native and compressed digests. Report literal record equality,
  the first differing line after header handling, all differing
  digest counts and both checkpoint lists.
* Require exact bytes for every physical record. Only a rollback
  pair on a rejected trial, a checkpoint hash and its corresponding
  completion hash are build dependent. Check each rollback pair for
  equality and all retries at the same step for the same digest.
  Verify checkpoint syntax, distinctness, count and the final link
  independently in each stream. Require simultaneous EOF. Pass all
  unmodified records of the new build to the full numerical reader.
* Within one executable, retain exact byte equality of the entire
  earlier prefix through its last checkpoint, including rollback
  and restart hashes. No filtering is allowed here.
* Bind each run to the submitted command, resources, input, image and
  build. Require the revised reader controls on REANA before using
  the new comparison or releasing another group. Report a difference
  in executable-bound metadata separately from any physical failure.
  Any other discrepancy holds the next group.
