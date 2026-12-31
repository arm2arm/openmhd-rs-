# Reproducing the host sampling audit

## Portable replay

From this directory use Python 3.11 or later and run

```sh
python3 -B verify.py
```

This checks input and log hashes from all 18 REANA jobs, recomputes
the four archive reductions in temporary directories, compares bytes
and checks the original retained counts and top ten sizes separately.
It needs no job access or full particle files. The inputs are compact
records from the read-only extraction. They permit new integer cuts
within the retained range, but no reconstruction of individual gas
cell membership, positions or dark particle ancestry.

| Compressed input | SHA-256 |
|---|---|
| [OpenMHD-RS](input/ours.json.gz) | `9b3ca3dda59808681aa2de50b05db8c0f24cd64a04d51738c824990d090bf925` |
| [AREPO](input/arepo.json.gz) | `7095884c4e7be082fe53b1a6e936e7c80d5f38f9974a686568368a6b8c016e78` |
| [C1](input/c1.json.gz) | `942a79980430fa1e2b971049921e91ddaba1664714f3d5ed2b612f24a60ee715` |

The gas inputs contain each raw snapshot filename, SHA-256, actual
epoch, mass, per-host sampling and global density statistics. The C1
input records the earlier workflow names, snapshot, partition and
packet hashes. Digest listings are available without the raw inputs.

```sh
python3 -c 'import json,gzip
for code in ["ours","arepo"]:
    data=json.load(gzip.open("input/"+code+".json.gz"))
    for r in data["snapshots"]:
        print(code,r["side"],r["snapshot"],r["sha256"])
print(json.load(gzip.open("input/c1.json.gz"))["inputs"])'
```

## Extraction from full archives

This optional step was performed on copies of existing data with
CPython 3.12.13, NumPy 2.6.0, SciPy 1.18.1 and h5py 3.16.0.
The binary and HDF5 states are outside Git. Set BOX to the directory
containing the 24caf2695 collapsing-32 and collapsing-64 directories,
and AREPO to the directory with the matching unrefined 351aa811
arepo-32 and arepo-64 directories. Use the original snapshots of
[the comparison](../gas-box/arepo/README.md), including the cumulative
64³ history identified in B's local 3230ac371. Use both local sibling
commits below as immutable data sources. Run from the repository root.
Only the copies under the temporary directory are used.

```sh
set -eu
d=benchmarks/cosmology/host-resolution
w=$(mktemp -d)
mkdir -p "$w/raw/collapsing-32" "$w/raw/collapsing-64" "$w/raw/arepo-32/output" "$w/raw/arepo-64/output"
cp "$BOX/collapsing-32/a-1.0000.bin" "$w/raw/collapsing-32/"
cp "$BOX/collapsing-64"/a-*.bin "$w/raw/collapsing-64/"
cp "$AREPO/arepo-32/output/snap_011.hdf5" "$w/raw/arepo-32/output/"
cp "$AREPO/arepo-64/output"/snap_0{00,01,02,03,04,05,06,07,08,09,10,11}.hdf5 "$w/raw/arepo-64/output/"
git show 34762b2a8:benchmarks/cosmology/parent-halo/parent_halo.py > "$w/parent_halo.py"
git show 34762b2a8:benchmarks/cosmology/parent-halo/report.json.gz > "$w/parent.gz"
for n in 32 64; do
    git show 46a15017a:benchmarks/cosmology/gas-box/arepo/rows/apertures-$n.json > "$w/apertures-$n.json"
done
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
for source in c1 ours arepo; do
    python3 -B "$d/extract.py" "$w" "$source" > "$w/$source.json"
    gzip -dc "$d/input/$source.json.gz" | cmp - "$w/$source.json"
done
```

The OpenMHD-RS 64³ input contains the initial a-0.0156.bin plus
the 12 outputs. The extractor explicitly skips this initial file.
The archived reader pins and the four endpoint hashes are checked
before recording the sample. Extraction repeated byte-for-byte after
decompression on this machine. A different libm or SciPy version
can affect the last places in distances. Raw data provenance is
separate from the Python workflow build.

## New checks only on REANA

The [sampling preflight and tests](controls/provenance.json),
[reducer preflight and tests](checks/provenance.json) and
[archive jobs](outputs/provenance.json) supply the complete commands
in args, source revisions, image, input, launch script and output
SHA-256, resources and individual workflow IDs. Use the Python
interpreter in the image pinned in scripts/reana_cases.py with the
recorded image digest. There is no compiled physics executable in this
campaign. Build preflight uses py_compile on REANA. For every run, stage
only its inputs under the stated basenames, verify each SHA-256, execute
args as one Kubernetes step with a fresh name and cache off, and save
combined stdout and stderr. Verify return status, input and output hashes
after download. Strip only trailing_lfs_removed final newlines for
the archive. All jobs request and limit one CPU and 1 GiB. Set
RAYON_NUM_THREADS, RUST_TEST_THREADS, OMP_NUM_THREADS, OPENBLAS_NUM_THREADS,
MKL_NUM_THREADS and PYTHONDONTWRITEBYTECODE to 1.

* At 4aadcb308 compile sampling.py, extract.py and test_sampling.py.
  Run each named test independently and concurrently after preflight.
* At 8906713d3 compile sampling.py, report.py and test_report.py.
  Run its three methods separately after preflight. Require one
  passing test per workflow.
* At 320b1ee93 run `python3 -B report.py CASE` concurrently in four
  separate workflows. Each stages report.py and sampling.py. For
  CASE = ours, arepo or c1 include its input/CASE.json.gz at the job
  root. For flow include the six box*.json and box*-history.tsv
  files of ../gas-box/rows. Compare outputs to the independent
  readers described above. Workflow completion alone is insufficient.
