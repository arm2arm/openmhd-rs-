# Reproduce the C1 fixed-cohort audit

Run from this directory. Use CPython 3.12.13, NumPy 2.6.0,
SciPy 1.18.1, h5py 3.16.0 and an authenticated REANA client.
The prior [packet replay](../REPLAY.md) provides the original full
histories. Only its four `full/eps020-*` directories are read here.
The commands below retrieve just those four plus the six short cases
in a new directory. Receiving the archives requires access to the
original REANA workspaces.

```sh
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
shasum -a 256 -c SHA256SUMS
D=$(mktemp -d)
python3.12 -B ../catalogs.py "$D/native" --list | grep '^full/eps020-' > "$D/full-jobs"
while read -r key name; do
    mkdir -p "$D/packets/$key"
    reana-client download -w "$name" -o "$D/packets/$key" trajectory.tar.gz
done < "$D/full-jobs"
PYTHONPATH=.. python3.12 -B -c '
from pathlib import Path
from catalogs import records, unpack
import sys
d = Path(sys.argv[1])
for k, (path, _, row) in records().items():
    if k.startswith("eps020-"):
        unpack(d/"packets"/path/"trajectory.tar.gz", d/"native"/path, row)
' "$D"
python3.12 -B measure.py "$D/native" "$D/late" --list > "$D/short-jobs"
while read -r key name packet; do
    mkdir -p "$D/packets/$key"
    reana-client download -w "$name" -o "$D/packets/$key" "$packet"
done < "$D/short-jobs"
python3.12 -B measure.py "$D/native" "$D/late" --unpack "$D/packets"
python3.12 -B measure.py "$D/native" "$D/late" > "$D/results.json"
gzip -dc results.json.gz | cmp - "$D/results.json"
python3.12 -B summary.py results.json.gz | cmp - summary.tsv
python3.12 -B runtime.py | cmp - runtime.json
```

The packet reader verifies SHA-256 for the compressed archive and each
member. The reducer binds the native snapshots to the registered history
and short receipts, exact clocks, IDs and masses. It checks the original
coarse and local partitions, the two merger intersections, the
all-particle RMS values on each registered time edge and on all five
short comparisons against 123 intervals. The relative arithmetic
cross-check of 5 × 10⁻¹³ allows different summation orders. It does
not affect any physical verdict. The four short adaptive packets
retain the common start. The two shared receipts instead bind its
hash checked in the driver before packaging the endpoint. The original
full clocks and power were replayed in the [preceding study](../RESULTS.md).

## Synthetic controls

The [seven receipts](controls/cohort01.json) specify the actual REANA
workflow names, arguments, source, image, output and command digests,
observed cgroups and timings. To repeat, stage `cohort.py` and
`test_cohort.py` in a fresh REANA workspace per method. Use the
`IMAGE` in scripts/reana_cases.py at f9f670a61 with the same digest.
Run the seven argument vectors concurrently in separate workflows,
one CPU, one thread and 1 GiB per method, e.g.
`python3 -B test_cohort.py Cohort.test_decompose -v`.
Require exactly one test and OK from each. Use new workflow names.
Durations vary. Preserve the recorded receipts for exact archival replay.

## Output conventions

* [results.json.gz](results.json.gz) has uncompressed SHA-256
  `d10f9cd99dfa8bf17b469f5491099bd9cf5815291d72eed15bb4f9ed4e50d51f`.
  It contains 345 overlapping selections. Each cohort digest covers
  its ordered IDs as little-endian uint64. Use c plus leader for a
  coarse group, l for a local group, i plus coarse leader for an
  intersection with its local target, union plus target leader for the
  full two coarse groups together. Field means outside retained coarse
  groups. Each selection stays fixed through all epochs.
* Within each epoch, position and velocity contain responses. The
  pm and local entries subtract coarse from fine and local respectively.
  The pm_tight and local_fine entries subtract local and fine from joint.
  Joint subtracts coarse. Interaction is local_fine minus local. Keys
  ending in _error subtract the shared 123-step reference. These are
  discrepancies relative to a numerical reference. For each pair
  relative holds the change in secondary minus primary mean vector.
* [summary.tsv](summary.tsv) lists weighted RMS, equal-group medians
  and selected/control ratios to eight significant digits. The full
  precision JSON also gives signed vector means and the fraction of
  controls strictly below each object's norm. Neighbour groups can
  occur in multiple comparisons. The complement includes small groups
  and singletons. Do not sum overlapping samples.
* [runtime.json](runtime.json) lists elapsed seconds per original job.
  Timestamps are from the job receipts. Aggregate requested core hours
  use eight requested CPUs per workflow. These are historical costs,
  excluding queue, build, analysis and unrelated controls.
