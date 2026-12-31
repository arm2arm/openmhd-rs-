# Replay the C1 clock and object comparison

The [scope](PROTOCOL.md) was fixed at `7de0db5d4`. The two independent
aperture implementations use different searches and centre calculations.
The archive reduction used CPython 3.12.13, NumPy 2.6.0, SciPy 1.18.1
and h5py 3.16.0. No new integration enters the measurement.

To check the retained files, [seven-object table](selected.tsv) and
[chart](crossings.svg) without downloading any catalogues, use the
standard library from this directory.

```sh
shasum -a 256 -c SHA256SUMS
python3.12 -B selected.py | cmp - selected.tsv
python3.12 -B selected.py --chart | cmp - crossings.svg
```

## Retrieve the original trajectories

Use this directory in the project clone. Keep the [matched protocol
bundle](../../../../../../tests/reference/c1_nonlinear_clock/matched-3dc41ea718.tar.gz)
and the [Rust](../full/provenance.json) and
[adaptive](../../../../../../tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46/full/provenance.json)
receipts. Set `MATCHED` to the original 64³ matched review directory
with the three epochs in subdirectories `1`, `2`, `3`. Each needs
`validation.json`, `review-input.json`, `particles.csv.gz` and the
`.json` and `.gz` files for each of `gadget-base`, `gadget-time` and
`gadget-force`. These are native HDF5 snapshots with their workflow
records. The protocol bundle alone cannot reconstruct the particles.
Use the retained files or the original campaign archive.
The endpoint hashes and GADGET workflow UUIDs are in
[comparison.json.gz](comparison.json.gz).

An authenticated REANA client can download the 12 original Rust packets.
Use a fresh scratch directory and keep it available for the next steps.

```sh
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
D=$(mktemp -d)
python3.12 -B packets.py > "$D/workflows"
while read -r key name; do
    mkdir -p "$D/packets/$key"
    reana-client download -w "$name" -o "$D/packets/$key" trajectory.tar.gz
done < "$D/workflows"
python3.12 -B packets.py --unpack "$D/packets" "$D/native"
```

[packets.py](packets.py) verifies the packet and every member against
the stored SHA-256 values. If the packets are already unpacked, use
`$D/native/full/KEY` for the eight outer cases and
`$D/native/middle/KEY` for the four ε = 0.01 histories. Each directory
must include the original receipt and CSV files.

## Recompute from the original files

```sh
python3.12 -B archive.py "$D/native" "$MATCHED" "$D/cache"
python3.12 -B comparison.py "$D/native" "$MATCHED" "$D/cache" > "$D/comparison.json"
python3.12 -B objects.py "$D/cache" "$MATCHED" > "$D/objects.json"
gzip -dc comparison.json.gz | cmp - "$D/comparison.json"
gzip -dc objects.json.gz | cmp - "$D/objects.json"
```

[archive.py](archive.py) verifies the recorded Rust clocks and native
inputs before computing the direct Fourier modes and periodic FoF
components. It uses five parallel reductions, one thread per numerical
library. Discard its cache after use. [comparison.py](comparison.py)
reapplies the [original time-square reader](../response.py) and checks
all three epoch results against [full.json.gz](../full.json.gz). It
also requires exact reproduction of the registered joint comparison
against GADGET-force. The original GADGET-only Fourier calculation used
a different numerical environment. Keep the same decisions and record
the maximum change of its signed ratios. A zero exit here means that
the replay retained the original **failed** time square.

[objects.py](objects.py) computes every selected sphere with a periodic
SciPy tree and checks its member IDs against the independent REANA
output. Its verification includes the staged inputs and every output
digest. Reuse the archived receipts for this check. New workflows get
their own names, receipts and timestamps. Floating-point differences
on another platform can change the stored numbers. Investigate these
before interpreting any replay.

To run the untouched registered reader from the same fresh extraction
with a separate calculation of the direct modes, preserve the expected
failure status and compare stdout to the archived bytes.

```sh
rc=0
python3.12 -B ../full.py "$D/native" "$D/native/middle" > "$D/full.json" || rc=$?
test "$rc" = 1
gzip -dc ../full.json.gz | cmp - "$D/full.json"
```

## Repeat the independent checks

Use the REANA image whose digest is in [controls.json](controls.json)
and [spatial.json](spatial.json), pinned by
[the project client](../../../../../../scripts/reana_cases.py). Use
one CPU and one thread per workflow. Keep BLAS, OpenMP and Rayon at one
thread. Stage the files listed by each input digest under the same base
names. Each job used a clean workspace and a unique name. Capture stdout
and stderr together.

First stage `haloes.py`, `spatial.py` and `test_objects.py` and run each
of the six Python methods in its own 1 GiB workflow, concurrently, with
the recorded arguments. Require one passing method per workflow.
Then prepare the 15 spatial inputs from the cache.

```sh
python3.12 -B objects.py "$D/cache" "$MATCHED" --stage "$D/staged"
```

For each KEY in [spatial.json](spatial.json) stage
`$D/staged/KEY.bin` as `ordered.bin`, `$D/staged/anchors.json` and
[spatial.py](spatial.py). The binary records consist of a little-endian
unsigned 64-bit ID followed by three little-endian binary64 coordinates.
Run `python3 -B spatial.py` on REANA in 15 concurrent 2 GiB workflows.
Compare the SHA-256 of each one-line output including its final newline
to the corresponding stored digest. Each line contains all 110
anchors, with counts and SHA-256 values over increasing little-endian
unsigned 64-bit member IDs for R/2, R and R at the coarse centre.
