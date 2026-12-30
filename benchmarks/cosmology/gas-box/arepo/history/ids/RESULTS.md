# Dark IDs survive reordering and restart in a small matched gas box

The [MPI follow-up](mpi/RESULTS.md) verifies real ranks, rank-count
changes and an exported combination with the steering branch. It also
fixes the earlier explicit-mode restart incompatibility.

**Use the opt-in path for future unrefined gas outputs on this revision.**
The registered identity checks passed at 16³. The [historical outputs](../RESULTS.md)
still have no mapping after sorting. No new halo measurements or ancestry can
be derived from them. The original 5/7 result still misses mass by 7.74%
against 5% and temperature by 12.94% against 10%. The shock failures and
cosmological gates are unchanged.

## Measurements on REANA, 30 December 2026 UTC

* Four 8³ workflows failed at construction before the controls could run.
  The original gravity cutoff exceeds half the box on a 16³ PM grid.
  [The replacement](FIXTURE.md) uses the smallest legal grouped fixture,
  16³ gas plus 16³ dark and 32³ PM. No gravity setting was relaxed.
* Eight preflight controls passed, including the motion guard, malformed
  and missing companions, wrong state and origin, incompatible modes,
  two independent Python reader methods, fixture generation and both
  reorder paths. At each of two forced permutations the test checked all
  4,096 IDs against unique velocity tags and every byte of the seven-word
  native dark records. Both permutations cross the periodic seam and tie
  keys across ranks. On the second the lower old row has the higher ID.
  Serial and three in-process ranks produce identical native and companion
  bytes at initialization, checkpoint and after the second permutation
  following restore.
* Three independent workflows advanced one step from a = 1/64 to
  0.0157. The manufactured input counter is 63, so step 64 triggers
  the ordinary sort. The original 0f3f41746 binary, 72afc7e81 default
  and 72afc7e81 with `--dark-ids` produced **six identical native files**
  (snapshot and restart). All have SHA-256
  `f1bda5c38e30aa7ae753dbca3273a1e4e3ccae4647db51d057dca5867f89aa5a`.
  Only the opted-in case had companions. The two output companions
  match each other. Workflow IDs are `om26-c2b30idoldb-sort.1`,
  `om26-c2b30idnewb-sort.1` and `om26-c2b30idoptb-sort.1`.
* The [checked reader](reader.py) recovered IDs 4097–8192 on all
  three archived states. **4,094 of 4,096 rows changed** at the sort.
  Comparing the final dark positions to this fixture's initial lattice
  by ID gives 0.001593 Mpc/h RMS periodic displacement, maximum
  0.002758. Every record remains within half the original spacing
  (1.5625). By row the RMS is 24.615 Mpc/h. This corroborates the
  mapping only for the manufactured step.

## Scope

The opt-in path repeats the original permutation on labels with the old
global row tie rule. It adds a label exchange and gathers O(N) labels per
rank at output. Every rank reads both native files on restore. Shared
storage and contiguous dark ownership are required. No MPI transport,
changed rank count, performance, 128³ production CSV start, alternative
motion, refinement, stars, MHD or long evolution was tested. The three
ranks use local peers with four CPUs requested, 4 GiB and one Rayon
worker. The receipt reports nproc 1 under the one-thread environment
and no cgroup CPU quota. Physical CPU placement is unverified.
The active steering change at 66c498447 alters the meaning of `gas`.
A three-way text check of the driver was clean. That combined source
would need its own motion and restart checks.

[Registration](PROTOCOL.md) · [format, commands and replay](REPLAY.md) ·
[all 17 workflows and hashes](controls.json) · [downloaded states](evidence/).
Workspace formatting, offline all-target all-feature Clippy and strict
targeted Linux Clippy passed. Zig warned about a deprecated linker
optimization flag. Only the registered controls ran, without a full
workspace test suite or new physical qualification.
