# Reproducing the pressure-stop investigation

The [earlier instructions](../REPLAY.md) identify the archive, toolchain,
catalogue, reader packages, units, bin edges and weighting. Use the same
Rust 1.101.0 locked release profile. Run under pilot as [account redacted], one
Slurm task per job. Set RAYON_NUM_THREADS to the allocation and
OMP_NUM_THREADS, OPENBLAS_NUM_THREADS and MKL_NUM_THREADS to 1.
Set F to the absolute path of this directory and DATA to the pilot
data directory with native32, arepo32 and the preserved local32 from
8168. In these commands use separate writable scratch directories R
and M containing exports of the same clean Rust workspace at
25c466285035d64c9b2282d6bdf58d132b077ba0. Use independent Cargo
targets. No patch applies to an existing checkout.

## Rejected code and archived diagnostics

The snapshot reader reuses the 8168 code, equivalently reconstructed
as follows. The formatted probe in this directory is the one built in
8174. Use gas centres, original cell IDs (zero based within each
state), comoving seed units and volume-weighted RMS. Densities divide
cell mass per volume by total mass per box volume. The field reader
omits linear fallbacks and counts them. The solver's protective watch
includes them. The distinction does not affect the nine saved states
here. Between outputs the history reports the cumulative fallback count.
The rigid boost preserves offsets and uses the same relative geometry.
Its cross column is twice the volume inner product of the initial A
with its total change, divided by the initial squared norm. The probe
uses the stored unit √a times the comoving seed in code units.

```sh
cd "$DATA"
python3.12 "$F/history.py" > matched.txt
cd "$R"
git apply "$F/../local-curl.patch"
cp "$F/probe.rs" crates/galaxy-sim/examples/
cargo build --offline --locked --release -p galaxy-sim --example probe
cd "$DATA"
"$R/target/release/examples/probe" $(for f in local32/a-*.bin; do echo native32/${f#*/} "$f"; done) > probe.txt
cmp probe.txt "$F/probe.txt"
```

## Material trial

Use a fresh export. The only substitution in probe.rs selects the new
accessor. Restrict its inputs to the original archive. Both methods
are run on those same sites, with the original wide branch as control.
The alternative deliberately cannot resume carryA07.

```sh
cd "$M"
git apply --check "$F/material.patch"
git apply "$F/material.patch"
sed s/local_curl/material_curl/g "$F/probe.rs" > crates/galaxy-sim/examples/probe.rs
cargo fmt -p galaxy-sim --check
cargo clippy --locked --offline -p galaxy-sim --all-targets --all-features -- -D warnings
cargo build --locked --offline --release -p galaxy-sim --example cosmic-box --lib --test cosmic_magnetic --example probe
cargo test --locked --offline --release -p galaxy-sim --lib --test cosmic_magnetic --no-run
cargo test --locked --offline --release -p galaxy-sim --lib material_curl_and_affine_mean_update -- --nocapture
cargo test --locked --offline --release -p galaxy-sim --test cosmic_magnetic -- --nocapture --test-threads=1
cd "$DATA"
"$M/target/release/examples/probe" $(for f in local32/a-*.bin; do echo native32/${f#*/}; done) > material-boost.txt
python3.12 "$F/check_boost.py" material-boost.txt
```

Use the release executables printed by Cargo directly to avoid rebuilding.
In the recorded runs the targets were outside the trees at
$DATA/target and $DATA/material-target respectively. Each test with
a local boolean runs the original first, followed by the material gauge.
The gauge experiment is specific to the serial carried-field path.
It makes no claim about the separate vector-potential roadmap item.

## Recorded box invocation

The following describes the single admitted run. Do not reuse the output
directory. Verify both SHA-256 values against [the build](build-sha256.txt).
Use 48 Rayon threads. The seed, GROUP 4, target scale factor and time
budget arguments match 8168. Never resume after a failed gate.

```sh
cd "$DATA"
test ! -e material32
"$M/target/release/examples/cosmic-box" gas-magnetic particles.csv 4 1 0.53 material32 1e-14 --material-curl
```

In a disposable copy D of the thin/ analysis tree with the original
relative paths to its dependencies, replace only carryA07 with carryA08
in trace.py and decide.py. The independent tag applies to the material
trial alone. Verification of the state hash, units and gate logic stays
unchanged. Use four CPUs for the archive analysis.

```sh
cd "$DATA"
mkdir reduction
cp material32/history.tsv reduction/
python3.12 "$D/initial.py" native32/a-0.0156.bin material32/a-0.0156.bin reduction/initial.json
if test -f material32/a-1.0000.bin
then
    python3.12 "$D/trace.py" material32 arepo32 reduction/trace.json candidate
    python3.12 "$D/decide.py" 32 material32 reduction/result.json
else
    cp thin-mat32-8180.log reduction/stop.txt
    python3.12 "$D/trace.py" material32 arepo32 reduction/trace.json incomplete
fi
python3.12 "$F/audit.py" reduction
python3.12 "$D/replay.py"
```

The last two commands can use the small records in Git by omitting the
reduction argument and using the unmodified reader tree. The first
checks the material history, references and decision. The second keeps
the original failed limits and the rejected trial visible. The 64³
numbers come only from the preserved rows. The reported divergence
operators are the linear fit and arithmetic-face flux from the original
history, each aggregated as Σ V h |div b| / Σ V |b| with h = V^(1/3).
All density medians use the original logarithmic edges and mass weights.
The frozen comparator uses the original positive-volume dark sheet
and its own unweighted median.
