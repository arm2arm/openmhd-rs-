# Repeating the wind and pressure comparison

Use REANA for builds, tests and numerical work. All inputs are public
controls. The large gas snapshots live in the recorded REANA workspaces.
Neither the rate table for a physical UV background nor a new long
evolution is needed to repeat these controls.

## Rust source

Build the [example](../../../../../crates/galaxy-ism/examples/uv-response.rs)
at the current build revision in [the receipts](evidence/receipts.json).
The first build required two formatting changes. The corrected build
passed workspace formatting and Clippy on all targets and features,
91 galaxy-ism tests and two tests of the example. With locked offline
dependencies run

```sh
cargo fmt --all -- --check
cargo clippy --locked --offline --workspace --all-targets --all-features
cargo test --locked --offline -p galaxy-ism --example uv-response
cargo test --locked --offline -p galaxy-ism
cargo build --release --locked --offline -p galaxy-ism --example uv-response
```

The example accepts a row index followed by gas mass, cold mass,
metal mass, thermal energy and volume in SI units. Empty input prints
the six thresholds. The example uses the wind model only to partition
feedback energy. Gross formation and return use the smooth source.

## One job per checkpoint

Use the saved case's `parent` object as `parent.json` with sorted
keys, two-space indentation and a trailing newline. Stage its verified
original `box/restart.bin` read-only as `state.bin`. Supply
[response.py](response.py), [the protocol](PROTOCOL.md),
[compare.py](../compare.py), [reference.py](../../reference/reference.py),
the gzip-compressed executable as `solver.gz` and the corresponding
`build.json`. Use the original build record or generate a new record
with command exit statuses, a finished status and raw and compressed
solver SHA-256 digests as consumed by the reader. Include the build
revision in any new record.

Serialize the `inputs` mapping from the report to `inputs.json` with
the same JSON convention. Recompute the file digests for a new build.
Run `timeout 900 python3 -Bu response.py SHA` with the digest of
`inputs.json`. Use one thread per library. Verify the printed digest
against the worker's `result.json`. Keep the original result bytes.
The archived reports include the original gas page checksum, all
selected cell inputs and the full response at each subdivision.

The twelve numbers for each cell in `levels.*.rows` are gross mass,
locked mass and stellar metals in kg, cooling, heating and wind
credit in J, accepted and refused internal step counts, then final
gas, clouds and gas metals in kg and heat in J. Aggregate masses are
in 10¹⁰ solar masses/h, h = 0.678. The total gas and cloud masses
refer to the selected union of cells. Eligibility is recounted
separately for every treatment.

## Recheck the results without checkpoint access

In a fresh REANA directory stage [reduce.py](reduce.py),
[receipts.json](evidence/receipts.json), and the five reports
[zero](evidence/zero.json), [public](evidence/public.json),
[fine](evidence/fine.json), [resume](evidence/resume.json) and
[low-direct](evidence/low-direct.json) using their original basenames.
Run `python3 -Bu reduce.py` and compare the resulting digest to the
[summary receipt](evidence/reduction.json). Rename the output to
`summary.json` in a new job containing the five reports, the reducer
and [attribution.py](attribution.py). Run `python3 -Bu attribution.py`
and check the [attribution receipt](evidence/attribution-receipt.json).
Both reductions used one CPU, 2 GiB and a 900 s limit. They verify the
small reports. The source evolution and full gas hashes require the
checkpoint jobs above.
