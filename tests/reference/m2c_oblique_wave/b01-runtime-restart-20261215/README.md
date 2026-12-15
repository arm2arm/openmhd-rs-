# Cross-runtime restart of two fresh B01 waves

15 December 2026 UTC · [Protocol](../../../../benchmarks/m2/alfven/PORTABLE_NORM.md) · [Uncompressed stream hashes and workflow receipts](two-windows.json)

The [four one-step comparisons](../b01-runtime-20261215/README.md)
passed with the same `portable-wave` executable. For the two
registered waves, nnewl2 produced a new first window (W1). nnewl2
and REANA both restored the corresponding W1 bytes and continued
for one window (W2). Each W2 stream matched in length and SHA-256.
Each pair of sealed W2 checkpoints matched byte for byte.

| Wave and frame | nnewl2 W1 → W2 | W1 intervals | W2 intervals | W2 bytes per host | Checkpoints |
| --- | --- | ---: | ---: | ---: | --- |
| Travelling, at rest | 3809 → 3819 | 256 | 258 | 1,430,981,145 | [3 images](travelling-0.bin.gz) |
| Standing, boost (10, 7, −3) | 3810 → 3820 | 256 | 261 | 1,460,654,063 | [3 images](standing-2.bin.gz) |

Both runs used the periodic 8³ catalogue, binary64 code units, γ = 5/3,
unit permeability, four CPU threads and one BLAS thread. The two
independent REANA workflow IDs are recorded with the results.
The runner rebuilt each incoming and outgoing state using the
native derived-state check and compared the resulting sealed bytes
to the input. All four W2 evolutions reached tick 1,048,576 with
two stages per interval. Controls ran in job 3808. Job 3847 passed
the 18 archive and stream checks on each of two Python interpreters.

## What can be checked locally

Each gzip member contains three consecutive 82,500-byte sealed
images in W1, nnewl2 W2, REANA W2 order. The audit verifies the
one-step prerequisite, the decision digest, all six images, the
catalogue and boost identity, the window number, both time fields
and the parent links. It compares the stored raw-stream receipts.
Regenerating the full streams requires the executable and the
[registered commands](../../../../benchmarks/m2/alfven/PORTABLE_NORM.md).
Run from the root with Python 3.10+.

```sh
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/test_runtime_window.py" -v
python3 -B "$d/test_runtime_archive.py" -v
python3 -B "$d/test_runtime_restart.py" -v
python3 -B "$d/runtime_restart.py"
```

This comparison stops after two windows. The historical binary and
its production chain retain their original identities and migration
failure. These two examples do not qualify general restart portability,
MPI restarts, wave convergence or a full period.
