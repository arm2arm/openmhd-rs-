# Reproduce the sparse clock traces

## Selecting particle IDs in the box example

Build the serial `cosmology-box` example and add `--trace-ids 1868,9998,5580,21900`
immediately after `--block-step ETA MAXIMUM_BIN`. IDs are the unsigned
decimal counters from the input CSV. Supply each once. The
[example](../../../../../../crates/cosmology/examples/cosmology-box.rs)
writes its ordinary files unchanged and adds two CSVs.

* `block_trace.csv` contains one row per requested particle per PM step,
  ordered by step then ID. It records the actual dyadic bin, the two
  scale factors, comoving positions x, canonical momenta per unit mass
  q, synchronized total g and PM g at the two endpoints, and q just
  after the first and just before the second PM kick.
* `block_impulses.csv` records the change in q from the short-range
  kicks by step, particle ID and **executing pair bin**. Bin zero
  spans the PM interval. The faster particle sets a pair's clock.
  These rows sum the observed momentum differences at that bin over
  all its kicks. A fused pair of half kicks contributes once. They do
  not separate individual neighbours.

The library entry point is
[`ComovingSystem::block_step_to_traced`](../../../../../../crates/cosmology/src/block.rs).
It accepts full `ParticleId` values including the namespace and returns
the existing step report plus selected samples sorted by ID. Empty
selection disables tracing. Invalid or repeated IDs return an error
before the synchronized state changes. Trace storage grows with the
number of selected IDs and occupied bin range. This path is local to
the serial 3D block integrator.

## Offline checks

From this directory use Python 3.12.13. The small records include the
positions and q for 19 IDs at the three original epochs, 11 control
receipts, the case plans and every sparse output. The original snapshots
remain in their REANA archives.

```sh
set -eu
D=$(mktemp -d)
shasum -a 256 -c SHA256SUMS
python3.12 -B positions.py | cmp - links.tsv
python3.12 -B measure.py --table | cmp - steps.tsv
python3.12 -B measure.py --response | cmp - response.tsv
python3.12 -B measure.py --closing | cmp - closing.tsv
python3.12 -B chart.py | cmp - distances.svg
python3.12 -B measure.py > "$D/replay.json"
gzip -dc measurements.json.gz | cmp - "$D/replay.json"
```

[links.tsv](links.tsv) reports separation and its signed margin above
0.3125 comoving Mpc/h.
In [steps.tsv](steps.tsv) the columns after the bin are the assigned
width in ln a, the [opening and closing ratios](CLOSING.md), the norms of
the synchronized and PM starting forces,
the norms of the net short and PM changes in q, then the norm of the
net short change delivered by bins above the particle's own bin.
The last two columns compare with the corresponding coarse start in
comoving Mpc/h and km/s. Only the first PM step of each replay shares a
starting epoch with its coarse comparator. The clock labelled `fine`
halves the PM cap alone. Cases prefixed `a1` and `a2` restart the actual
histories. Cases prefixed `s1` and `s2` restart the **coarse** history
with another clock.

[response.tsv](response.tsv) gives norms of vector differences from
coarse after the same time on common input. The first is a minimum-image
distance in comoving Mpc/h. Remaining columns are in km/s for q, the
net short and PM impulses, and the short kicks from faster bins and the
assigned bin. A pair can move between these categories when the clock
changes. [closing.tsv](closing.tsv) gives each case's maximum closing
ratio, the corresponding opening ratio and the count of steps over one
at closing. The last column gives the halvings needed to fit that
maximum. The [comparison](CLOSING.md) was fixed at `64aad5ec2`.

## Restore the inputs

Use the [previous retrieval instructions](../matched-objects/REPLAY.md)
to populate `$D/native/full`. Set `$LATE` to the input CSV of the
[existing late controls](../SHORT.md), SHA-256
`01031636248e545b2330f3f7577eba82bfafeb94d5177d6a84e64066587cad5c`.
This separate late state is also in the
[fixed-length PM study](../../../late-force/physical/trajectories/RESULTS.md)
under `initial.csv.part*` in each trajectory workflow. Concatenate
the numbered parts and decompress their XZ stream. The following
commands read the archives without running a solver.

```sh
python3.12 -B positions.py --native "$D/native/full" > "$D/positions.json"
gzip -dc positions.json.gz | cmp - "$D/positions.json"
python3.12 -B stage.py "$D/native/full" "$LATE" "$D/staged"
python3.12 -B measure.py --staged "$D/staged" > "$D/replay.json"
gzip -dc measurements.json.gz | cmp - "$D/replay.json"
```

The packet holds the shared mass and all binary64 positions and
canonical momenta in increasing ID order, little endian. Rebuilding
the CSV from the packet is required to reproduce the original bytes,
including every peculiar velocity and all IDs, before integrating.

## REANA

The [scope](PROTOCOL.md) was fixed at `ec14b0eeb`. The solver revision
is `56b433be8` and the case wrapper is `4bf6e9fb5`. The x86-64 Linux
build used rustc 1.101.0, LTO disabled and 16 release codegen units.
On a compatible build host use the package's locked dependencies.

```sh
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo build --locked --release -p cosmology --example cosmology-box
cargo test --locked --release -p cosmology --lib --example cosmology-box --no-run
```

Use the recorded image digest, one independent concurrent workflow
per ready case and a fresh workspace for each. Run the exact selected
[control methods](controls.json) on their release harnesses first.
Require all to pass. Use one CPU, one thread and 2 GiB for these tests.
For trajectory workflows stage the compiled example as `solver`,
[case.py](case.py), [packet.py](packet.py) and the original
[adaptive_run.py](../../../adaptive_run.py). For each key K use
`$D/staged/K.json` as `plan.json` and its named packet as `packed.bin`.
Use eight CPUs and Rayon threads, one BLAS and OpenMP thread, and
20 GiB. Run `timeout 960 python3 -B case.py` and keep stdout, stderr,
input hashes and `trace.json.gz`. The wrapper limits the solver
itself to 900 seconds.

Require exact reproduction of all five ordinary files for each of the
[four late controls](late.json) before starting the [14 short
windows](windows.json). The clock verification for the eight original
intervals allows only the restart's step number and extra opening PM
evaluation to differ from the original history. New builds and runs
have their own hashes, receipts and timestamps. Do not overwrite
the stored measurements.

Interrupted control and trajectory uploads resumed in their original
unstarted workflows. Every run number is one. The receipts report
`nproc` of one with the OpenMP limit, and `cpu.max` of `max 100000`.
The resource requests and Rayon setting alone do not measure speedup.
