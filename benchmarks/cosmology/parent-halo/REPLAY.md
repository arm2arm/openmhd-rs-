# Reproduce the uniform controls

From this directory use CPython 3.12.13 with NumPy 2.6.0,
SciPy 1.18.1 and h5py 3.16.0 and an authenticated REANA client.
The command-line matcher itself uses only the standard library.
The archived reader imports C1 code from this clone, so preserve
the directory structure.

```sh
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
shasum -a 256 -c SHA256SUMS
D=$(mktemp -d)
python3.12 -B archive.py "$D/native" --list > "$D/workflows"
while read -r key name; do
    mkdir -p "$D/packets/$key"
    reana-client download -w "$name" -o "$D/packets/$key" trajectory.tar.gz
done < "$D/workflows"
python3.12 -B archive.py "$D/native" --unpack "$D/packets"
python3.12 -B archive.py "$D/native" --export "$D/csv" > "$D/report.json"
gzip -dc report.json.gz | cmp - "$D/report.json"
python3.12 -B table.py report.json.gz | cmp - targets.tsv
```

The packet reader checks hashes of each archive and its members.
The reduction validates archived control receipts, initial and final
hashes, ordered IDs, masses, synchronized canonical momenta, the C1
partition digest and best matches in both directions. It also checks
the second overlaps, tie multiplicities, reciprocal status and
majority contributors. Keep the older [clock and gate replay](../nonlinear-clock/softening/histories/overlap/REPLAY.md)
separate. Use an existing unpacked ROOT in place of "$D/native" if
those archives have already been verified.

To exercise the standalone matcher without access to any solver, use
the four CSV inputs exported by the reduction for a selected pair.
For example, to follow both merged objects towards the joint clock,

```sh
python3.12 -B parent_halo.py "$D/csv/local.csv" "$D/csv/joint.csv" \
    "$D/csv/initial.csv" "$D/csv/identity.csv" --box 100 --cutoff 64 \
    --targets 741 1550 > "$D/local_joint.json"
python3.12 -B -c '
import json, sys
from pathlib import Path
d = Path(sys.argv[1])
raw = json.loads((d/"report.json").read_bytes())
standalone = json.loads((d/"local_joint.json").read_bytes())
expected = dict(raw["comparisons"]["local_joint"], parent=raw["catalogues"]["local"],
                child=raw["catalogues"]["joint"], box=100., cutoff=64)
if standalone != expected:
    raise SystemExit("different labelled CSV results")
' "$D"
```

The [preflight](controls/parentbuild01.json) and [ten controls](controls/parenttests01.json)
record REANA workflow names, times, resources, commands and input,
image and output hashes. For a fresh run, stage parent_halo.py and
test_parent_halo.py in each clean workspace. Use the image specified
by IMAGE in scripts/reana_cases.py at f9f670a61, verifying its digest
against the receipts. Use new names, one CPU, one thread and 1 GiB
per job. Check source hashes, then run
`python3 -m py_compile parent_halo.py test_parent_halo.py` in a separate
job. Require success before submitting all ten methods concurrently.
Use `python3 -B test_parent_halo.py Parent.test_METHOD -v` as recorded
for each independent job. Require exactly one test and OK in the
combined output. Timing text can differ on rerun.
