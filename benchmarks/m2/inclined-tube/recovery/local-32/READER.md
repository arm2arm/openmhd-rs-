# Regression check for the shared reader

Registered separately at `4db5d7b5d` on 30 December 2026 UTC. The
N = 32 trajectory is already running. Its [protocol](PROTOCOL.md),
inputs and interpretation stay fixed. This is a software check on
the five previously archived N = 16 trajectories.

The [reader](../analyze.py) at `afed0f139` now accepts an explicit
grid size in two functions. Check that the default still produces the
exact [N = 16 report](../report.json). Repeat the original N = 16
reduction workflow from the [manifest](../runs.json), replacing
only `analyze.py`. Require byte-for-byte equality of every other
input and of the complete output. Use the same image, 1 CPU,
3 GiB, single-thread settings and arguments. Keep failure receipts.
