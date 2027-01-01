# Follow-up ledger

1 January 2027, Europe/Berlin. Jobs on Newton pilot as [account redacted], one
node and one task each. Checked squeue and idle CPUs for overlapping
work before submission. No duplicate evolution was found. Concurrent
jobs have distinct CPU allocations. Times from scontrol RunTime,
including failed jobs. Costs are allocated CPU seconds. Carry forward
[32,273 seconds](../JOBS.md), 8.965 hours rounded. See [the diagnostic
estimates](PLAN.md) and [the trial estimates and bounds](MATERIAL.md).

| ID | Purpose | CPUs | GiB | Cap min | Seconds | Core seconds |
|---:|---|---:|---:|---:|---:|---:|
| 8172 | History reader failed on incomplete JSON wrapper | 1 | 2 | 2 | 3 | 3 |
| 8173 | Check digests and compare histories | 1 | 2 | 2 | 3 | 3 |
| 8174 | Build diagnostic example and run both fits | 12 | 16 | 6 | 32 | 384 |
| 8175 | Format, release build and test binaries | 12 | 32 | 12 | 247 | 2964 |
| 8176 | Package Clippy, warnings denied | 8 | 16 | 5 | 16 | 128 |
| 8177 | Material and baseline boost checks | 12 | 16 | 4 | 13 | 156 |
| 8178 | Five paired release controls | 32 | 32 | 15 | 317 | 10144 |
| 8179 | Smooth curl and affine mean control | 4 | 4 | 2 | 1 | 4 |
| 8180 | Material 32³, pressure stop, exit 1 | 48 | 48 | 35 | 315 | 15120 |
| 8181 | Eight epochs verified, historical comparison assertion | 4 | 8 | 5 | 14 | 56 |
| 8182 | Replay, archive and restart checks | 1 | 2 | 2 | 5 | 5 |

Job 8172 used 3c0e570b6 and stopped at a KeyError before comparison.
Commit 41723c8c9 reads the explicit epochs member of the partial archive.
The probe in 6c160cb79 was formatted on Newton before building, with the
formatted file and results committed at c6b85284c. Input anchors are the
original archive from 070a8699, rejected trial source
2b2b74b8087cd685b87c49c2ffe336d149a3d725 and the preserved investigation
at 40f566f2d022a747d2b3d4c0a4c978f36b8290d2. The independent alternative
is fc8f7cfecac098fa969c04f9305331f8695b3e72 applied to
25c466285035d64c9b2282d6bdf58d132b077ba0. This preserves the serial
controls across trials. The workspace includes the later main changes
but the builds do not. No workspace-wide suite or MPI evolution.

Job 8175 verified formatting and printed [source, executable and
catalogue hashes](build-sha256.txt) for the clean build. Job 8176 used
a separate target directory. Job 8177 used e21d684f0 for the boost
check. The independent boost and paired release controls started as
their binaries became available, while the unit test executable was
still compiling.

At 13:25 CET [all paired tests](waves.txt), [affine](affine.txt)
and [boost checks](boost-check.txt) passed. Cost through controls
46,059 seconds, 12.794 core hours. Admit the single registered box.
Estimate completion 13:37–13:46 CET, with the original pressure
guard and a 35-minute Slurm cap. No other pilot jobs in the queue.

## Outcome

Admitted at 29033535e614453d243604ad4f48e7724288769e. Job 8180
ran from 13:25:44 to 13:30:59 CET. The recorded elapsed time includes
startup. The final printed solver time excludes the failing step.
Inputs and executable passed their SHA-256 checks before launch.
The [stop](stop.txt) was the original damping guard. No resume.

Job 8181 used 7044478359afa8034d91a8d4f01d1a056c36ee94 with the
two tag substitutions in [REPLAY.md](REPLAY.md). It verified the
restart pair, eight epochs, references and printed summaries, then
failed a separate assertion in ../replay.py line 37. The archived
original.json uses JSON arrays, while compare returns tuple bin edges.
The earlier audit at b747c8c5f predated original.json in Git and
skipped that optional equality check. Commit 2c14cad5e serializes
the replay result before comparison. No numerical reader, decision
or stored verdict changed. [Job 8182](audit.txt) on
c46cad045c2e262d476ee0a9844847037865f8fc also regenerated the original
file and compared it byte for byte, verified the committed copies,
matched histories, static and boost controls and final restart pair.

Follow-up cost 28,967 allocated core seconds (8.046 hours). Cumulative
61,240 allocated core seconds (**17.011 hours**), including failed jobs.
Pilot queue empty at the final check. No new commitments.
