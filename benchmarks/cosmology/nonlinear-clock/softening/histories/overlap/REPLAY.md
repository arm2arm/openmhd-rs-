# Replay the C1 halo identification

Run from this directory in the project clone with the archived matched
protocol bundle. The recorded read-only reduction used CPython 3.12.13,
NumPy 2.6.0, SciPy 1.18.1 and h5py 3.16.0. Use a fresh scratch directory
and an authenticated REANA client. No solver run is needed.

```sh
set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
shasum -a 256 -c SHA256SUMS
D=$(mktemp -d)
python3.12 -B catalogs.py "$D/native" --list > "$D/workflows"
while read -r key workflow; do
    mkdir -p "$D/packets/$key"
    reana-client download -w "$workflow" -o "$D/packets/$key" trajectory.tar.gz
done < "$D/workflows"
python3.12 -B catalogs.py "$D/native" --unpack "$D/packets"
status=0
python3.12 -B ../full.py "$D/native" "$D/native/middle" > "$D/full.json" || status=$?
test "$status" = 1
gzip -dc ../full.json.gz | cmp - "$D/full.json"
python3.12 -B catalogs.py "$D/native" --stage "$D/positions"
python3.12 -B audit.py "$D/native" > "$D/ledger.json"
gzip -dc ledger.json.gz | cmp - "$D/ledger.json"
python3.12 -B events.py ledger.json.gz | cmp - events.tsv
python3.12 -B bridges.py "$D/native" ledger.json.gz | cmp - bridges.json
```

The packet reader checks both compressed and member hashes against
the archived receipts. The original full reader replays the twelve
clocks, snapshots and three-epoch Fourier analysis. Exit 1 denotes the
recorded physical failure. Compare bytes in the original environment.
A different math library can change floating-point output. Investigate
any difference before interpreting it. The diagnostic audit checks
the original decisions, registered overlaps, the synthetic evidence
and independent REANA output. It returns zero on agreement even with
the recorded failure. The 256³ diagnostic adds only its final snapshot
to this reduction. Its packet is checked in full during unpacking.

## Repeat the independent jobs

The workflow receipts in [controls](controls/) give each executed
argument vector, CPU and memory request, observed cgroup values,
image digest, exact source and output hashes and timestamps. Use the
image pinned by `IMAGE` in the repository's `scripts/reana_cases.py`
at f9f670a61 and verify its digest against the receipts. Use new workflow
names and a clean directory for every job. Set the four thread variables
above plus RAYON_NUM_THREADS to one. Stage the files listed by each
receipt's inputs under their basenames and verify their hashes before
execution. The original submission split large uploads into chunks
of at most 3,400,000 bytes after xz compression and verified every
reassembled file with sha256sum. Capture stdout and stderr together.

* Submit each method in [synth01.json](controls/synth01.json) and
  [bridge01.json](controls/bridge01.json) as a separate one-CPU,
  1 GiB REANA job, ready peers concurrently. Stage ledger.py and
  ../../../adaptive_overlap.py plus the appropriate test script.
  The three bridge jobs also use bridges.py. Run
  `python3 -B test_ledger.py Ledger.test_METHOD -v` or
  `python3 -B test_bridges.py Bridges.test_METHOD -v` for the
  corresponding method. Require one test and OK per job. Durations
  printed by unittest may differ.
* After the ledger methods pass, stage ledger.py, adaptive_overlap.py
  and the four files under `$D/positions` for one 4 GiB, one-CPU REANA
  job as in [square01.json](controls/square01.json). Each row is
  little-endian uint64 ID followed by three binary64 coordinates.
  Run `python3 -B ledger.py` and compare the resulting one-line JSON to
  [eps020.txt](controls/eps020.txt). A partition digest covers the
  ordered little-endian uint64 pairs (particle ID, group leader ID)
  including singletons. Each ledger digest covers the full two-way
  match records, membership and bin accounting, sorted compact JSON
  before adding case names and the original gate metadata.
* After the bridge methods pass, the last command above recomputes
  the two fixed-set link diagnostics using the native data.

Use the original receipts when replaying this archive. Reruns have
new workflow IDs and should be stored separately. SHA256SUMS covers
the diagnostic scripts, controls, outputs and the original reader,
comparison archive and provenance files. The uncompressed ledger
SHA-256 is `5245292de20becca8c2b75b46584c173d9a9854e4de278ae3ec332eab5997972`.
