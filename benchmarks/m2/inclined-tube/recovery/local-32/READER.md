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

## Result

Workflow `om26-itl32-afed0f13-r16-short-16.1` verified on REANA.
The complete output from the new reader matched the old report
byte for byte. Both had SHA-256
`f6161655b48d64cc60b0b5be12e4125841e80568367154f3eef5a421bdf007c5`.
The [receipt](reader-16.json) pins both workflows, sources,
command, resources, inputs and output.
