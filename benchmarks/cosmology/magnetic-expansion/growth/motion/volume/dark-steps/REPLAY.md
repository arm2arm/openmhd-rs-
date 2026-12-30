# Replay the expanding magnetic volume with particle time bins

## Run the reference

The [expanding guide](../../../../../../../crates/cosmology/examples/expanding-guide.rs)
accepts a short-pair clock **before** the volume grid switch. Use a
fresh REANA workspace and the locked x86-64 Linux release example as
`solver`. For the first adaptive warm trajectory, run the following
command there.

```sh
./solver --dark-adaptive 1.9e-8 8 --planes-volume warm-guide 8 32
```

Omit `--dark-adaptive 1.9e-8 8` for the synchronized reference.
Use `--dark-uniform 0` for the common-clock check of the split
or `--dark-uniform 5` for 32 short intervals per parent interval.
Both switches are optional and cannot be combined. Either one requires
a volume grid. Both the fixed and moving volume switches accept the
clock. The archived runs use only the moving `--planes-volume` geometry.

The dark particles still share one endpoint force and one catalogue
with the expanding calculation. Their opening acceleration includes
the gas, dark PM and short forces. The PM and gas contributions are
retained before adding the short force to the output catalogue. The
dark-only call to
[`ParticleMesh::advance_short_blocks`](../../../../../../../crates/cosmology/src/block/component.rs)
takes the sorted particles **after** the slow opening kick, their
full synchronized accelerations in the same order, a pair of scale
factors, the cosmology and clock. Apply the remaining slow kick to
the returned particles after recomputing the endpoint fields. The
short call does not check the total cosmological mass because other
species hold part of that budget. The driver checks species masses
and projects the entire gas contribution separately.

The [driver](../../../../../../../crates/cosmology/examples/expanding_guide/clock.rs)
keeps the previous synchronized state for rollback. Serialization
is allowed only at these boundaries. Checkpoints bind clock type and
parameters in addition to the prior gas, particle and expansion data.
The example restores a second system halfway through and advances it
in lockstep to the end. Every subsequent native checkpoint must match
byte for byte and the saved step and short-clock diagnostics must agree.
No unfinished short pair kicks are stored. No separate CLI restart file
is emitted by this reference.

## Read the output

The original [volume diagnostics](../RESULTS.md) remain. With a
short clock enabled, five additional record types are present.

| Record | Content |
| --- | --- |
| `SHORT_CLOCK` | Uniform bin or adaptive η and depth |
| `SHORT` | Parent step, outer dark work, short kinetic change, sum of absolute short work discrepancies |
| `RATES` | Step and one unsigned byte per particle in hexadecimal, sorted by ID |
| `FORCES` | Step and norm of full synchronized opening g for each particle in the same order |
| `LEVEL` | Step, bin, owned particles, scheduled pair half kicks, kinetic change, force work, absolute work, sum of absolute discrepancies, peak net force and summed norm of momentum residuals |

Kicks act on specific canonical momentum q = a v. For each applied
impulse with time factor K and acceleration g, the checker in the
solver compares m(|q₁|² − |q₀|²)/2 to m K g·(q₀+q₁)/2. Both terms
use the actual particle momenta on either side of the impulse.
The recursive KDK solver may combine two half kicks at the same
geometry. Their scheduled multiplicity counts twice. Measured work
uses the actual combined impulse.

## Inspect the archive

Run the following checks from this directory using CPython 3.12.13.
The standard library suffices. They read previously measured data and
do not launch a new evolution.

```sh
set -eu
D=$(mktemp -d)
shasum -a 256 -c SHA256SUMS
python3.12 -B study.py --preflight > "$D/preflight.json"
python3.12 -B study.py > "$D/full.json"
gzip -dc summary.json.gz | cmp - "$D/full.json"
for file in state work changes levels
do
    python3.12 -B tables.py "$file" | cmp - "$file.tsv"
done
```

[study.py](study.py) authenticates the solver hashes, test names,
input receipts and trajectory bytes. The two ordinary trajectories
must reproduce the [archived volume calculation](../rows/provenance.json)
apart from the build-specific restart fingerprints. Each new trajectory
reuses the [volume reader](../review.py), including its independent
gas-volume force and potential quadrature. The additional clock reader
computes each allowed dyadic rate directly in Einstein–de Sitter units.
It checks each dark acceleration norm against the independently stored
components at the plane positions. The endpoint comparison uses
periodic minimum images, gas momentum divided by current cell mass,
particle q, g and the stored starred magnetic field.

## Regenerate the jobs

The [protocol](PROTOCOL.md) was fixed at `73d0219ae`. Solver source
is `1547374ea`. Use the Rust 2024 workspace with rustc 1.101.0, locked
dependencies and an x86-64 Linux target. Build from the repository root.

```sh
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo fmt --all -- --check
cargo clippy --locked -p cosmology --all-targets --all-features -- -D warnings
cargo build --locked --release -p cosmology --example expanding-guide
cargo test --locked --release -p cosmology --example expanding-guide --lib --no-run
```

Use one REANA workflow per case in the image recorded by digest
in [controls.json](controls.json). Use one CPU, one Rayon worker,
one Rust test thread, one OpenMP and BLAS thread, and 2 GiB.
Run independent ready cases concurrently. Use the exact test arguments
with the appropriate release harness for each of the 14 controls.
Stage the release example as `solver` in later phases.

Use [plan.py](plan.py) for the exact commands. First launch the four
`specs(True)` controls after the Rust checks pass. Preserve the output
streams byte for byte, the workflow receipts and their hashes. Use a
separate scratch copy for fresh records. Use the preflight reduction
on those records before launching the ten `specs(False)` runs. Respect
the [same limits](PROTOCOL.md) and stop on a failed prerequisite.
Preserve every failed attempt. Each control timeout is 240 seconds,
each trajectory timeout 900 seconds.

## Inspect the equal-width controls

The six [supplemental trajectories](matched.json) were registered
at `c1838b489` after the original measurements passed. The inputs
in [schedule.py](schedule.py) hold the finest short drift count
fixed and use uniform bins 2, 3 and 4. Apply the same preconditions,
resources and independent REANA workflow policy as above.

```sh
python3.12 -B matched.py > "$D/matched.json"
gzip -dc matched-summary.json.gz | cmp - "$D/matched.json"
python3.12 -B matched.py --table | cmp - matched.tsv
python3.12 -B clock_plot.py | cmp - bins.svg
```

[matched.py](matched.py) also checks the initial reduction and
compares both species against the uniform bin 5 reference.
[levels.tsv](levels.tsv) lists active intervals, signed work and
absolute work per pair clock. Absolute particle work is summed
before cancellation between particles. Absolute interval work
uses each bin's net signed contribution over one parent step.
