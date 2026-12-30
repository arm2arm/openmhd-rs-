# Reproducing the paired analysis

Use Python 3.9+ from this directory. The reduced archives are in Git.
Reanalysis of these outputs needs no solver or network access.
The 43 launch records reconstructed all 249 originally staged
files byte for byte, including scripts, compressed inputs and YAML.

```sh
shasum -a 256 -c OUTPUTS.sha256
python3 -B recipes.py
python3 -B sheet.py sheet | diff -u sheet.json -
python3 -B vertical.py | diff -u results.json -
python3 -B tails.py | diff -u tails.json -
python3 -B exterior.py | diff -u exterior.json -
python3 -B guard/compare.py --originals | diff -u guard/originals.json -
python3 -B guard/compare.py | diff -u guard/comparison.json -
# The two conditional captures are known mismatches. The comparison exits 1.
python3 -B guard/five.py --captures | diff -u guard/five-captures.json -
```

These commands check reproducibility. A zero diff retains every failed
physics check. For the incomplete matrix, null denotes an unavailable
measurement. The original, undeduplicated comparison-only history with
a backward time jump is retained. The [first independent calculation](first.txt)
used the rounded layer table and integrated each pair of successive
0.1-spaced history stresses. The final reduction uses the recovered
pictures and unrounded width estimates. Last digits will differ.
To redraw the figure from these archives use
`MPLBACKEND=Agg python3 -B figure.py` with NumPy 2.0.2 and
Matplotlib 3.9.4. This overwrites width.png.

The original pictures, restart binaries and density maps are external.
To rebuild [the picture reduction](pictures.py) use NumPy (here 2.0.2),
with the 26 files snap-0025.bin through snap-0050.bin in each of
RAW/D and RAW/W, and D.restart and W.restart directly in RAW. Input
hashes are inside pictures.json.gz. Use the same Python/zlib versions
for compressed byte identity or compare decompressed JSON numerically.
The D files come from the original 91b1f896 solver, W from 78d5769c
after resuming at 27. The time-100 input hashes are those verified for
the [disc sections](../../../paper/final/figures/make_voronoi.py).
MAPS refers to 17 map-NNNN.bin files from 0200 to 0600 at spacing 25
in the γ = 5/3, τ = 50, 256² seed-1 run at 533b933fe. The separate
map audit embeds their individual digests in [map_q.json](map_q.json).

```sh
python3 -B pictures.py "$RAW" "$SCRATCH/rebuilt-pictures.json.gz"
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 \
  python3 -B exterior.py "$RAW" > "$SCRATCH/modes.json"
python3 -B map_q.py "$MAPS" sheet/533b933f/runs/53-50-256-1/history.tsv.gz | diff -u map_q.json -
```

To repeat the published judge for the original 256² series use NumPy 2 and
a fresh scratch directory. The original judge prints pair failures
separately from single-history checks.

```sh
mkdir "$SCRATCH/hydro"
for case in 2-10-256-1 2-20-256-1 2-50-256-1 53-20-256-1 53-50-256-1 2-20-256-2 2-20-256-3
do
  mkdir "$SCRATCH/hydro/$case"
  gzip -dc "sheet/533b933f/runs/$case/history.tsv.gz" > "$SCRATCH/hydro/$case/history.tsv"
done
python3 -B ../sheet-turbulence/judge.py "$SCRATCH/original.json" "$SCRATCH"/hydro/*
```

## Builds

Use Rust 1.101.0 (4fe83d837), locked offline dependencies and clean
scratch directories. From the repository root archive each revision
as `git archive --format=tar.gz REV Cargo.toml Cargo.lock rust-toolchain.toml apps crates`.
Run the following inside each extracted archive for the relevant
package and example. The two disc builds used Linux x86_64, 8 build
cores, 16 GiB, single-threaded BLAS and OpenMP. The test command
only builds a harness.

```sh
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
cargo fmt --all -- --check
cargo clippy --locked --offline --all-features -p galaxy-sim --example disc -- -D warnings
cargo build --locked --offline --release -p galaxy-sim --example disc
cargo test --locked --offline --release --no-run -p galaxy-sim --example disc
```

| Build job | Source | Archive SHA-256 |
|---|---|---|
| 612821, verified observer used here | 1ffc5b2a5a47d001bba1ec9edf9acabb2a3a20d4 | 84af9563ddb153a59902ca22101687b42e9a72f45c069b9c51a02aef0b019be0 |
| 613866, static checks and compilation only | f9f670a61e52c42c50f972bd5da3ab71e68dae15 | ca94d581de58e483d861e1d8810b3aa27c67d9b41bbc12fc710222d0c0e9fc5e |
| Guard control, local cross-build | 1705bdaecbaed51407890f6dbc53761f867c5e24 | 634e5173ed14b779e7da42ab588763ffdf3dfb30fcf5492b82476b5ab3939d24 |

Executable and harness SHA-256 in that order:

```text
612821  f380410ee8cb656920d91e6627acd7a73d32d2f7f0508d680872588ead66ca9c
612821  2d44320aa114a1ff073f2618349c6fa944f4d1ed72cf3e45b29874feeb95937f
613866  49cb93814e014b4e8093a13c32b32c7778a85d552202ae8559d8da5db02511ab
613866  8062643500b7aa19d8ac2bd23a8df1c8bd4a4d97f5a87a55c0ab8c922dd03004
```

For the guard controls use the 1705bdaec archive. Copy
[decision.rs](guard/decision.rs) to crates/mhd-vector-pot/examples.
Use an unchanged tree for the conditional build. For the second,
apply only `patch -p1 < "$STUDY/guard/unconditional.patch"` in
that archive. For each, save both executables before changing the tree.

```sh
cargo fmt --all -- --check
for name in sheet-turbulence decision
do
  cargo clippy --locked --offline --target x86_64-unknown-linux-gnu -p mhd-vector-pot --example "$name" -- -D warnings
  cargo build --locked --offline --release --target x86_64-unknown-linux-gnu -p mhd-vector-pot --example "$name"
done
```

The measured guard builds cross-compiled from aarch64-apple-darwin
with six build jobs, the Rust toolchain's rust-lld in GNU mode
(`-C linker-flavor=ld.lld`), GCC 9.4.0 startup objects and glibc
2.28 link libraries. The shearing.rs SHA-256 changes from
`672dd66b3e385214ffbc5655159064e4d40486f9299789eb18788c02cd79b26d`
to `a71262fa193e091b7941e244501a68fdd9fe4b097a4bbf8bdcbb012a6a606a09`.
A native Linux build can have a different digest. Never transfer sheet
checkpoints between builds. All programs ran on REANA, including
the probes. Neither a workspace test run nor a workspace-wide
all-feature Clippy run is claimed.

## REANA

The JSON lists in [logs](logs) and [guard/logs](guard/logs) give
workflow names including run numbers, commands, CPU and thread counts,
memory, image digest, input, launch script and output SHA-256, UTC times
and observed machine limits. For the five Rust observer logs, one final
blank line was removed on publication. Both digests are recorded.
The third resource line is cgroup cpu.max. The second reports nproc
with OMP_NUM_THREADS=1. Neither gives the number of physical cores.
The restart captures add the inherited process affinity count and
effective cpuset when available. They do not measure scaling or pinning.

To reconstruct the exact packages put the original disc solver and
harness, guard executables, D/W restarts and the stopped parent
restart.bin files in a directory with each
file named by its 64-digit SHA-256. Then use
`python3 -B recipes.py --package "$NEW" "$HASHED_INPUTS"`.
This writes one workflow directory per measurement. It does not submit
anything. The image reference comes from scripts/reana_cases.py and must
match the recorded digest. Use `reana-client run -w FRESH_NAME -o CACHE=off`
from each case directory with an independent fresh name, one workflow
per case, ready cases concurrent. For a rebuilt binary with a different
digest issue a new launch record before use. Never edit the original
receipts or overwrite the archives.

* First run pre, rust, vertical, audit, maps, ext1 and both guard decision
  probes as independent controls. Inspect progress and receipt, checking
  exit status, exactly one named test where applicable, the three
  decision rows per guard and input and output hashes.
* Only successful observer and capture preflight permits the six disc
  cases. Only the two successful decisions permit the four guard
  prefixes. Both restrictions apply to a repeat. The two incomplete
  uploads in this record (vertical rows and saved-40-5) were completed
  before starting the same original workflows. No duplicate workflow ran.
* For disc and guard captures progress is JSON containing the native
  history and solver output. Check the inner completion status and the
  registered endpoints as well as REANA status. A failed physics criterion
  must remain visible even if the command succeeded.

### Guard continuations

Follow [the runtime amendment](guard/EXTENSION.md) only for stopped
prefixes. The original receipts and their logs stay in [guard/logs](guard/logs)
with their original names. Stage inputs include the verified parent JSON
and its history bytes, unmodified solver, complete restart.bin, sheet.py,
resume.py and checkpoints.py. The packaging script recovers the first
two directly from the logs. The original binary checkpoints remain
outside Git. To repeat the original receipt audit, download run/restart.bin
and run/history.tsv from each of the four original REANA workflows to
`$STATE/conditional2/run`, `$STATE/unconditional2/run`,
`$STATE/conditional53/run` and `$STATE/unconditional53/run` respectively.
For example, from a client configured for the original workflows use

```sh
reana-client download -w dct29r1-gr1c2-conditional2.1 -o "$STATE/conditional2" run/restart.bin run/history.tsv
python3 -B guard/checkpoints.py "$STATE" | diff -u guard/checkpoints.json -
```

The second command requires all four downloads. An independent second
download of each parent is recorded in [retrievals.json](guard/retrievals.json).
Compare the two copies with cmp, including the final 32 bytes, and verify
each history byte against the capture. The driver places two little-endian
u64 counters, a binary64 next step and a u64 hold count after the
checksummed state. The outer digest covers all four. Before continuing
require finite 0 < dt ≤ 1/64 and hold count ≤ 31, the source bounds.
For a stop between output times require increasing steps, no decrease
in halvings and at most 13 halvings per step since the last row, from
the driver's rejection cutoff of 1/4096 of the cap. On a row require
exact counts. Never infer the count of halvings from elapsed time.

For each stopped case require an independent zero-step **pre** run
before its matching **cont** run. The two use identical input bytes
including the solver and saved state. Do not reuse stale receipts if
the checkpoint digest changes in a new run. The preflight sets the
end to the exact saved time. Its history and full checkpoint digest
must remain unchanged, and the solver must report the same counters.
The continuation restores the original end and must retain the complete
history prefix byte for byte. Ignore only the wall clock in cross-run
comparisons, since it restarts at zero in each process.

## Read-only comparison of five restored histories

The [independent checker](guard/five.py) uses the [frozen comparison
rules](guard/FIVE.md). For new data use these commands from this
directory, with a scratch output path.

```sh
python3 -B guard/five.py "$RESTORED_ROOT" --reference "$REFERENCE_ROOT" > "$SCRATCH/five.json"
```

Both roots contain subdirectories such as 53-20-512-1 with a
history.tsv or history.tsv.gz file. The reference defaults to
sheet/533b933f/runs and uncompressed bytes must match its hashes.
Prefer a stable copy or retry an incomplete final line. The input
ends and counts including time zero are as follows.

| γ, τ | End | Rows | Steps | Halvings |
|---|---:|---:|---:|---:|
| 2, 10 | 116.25 | 466 | 72094 | 724 |
| 2, 20 | 117 | 469 | 72518 | 1458 |
| 2, 50 | 129.75 | 520 | 72427 | 1951 |
| 5/3, 20 | 138.25 | 554 | 72300 | 1448 |
| 5/3, 50 | 128.5 | 515 | 70722 | 1931 |

Exit 0 means every reference was covered with the specified
print-level agreement and physical checks. Exit 1 indicates a
disagreement or invalid input. Exit 2 indicates missing or short
candidates with no detected failure. No exit code qualifies
saturation. The [saved comparison](guard/five-captures.json)
uses only the four observed τ = 20 REANA prefixes. Both restored
results are incomplete. They have no hard split. The conditional
ones first disagree at lines 35 and 36. No full restored history
was measured here.
