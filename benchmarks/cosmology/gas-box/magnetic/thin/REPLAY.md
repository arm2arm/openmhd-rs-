# Reproducing the C2 local curl trial

Use the [diagnostic plan](DIAGNOSTICS.md) and [candidate decision](CANDIDATE.md).
These commands require the original archive for the full reduction.
All paths below are relative to the project root unless prefixed with
`$DATA`, an independent pilot staging directory. Raw files stay on Newton.
Run computations under Slurm, one task, one node, single-threaded BLAS
and OpenMP. Use Rust 1.101.0 (4fe83d837), Cargo.lock, default CPU and
workspace release profile (fat LTO, one codegen unit). Set
`RAYON_NUM_THREADS` to CPUs allocated to the step. The reduction used
Python 3.12 with NumPy 2.3.5, SciPy 1.16.3 and h5py 3.16.0.

## Read-only archive

* Source of the ungrouped catalogue is `opus-dm128-ics/particles.csv`,
  SHA-256 `47bf5ff4615bc96c91deba8f7d54ba794fc0b49187660829ed0c3f8a43969aca`.
  It is an input to grouping. There is no 128³ simulation here.
* For `native32`, copy `opus-magbox-070a8699/pilot-32` with the full
  history and a-*.bin, a-*.field and b-*.bin. For `arepo32`, use the
  dereferenced ics.hdf5 file and output/snap_000 through 011.hdf5
  side by side from `opus-arepo-magnetic/arepo-magnetic-32`.
  The two AREPO jobs were 614145 and 614146. Check every input digest
  against [baseline.json](baseline.json). The first epoch's AREPO entry
  represents the prescribed uniform seed on the initial native gas.
  The IC has no evolved gas field. The initial density comparison is
  diagnostic. The later twelve use actual AREPO snapshots.
* ../frozen.py and ../field.py are unchanged. The mass-weighted
  percentiles come from field.middle. AREPO output is quantized in
  ln(a), with MaxSizeTimestep = 0.005. Do not interpolate snapshots.
  The diagnostic validates the final frozen medians and counts and
  gas-bin counts and percentiles against Git. Energy error in the
  trace is output ΣV|b|²/2 divided by stored cell magnetic energy
  converted to seed units, minus one. The independent budget limit
  uses the printed cumulative growth, work and both heat terms.

```sh
D=benchmarks/cosmology/gas-box/magnetic/thin
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
python3.12 "$D/trace.py" "$DATA/native32" "$DATA/arepo32" "$DATA/baseline.json"
python3.12 "$D/replay.py"
```

The latter needs only the Git rows and the Python dependencies. It
checks reference failures, uses edges as keys even if a list is reordered,
rejects missing and malformed rows and replays checked-in decisions.

## Candidate

```sh
cargo fmt -p galaxy-sim --check
cargo clippy --locked --offline -p galaxy-sim --all-targets --all-features -- -D warnings
cargo build --offline --locked --release -p galaxy-sim --example cosmic-box --lib --test cosmic_magnetic
cargo test --offline --locked --release -p galaxy-sim --lib --test cosmic_magnetic --no-run
cargo test --offline --locked --release -p galaxy-sim --lib local_curl_and_affine_mean_update -- --nocapture
cargo test --offline --locked --release -p galaxy-sim --test cosmic_magnetic -- --nocapture --test-threads=1
```

Use a fresh output directory for each run. Keep the matching .field
with every .bin and retain the b-*.bin cell fields. The historical
carryA06 format selects the wide fit. The opt-in format carryA07
uses the same layout with the new fit. Check the source, catalogue
and executable digests before each evolution. Run only after the
controls pass, with 48 Rayon threads.

```sh
"$CARGO_TARGET_DIR/release/examples/cosmic-box" gas-magnetic "$DATA/particles.csv" 4 1 0.53 "$DATA/local32" 1e-14 --local-curl
python3.12 "$D/trace.py" "$DATA/local32" "$DATA/arepo32" "$DATA/local-trace.json" candidate
python3.12 "$D/decide.py" 32 "$DATA/local32" "$DATA/result-32.json"
```

Stop unless all registered coarse checks hold and admission is recorded.
The fine command, conditional on that decision, uses group 2, limit
4.8 hours and a fresh local64 folder. Pass 64, that directory, an
output path and the recorded result-32.json to decide.py.
Keep divergence separate for each code. For this solver
`magnetic::resolution::divergence` gives the velocity-style linear
gradient trace and arithmetic field flux through faces, reported as
Σ V h |div b| / Σ V |b|. AREPO supplies its own estimate.

After observing large peaks in the candidate history during the
evolution, add peak density and both weighted means as diagnostics,
without introducing a new gate. If the run terminates before the last
epoch, replace `candidate` in the trace command with `incomplete`.
This only accepts a prefix of fewer than 13 epochs, marks admission
false and does not compute endpoint checks. Never pass a partial
history to the admission step. The initial [baseline](baseline.json)
is at a8890a2e6 plus its reduction in 8bdf103b0, before the extra
diagnostic columns.
