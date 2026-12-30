# Reproduce the sampling control

[Registration](PROTOCOL.md) aa6d39349. The [manifest](provenance.json)
contains the exact input, command, receipt, image and output SHA-256
values, REANA workflow names with run numbers, source commits, UTC
times and resources. No compiled code changed for this control.

Use REANA only for the following reference replays and unit tests.
Stage each job's inputs flat in its own directory, matching manifest
hashes. Use the image from scripts/reana_cases.py with cache off,
one CPU requested and limited, 2 GiB and one thread for Rayon, BLAS,
OpenMP, MKL and Rust tests. Set PYTHONDONTWRITEBYTECODE=1. Use
`python3 -B` as recorded. The image reported Python 3.11.6 with
NumPy 1.26.4. Capture stdout and stderr together as progress.

1. For the capture jobs stage capture.py at 311d90218 with the
   historical gas-box files collapse/reference.py, shock/profile.py and
   shock/rows/reference-N.json from 2df090b16. Keep that JSON name.
   Run `timeout 1800 python3 -B capture.py N` at N=32 and verify all
   rows against the archive. Then run the 2048 and 4096 replays
   concurrently, each in its own workflow. Require all recorded epoch
   files and check their digests from progress. The original source
   files are unchanged on this branch.
2. Stage restrict.py and test_restrict.py at 665fb33d2 plus the same
   profile.py and reference.py. Run `python3 -B test_restrict.py
   Restriction.test_CASE -v` separately and concurrently for constant,
   pulse and front. Require one method and OK in each output.

The recorded [progress files](controls) include version, exact profile
comparisons and per-state hashes. [States](states) contains the three
post-fold snapshots for each replay with x, m, v, energy, dark and a.
Use binary64. These are replay outputs. The historical unrounded
snapshots were unavailable. Do not recover initial data from rounded
bins or use a coarser row as the denominator.

For a read-only reduction with the original [plane controls](../layers)
present, run from this directory using Python 3.12.13 and NumPy 2.6.0.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B compare.py | cmp - scores.json
```

In scores.json, each near row holds the zero-based layer from the
plane, centre distance, width, inward canonical velocity and heat per
mass. Each bracket is the inner centre index at half maximum speed.
The mean is over the two sides. The rise is the width from 10% to
90% of the local side's maximum inward speed. Mass is measured as
fraction of one side. The signed and fixed errors are fractions of
the original 4096 reference radius.

## Independent compact pressure control

The [registration](COMPACT.md) at 14f234a04 precedes solver 842e03ced.
Use the [previous build recipe](../REPLAY.md) with EXAMPLE=plane-work,
the Linux target directory shared with the earlier cross build and
the full source revision and hashes in [compact-provenance.json](compact-provenance.json).
The architecture, image, thread, CPU, memory, no-cache and environment
controls above apply. The test binary runs each of five methods by its
recorded exact name. In parallel use the release example to reproduce
the previous 64/1 local, strain and curvature outputs in [layers](../layers)
byte for byte after decompression. Once those eight checks pass submit
the three independent compact runs concurrently. Use the exact arguments
per record, solver as the executable name and a separate REANA workflow
per case. Save the original combined stdout and stderr. Compression for the
[three new histories](layers) and five Rust test logs uses gzip level 6
and mtime zero.
The recorded output SHA-256 refers to the decompressed bytes.

From this directory use the same read-only environment as above.

```sh
python3 -B compact.py | cmp - compact.json
```

The branch passed Cargo format and all-target, all-feature offline
locked Clippy. The linker again ignored one deprecated optimization
setting. Only targeted methods ran on REANA. No workspace-wide test
suite was run. See [the decision](RESULTS.md) for the numerical gates.
