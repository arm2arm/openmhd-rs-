# Dark particle identity for future matched boxes

Registered 30 December 2026 on 0f3f41746. This checks only identity,
persistence and unchanged native output. Use the existing unrefined
`cosmic-box gas` path. No inference for the [historical run](../RESULTS.md)
which has no IDs after sorting. No new accuracy gate.

* Opt in with a trailing `--dark-ids`. Use the AREPO convention
  N + 1 + zero-based dark row at a = 1/64 after IC grouping. Preserve
  local ownership. Carry IDs through the identical Hilbert keys and
  old global row tie rule. Do not use the IDs as tie breakers. Keep
  Dark, native restart bytes and physical arithmetic unchanged.
* A companion file for each snapshot and restart must be bound to
  the native bytes and the initial snapshot by SHA-256. Require exact
  length, format and a complete unique ID permutation. Fail on missing,
  malformed or mismatched tracked restart inputs before continuing.
  Reject unsupported modes. Support serial and the current divided
  dark row ranges on shared storage. Do not claim real MPI validation
  from local peers.

## Controls

Use locked offline release examples and integration tests on Linux
x86-64, 16 codegen units, LTO off. Format and strict targeted Clippy
before execution. Each independent method or command in a separate
concurrent REANA workflow with one CPU, one thread and 2 GiB. For
three local peers request four CPUs and 4 GiB, with one shared Rayon
worker and no nested math threads. Timeout 600 s per case.

1. Test ID range, malformed header, missing or short file, digest,
   duplicate and out-of-range IDs, wrong native bytes, wrong origin,
   and incompatible mode. Check native angular ordering independently
   on a small periodic lattice with equal keys and distinct velocities.
   Apply two permutations, change the positions across the seam,
   and restore from a native checkpoint plus sidecar in between.
   Verify the exact association with every native dark record,
   including the old-row tie rule. Repeat with three local peers
   and check all bytes against serial. Exercise the existing motion
   guard. Use an independent Python reader for the sidecar and
   native analysis path with malformed inputs.
2. On the same build prepare a manufactured 8³ snapshot and companion
   restart at step 63 so that the next step reaches a scheduled sort.
   The counter is a fixture, not 63 simulated steps. After the above
   controls pass, advance only from a = 1/64 to a = 0.0157 or stop
   on failure. Run three independent cases using the original 0f3f41746
   binary, new default and opted-in path. Only the opted-in case has
   the companion inputs. Require identical native output and restart
   SHA-256 for all three and no sidecar in either default. Check
   the result through the analysis reader. A byte difference rejects
   the implementation. No production IC, ladder or halo rerun.
