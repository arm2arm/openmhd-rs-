# Dark ID sidecars on real MPI ranks and the steering branch

**Verified for the registered 16³ controls after one parser fix.**
MPICH 5.0.3 used separate processes in one REANA pod per case.
The collective preflight reported ranks 0, 1, 2 with PIDs 31, 32, 33
and the expected sum 7 on each. [All 31 workflows](workflows.json)
include commands, resource declarations, receipts or their hashes,
source and binary hashes, logs and outputs. See [replay](REPLAY.md)
and [registration](PROTOCOL.md).

## Which command resumes a tracked run?

| Source | Motion marker in the folder | Mode and trailing flag |
| --- | --- | --- |
| This branch, 523db8f8f | `gas` | `gas … --dark-ids` |
| Combined with 66c498447 | `gas` or `gas-collapsing` | `gas-collapsing … --dark-ids` |
| Combined with 66c498447 | `gas-angled` | `gas … --dark-ids` or `gas-angled … --dark-ids` |

The original combination of 03e3d117d and the local steering tip
66c498447 **failed**. All three ranks of `om26-c2b30mpprobea-id.1`
rejected the explicit legacy mode with the flag. The old parser only
recognized literal `gas`. Under steering, that name selects angled
motion and cannot resume the old `gas` marker. An explicit mode
without the flag bypassed the check for a tracked restart.

523db8f8f checks the resolved motion, including the two explicit names
where defined. The ordinary driver still rejects unknown modes. All
three valid no-step restores passed. Missing or corrupt maps, a
motion change and omission of the flag on the explicit legacy path
each failed promptly with the intended error and unchanged inputs.
Both existing motion guards passed. The steering checkout is untouched.
The combined build came from a separate export. The standalone steering
branch does not acquire the new option until the change is integrated.

## Identity and native bytes

* **Ties and seams.** In `om26-c2b30mptiesa-id.1` all three processes
  checked every native seven-word dark row and its velocity tag after
  each of two forced permutations with a checkpoint between them. The
  six hashes matched the [serial and local-peer record](../controls.json),
  including the [inverted equal-key tie](TIES.md).
* **Scheduled sort.** The regular manufactured input starts at
  a = 1/64 with step counter 63. One step to 0.0157 sorted 4,094
  of 4,096 dark records into different rows. Seven three-rank runs
  and one new serial run matched the corresponding serial references
  byte for byte. The untracked runs emitted no sidecars. The tracked
  snapshot and restart companion SHA-256 starts `4a217917eae3`.
* **Changed rank count.** Each of the three tracked MPI checkpoints
  resumed with two ranks and separately in serial to a = 0.0158.
  All six continuations matched exactly in both files and retained
  the step-64 ID permutation. Native and companion hashes start
  `4b12ef272ce0` and `cb28202c3c30`.
* **Active steering.** The regular fixture gave the same bytes across
  motions, so it could not distinguish steering behavior. In the
  [paired wide-face control](WIDE.md) the two motions differed at
  all 4,096 sites. Mean inward x displacement relative to the regular
  motion after subtracting the initial offset was 4.71634 × 10⁻⁵ Mpc/h
  for angled and 9.43268 × 10⁻⁵ for collapsing. Each three-rank tracked
  native snapshot and restart matched its own untracked binary exactly.
  The angled comparator was the untouched steering tip. The checked
  reader recovered the complete 4097–8192 permutation for both.

## Limits

These are single-node, shared-directory tests with one Rayon worker
per process. Three ranks requested six CPUs and 4 GiB, two ranks four
CPUs and 4 GiB. The receipt reports nproc 1 in the single-thread
environment and no cgroup CPU quota. This gives no speed, scaling
or multi-node placement result. No production IC, long history,
magnetic evolution, gas ancestry or historical ID recovery was attempted.
The original AREPO 5/7 and shock failures stand. Workspace formatting
and Clippy and strict targeted serial and MPI Clippy passed. Only
the registered targeted workflows ran.
