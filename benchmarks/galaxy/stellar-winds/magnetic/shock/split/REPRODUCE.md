# Reproduce the four curls on frozen gas motion

The [protocol](PROTOCOL.md) was fixed at
`8baeae41b80f74aae92be2837e284cc4a48b8227`. All eleven measurements
use `69a55f9b542a1e96b4d3ef87f0fadb0d286fae57` with executable SHA-256
`d04f27712df61cbd185f7fba738df161afc061a3249fd9f05a4f6bb5ef852eaf`.
The [crossed fits](../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/frozen/split.rs)
and [analytic controls](../../../../../../crates/galaxy-sim/src/magnetic/carried/heat/tests/split.rs)
are test-only. Test builds can clone the gas and Voronoi mesh to
preserve their exact old coordinates, volumes and connectivity.

## Read the measurements

Run these commands at repository root in this checkout. Only the
plot needs more than the Python 3 standard library. The measured
figure uses Matplotlib 3.9.4.

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/split
python3 -B "$d/cases.py" receipts
python3 -B "$d/reduce.py" --check
python3 -B "$d/reduce.py"
python3 -B "$d/reduce.py" --csv > /tmp/curl-split.csv
python3 -B "$d/plot.py" /tmp/curl-split.png
```

The [row files](rows/) contain workflow name and revision, command
digest, Rust output and execution receipt. Use `xz -dc` for .xz files.
The checker reconstructs each command and verifies its digest, workflow
identity, executable, selected test, status and output hash. The reducer
also checks the previous [frozen receipts](../frozen/rows/) before using
their cell data. It requires the replay streams and outer summaries to
match, checks every starting label and weight, closes both orderings,
and evaluates the [registered checks](PROTOCOL.md). Use `--partial`
only while collecting jobs. Percentages in the readable report are
fractions in the CSV.

## Recorded fields

- The collision and sheet logs use the [frozen records](../frozen/REPRODUCE.md#raw-records)
  through `CELL`, including the two stretching rates W₀ and W₁.
  The tracer here **already contains the opening source** passed
  through the gas face fluxes. Add dt W₁/2 for the corrected endpoint.
  The old tracer received no source in transport. For the comparison
  add dt (W₀ + W₁)/2 to the old tracer instead. The old heat rows
  are not repeated. The final `REPLAY` and `STATE` retain their
  original definitions, including the two [independent divergence measures](../PROTOCOL.md).
- `SOURCE` records total mass, initial extensive tracer, opening
  addition, seeded tracer, transported tracer, closing addition and
  corrected end total across the **whole domain**, including the
  uniform positive tracer offset. The reducer checks every difference
  per total mass. Closing the source term here changes no gas state.
- `CONSTANT` is the maximum absolute response to the constant offset
  across all cells and both endpoint F values and both orderings of
  P and M. `CROSS` records cell index, both densities, B₀₀, B₀₁, B₁₀,
  B₁₁, then those four fitted z components with the periodic gradient
  applied at each mesh's centroids. The last value is the z component
  after applying the potential update to the shifted initial samples
  on the original gas trajectory.
- For prescribed compression, `MAP` records side length in cells,
  speed amplitude, dt and both divergence measures. `EXACT` gives
  the index, starting volume, old and new centroid x, the material
  label X at the new centroid, and Bz from fitting *exact* final
  samples. Invertibility, the Jacobian and densities are checked
  independently. The analytic tracer is evaluated directly at each
  centroid. No gas fluxes are used in these prescribed states.

## CSV

`P0`, `P1`, `M0`, `M1`, `P`, `M`, `D` and `J` follow the
[registered identities](PROTOCOL.md#four-curls-and-two-orderings).
`MD` combines M + D cell by cell. `T` is the change in the tracer
with stretching. `residual` is ΔF − T. The projection column is
⟨q R⟩/⟨R²⟩ with R the residual and q = P, M, D or **−T**. The
negative sign applies only to the projection of T. `source_effect`
is the new tracer minus the old endpoint comparator.
`gauge_*` records the change under the periodic gradient.
`gauge_update` specifically compares transporting the shifted potential
against shifting it at the end. `gauge_advected_delta` is its sum with
`gauge_delta`. For the prescribed map, `sample_error` isolates the
effect of transporting potential samples at fixed final geometry.
`fit_error` is the final refit error from exact samples. `fit_change`
subtracts `initial_error` from it cell by cell.

## Rebuild and submit

Use the [cross-build steps](../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the measured source, stopping after the binary copy. The same Apple
Silicon toolchain, locked dependencies and compiler profile apply.
Keep the Python readers and preparer from this checkout. The previous
convergence reader was renamed `convergence.py` to avoid a collision
with the separate study in [#538](https://github.com/arm2arm/openmhd-rs-/pull/538).

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/split
python3 -B "$d/cases.py" controls results/shock-solver results/split-controls
python3 -B "$d/cases.py" profiles results/shock-solver results/split-profiles
```

These commands only stage inputs. A rebuild may have a different hash.
The measured binary reproduced all 33 submitted files byte for byte.
Submit the four controls concurrently on REANA, one workflow each, with
fresh names and caching off. Require four passing control tests and
verified receipts before submitting all seven profiles concurrently.
Keep the new outputs separate. Each workflow requests four CPUs,
four Rayon workers, 4 GiB, one test thread and serial BLAS/OpenMP.
The measured receipts report nproc of 1, CPU limit `max 100000` and
memory limit 4294967296 bytes. Both smooth profile workflows remained
in the created state after initial submission. The missing solver parts
were uploaded to those same workflows. The solver parts and scripts
were downloaded and verified before starting each once.
