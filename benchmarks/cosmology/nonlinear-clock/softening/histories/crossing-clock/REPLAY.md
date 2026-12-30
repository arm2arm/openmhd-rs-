# Replay the combined clock and its cost comparison

The [scope](PROTOCOL.md) was fixed at `1ed53cd73`. The [implementation](../../../../../../crates/cosmology/src/block/crossing.rs)
is in `fbe9ee846`. The four trajectory plans and the REANA case
wrapper were fixed at `a85986d74`.

## Opt-in interface

The library method `ComovingSystem::block_step_to_crossing(end, eta, maximum_bin, ids)`
returns the block work, the usual optional sparse samples and a
`CrossingReport`. Pass an empty slice to disable samples. This method
works with **direct Gaussian split** forces. Tree and PM-only methods
are outside this experiment. The ordinary block methods keep their
existing interface. The example uses these options in order.

```sh
cosmology-box --threads 8 --gaussian-split-tsc 0.02 \
    --block-step 0.00125 12 --delay-crossings --trace-ids 1868,9998 \
    INPUT 100 512 0.308 100 43.0187083681447 INITIAL_A 0.00125 EPOCHS OUTPUT
```

Omit `--trace-ids` and its values to disable samples. `INPUT`,
`INITIAL_A`, `EPOCHS` and `OUTPUT` denote the usual input CSV, starting
scale factor, output scale factor file and new directory. In the box
example the output `configuration.txt` records the opt-in rule.
`crossings.csv` includes the PM step index, whether a previous opening
could be compared, counts of slowing pairs crossing inward and outward,
time in nanoseconds for preparation, and the changed particles in
system order. Each change gives the ID counter, proposed bin and held
bin, separated by colons. A vertical bar separates entries.

The rule compares nearest-image endpoint distances with ε. It cannot
see an excursion returning to the same side inside one PM interval.
For a slowing crossing, keep the old bin of every previously fastest
member, once per particle. The retained bin applies to all of its
interactions. Pair ownership, reciprocal kicks and force calculation
are unchanged. A subsequent delay must follow from a new ordinary
proposal change. The previous applied bins do not propagate.

The method retains an opening short-range index and one byte per
particle for the **proposed** bins. The system keeps its usual current
endpoint index. The old and current indices share storage when there
is no drift. Opening widths in ln a are compared with a tolerance of
64 binary64 machine epsilons times the larger of one and the current
width. A different width, η, maximum bin, ordinary or global step
breaks the comparison. A rejected step keeps the last successful
opening. A restart from a particle CSV has no prior opening. Exact
continuation of an uninterrupted run with this option would require
saving opening history or replaying the previous interval.

## Inspect the archive

Use CPython 3.12.13 from this directory. The standard library suffices
for the retained data. The reader verifies control, input and output
digests, original ordinary traces, independently reconstructed masks
and the selected roster. It compares all 28 pairs, both direction
cohorts and the whole cube, with η/64 at the same PM endpoints.
The [table](scores.tsv) gives minimum-image position differences in
comoving pc/h and specific canonical momentum differences in km/s.
Ratios divide by the ordinary result on the same particles.
The compressed summary includes every pair, including exclusions.

```sh
set -eu
D=$(mktemp -d)
shasum -a 256 -c SHA256SUMS
python3.12 -B compare.py --table | cmp - scores.tsv
python3.12 -B effect.py | cmp - effect.svg
python3.12 -B compare.py > "$D/summary.json"
gzip -dc summary.json.gz | cmp - "$D/summary.json"
```

## Recover all particles

Follow the [one-direction retrieval](../approaches/REPLAY.md) into
`$D/previous` for the older comparison. Use an authenticated REANA
client for each key in [baselines.json](baselines.json) and
[interventions.json](interventions.json). Download each `end.bin` from
the workflow given by `name` into `$D/current/end/KEY/`. The solver
wrapper verifies that each packed endpoint reconstructs a byte-identical
native CSV including IDs, masses, positions, peculiar velocities and q.
The reader checks the SHA-256 of every packet and sparse endpoint.
Use NumPy 2.6.0 for the full-box reductions.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python3.12 -B compare.py --native "$D/previous" "$D/current" > "$D/endpoints.json"
gzip -dc endpoints.json.gz | cmp - "$D/endpoints.json"
```

The [retained reductions](endpoints.json.gz) hold the six values for
each crossing participant, each full-box RMS and counts of individual
particles whose residual norm improved, worsened or stayed equal to
binary64 precision. There is no tolerance for these descriptive counts.
The exploratory decomposition also retains the median absolute change
in each norm and the decrease in summed squared residuals for all
crossing participants and for the rest. Use the participant decrease
divided by the sum of both decreases for its share of the total.

## Rerun on REANA

From a checkout with the solver revision above, build for x86-64 Linux
with locked dependencies. The recorded build used rustc 1.101.0.

```sh
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo fmt --all -- --check
cargo clippy --locked -p cosmology --all-targets --all-features
cargo build --locked --release -p cosmology --example cosmology-box
cargo test --locked --release -p cosmology --lib --example cosmology-box --no-run
```

From the archive directory create the four plans with
`python3.12 -B schedule.py "$D/plans"`. Restore the two input packets
`a1-coarse.bin` and `a2-coarse.bin` using the
[original trajectory instructions](../link-traces/REPLAY.md).
Use the recorded image digest, fresh workspaces and concurrent
independent REANA workflows. First require all eight
[control methods](controls.json) to pass using their release test
harnesses, one CPU and thread, 2 GiB and the recorded exact arguments.

Then run the two refresh plans in parallel and require every matching
digest before starting both combined cases. Each trajectory workspace
requires the release example as executable `solver`, the chosen
`$D/plans/KEY.json` as `plan.json`, its packet as `packed.bin`,
[measure_clock.py](measure_clock.py), [case.py](../link-traces/case.py),
[packet.py](../link-traces/packet.py) and
[adaptive_run.py](../../../adaptive_run.py) at their base names.
Request eight CPUs, eight Rayon workers, one thread for OpenMP and
BLAS, and 20 GiB. Run `timeout 960 python3 -B measure_clock.py`.
The solver subprocess limit is 900 seconds. Preserve input and output
hashes, stdout, receipts, `trace.json.gz` and `end.bin` separately
for each workflow. Times and the trace digest containing preparation
times can change. Compare numerical records separately from timing.
