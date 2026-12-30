# Replay the known-axis diagnostic

This separate experiment starts from the [pinned N = 16 comparison](../short-16.json)
at `661ecfa5b`. The [protocol](PROTOCOL.md) was fixed at `f40e1f113`.
Its [test-only decomposition](../../../../../crates/mhd-vector-pot/src/moving3/stage/tube.rs)
at `dfab0908f` uses the exact tube direction in each tangent plane.
The ordinary solver has no such option. Rebuild with the
[same cross-build commands](../../frozen/REPLAY.md#rebuild-the-test-executable)
as the [original experiment](../REPLAY.md). The separate executable's
SHA-256 was `4bad086d8fc4bc7b3e4774903a0e6c7904264d33d9472ec11bf5fab38d7fe14d`.

Use [runs.json](runs.json) for the image, input hashes, commands,
resource requests, receipts and the individual workflow names. On
REANA run each independent case in its own workflow. Place the test
executable as `solver`. The two Python control workflows each need
`resolve.py`, `test_resolve.py`, `measure.py`, `audit.py` and `reduce.py`
in one directory. Keep one ancillary and harness thread and give
each job as many Rayon threads as allocated CPUs. Run all controls
before both independent trajectories. Preserve new outputs separately.

Retrieve `pairs.bin.xz`, `stages.txt.xz` and `flux.txt.xz` from the
two named trajectory workflows into `raw/short-16-transverse` and
`raw/short-16-projected`. The [face replay archive](../../face-replay/REPLAY.md#interpretation-of-the-files)
defines the fields. To reproduce the reduction stage this tree, the
[existing reader files](../REPLAY.md#read-the-archived-runs), the
original short-grid report at `magnetic-traces/short-16.json` and
[resolve.py](resolve.py) from `dc41f598c` in the same relative
layout. Run `python3 -B magnetic-traces/axis/resolve.py raw` on
REANA. The resulting `progress` file is [report.json](report.json).
