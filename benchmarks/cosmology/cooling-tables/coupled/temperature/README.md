# Direct H/He temperature from a gas stream

The [reader](temperature.rs) recovers the single-phase ionization
equilibrium temperature from **proper mass density in kg/m³** and
**specific thermal energy in J/kg**. The gas model is the unmodified
[primordial solver](../../../../../crates/galaxy-ism/src/cooling.rs)
and [radiation history](../../../../../crates/galaxy-ism/src/radiation.rs)
at `798447dc4`. This is a common direct diagnostic for comparing
temperature estimates across runs. It is independent of cooling table
interpolation and does not change the simulation.

## Use on a Linux worker

Choose the original scale factor a, with 0 < a ≤ 1. The accepted
profiles are `zero` and `synthetic`. The latter uses
`Background::synthetic(0.05)` and is dark through a = 0.1. Both use
`Primordial::with_cold_gas` and `with_hot_gas` for the extended 0.01 to
10¹⁰ K model. No rate files are needed.

```sh
set -eu
gzip -dc temperature.gz > temperature
chmod +x temperature
./temperature synthetic 0.2 < pairs.f64le > kelvin.f64le 2> temperature.json
```

Use `./temperature zero 0.2` for the zero-UV control. Input contains
only pairs of little-endian binary64 values in (ρ,u) order. Output
contains only one little-endian binary64 T in kelvin per pair in the
same order. No headers or padding. Streaming uses bounded memory.
A success emits one JSON object on stderr with profile, a, count, model,
radiation identity and SHA-256 digests of the input and output byte
streams. Require exit status zero **before using any output**. A failed
command can leave a valid prefix and an error in the metadata file.

For the C3 box let M and L be the kg and metres per box mass and
length unit from `StarConfig`. For ordinary gas of box mass m, comoving
volume V and kinetic-subtracted supercomoving thermal energy Q, use
`ρ = m M / [V (a L)³]` and `u = 10⁶ Q / (m a²)`. Exclude bulk kinetic,
magnetic and gravitational energies. For a two-phase gas element,
subtract the cloud mass and its assigned thermal energy before forming
the hot specific energy and hot density in the same cell volume.
Report the phase selection. A mixed cell average has no unique
physical temperature. This H/He diagnostic includes no metal
contribution to the molecular weight.

## Build and verification

[Protocol](PROTOCOL.md) · [Build plan](plan.json) ·
[Worker and case receipts](evidence.json) · [Independent controls](check.py)

Use overlay source commit `d0717b47b` with the exact base
`798447dc40f4033c042206c1ff606581ae4f1fc2`. With the locked registry
archives present, the [staging command](stage.py) reads Git objects and
writes uncompressed input parts. It never invokes a compiler. Submit
a new workflow name on a repeat.

```sh
d=benchmarks/cosmology/cooling-tables/coupled/temperature
python3 -B "$d/stage.py" results/temperature-reader
cd results/temperature-reader
reana-client run -w "$(cat intent)-repeat" -o CACHE=off
```

The [REANA worker](build.py) places only the example at
`crates/galaxy-ism/examples/temperature.rs` in its temporary solver
tree. It checks pinned inputs, formats the example, checks formatting
and strict Clippy, builds a release binary and verifies gzip round trip.
The executable targets Linux x86-64. The build request is four CPUs
and 16 GiB. Rust 1.101.0 uses 16 codegen units and LTO off.

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| `temperature.gz` | 266,417 | `4e1e1a1388b8e6b500efc2a0dbff02b2eba10f17ce0ab6e3d5f3d5f323f86785` |
| `temperature` | 616,040 | `78c4aeaa7b97f4cd40e3ac6683ac9e3ff26dd30d34261c4cbe78f8e5347b0efe` |

These are the hashes of the verified build. Recheck the new build
receipt before any reuse. With control source `5e8c6b352`, stage
`check.py` and the verified `temperature.gz` on each worker. In each
workflow verify the compressed and expanded hashes, then run
`python3 -B check.py CASE` with one case from the protocol. Use one
CPU, one thread and 2 GiB and submit all independent jobs together.
The case source uses standard-library decimal arithmetic for the
forward caloric relation and charge balance. It never calls the Rust
energy function to create its known-temperature inputs.

## Recorded checks

The single release build passed worker formatting, strict Clippy and
gzip round-trip checks. The independent forward oracle agreed at 80
and 100 decimal digits well inside its 10⁻²⁰ relative limit.

| Control at fixed a | Known T (K) | Relative error |
| --- | ---: | ---: |
| Zero UV, a = 0.2 | 100 | 4.44 × 10⁻¹⁶ |
| Zero UV, a = 0.2 | 14,000 | 0 |
| Zero UV, a = 0.5 | 10⁹ | 6.66 × 10⁻¹⁶ |
| Synthetic dark endpoint, a = 0.1 | 14,000 | 0 |
| Synthetic, a = 0.2 | 14,000 | 0 |
| Synthetic, a = 0.5 | 45,000 | 3.33 × 10⁻¹⁶ |

The 1,539-record synthetic stream preserved order and count. Its
largest relative error was 1.78 × 10⁻¹⁵ against 10⁻¹⁰. The empty
stream produced zero temperatures. A truncated second pair caused
a nonzero exit after eight valid output bytes, so consumers must check
the exit status before accepting any prefix. Zero density, NaN energy,
an energy below the cold extension and an unknown profile were refused.

The first 14 controls had one failed test. The negative epoch check at
a = 0 expected `InvalidQuery`. The pinned API reserves that variant
for nonfinite input and uses `OutOfRange` for a finite nonpositive
scale factor. [The amendment](PROTOCOL.md#reader-assertion-correction-30-december-2026-utc)
changed only this assertion at `141a0de8c`. Repeating that one case
on the same executable confirmed exit code 1, the expected
`OutOfRange` and no success metadata. All 14 cases now pass. Both
receipts remain in the archive. No simulation outputs were processed.
