# Reconstructing the initial B01 magnetic field from sampled potential

20 December 2026 UTC · [Registered control](../../../../benchmarks/m2/alfven/CARTESIAN_OPENING.md) · [Rust example](../../../../crates/mhd-vector-pot/examples/m2c-cartesian-opening.rs) · [Measurements and hashes](diagnosis.json)

**The 8³ magnetic error fell to 7.75% of the wave amplitude, from
69.26% for the original opening and 12.93% for the compact projection.**
The new control uses the unmodified B01 centroid potential. All three
raw divergence readings increased relative to the compact projection
on 8³. Keep this as an independent control on initial Cartesian cells.

## What changed

The example uses a periodic line solve to interpolate each component of
the potential to the positive face of a cube. It integrates in the two
transverse directions with a second line rule. Both rules reproduce
polynomials through degree five. Each shared face supplies one signed
Stokes contribution to its two cells. The coefficients depend only on
polynomial moments. The analytic magnetic field enters the comparison
after reconstruction. No projection, target fitting or energy adjustment
enters the field calculation.

The native wave sampler integrates the gas and analytic magnetic field
on the Voronoi cells of the [B01 opening catalog](../b01-cleaning-w36-20261214/catalog.txt.gz).
The 8³ cases use both waves at rest and with the two registered boosts.
The 16³ and 32³ cases refine the regular travelling wave at rest. All use
the periodic unit cube, binary64, γ = 5/3, permeability one, density one,
pressure 0.1, wavevector (1, 2, 3) in box cycles and transverse amplitude
0.1. The shear has yet to move a cell.

## Field and divergence measurements

Each error is the volume mean of the Euclidean difference from the
analytic magnetic **cell average**, divided by 0.1. The original and
projected compact columns use the [four-width](../split-projection-20261215/README.md)
and [2.5-width](../compact-split-20261215/README.md) native comparisons
at 8³ and the corresponding [symbol predictions](../split-symbol-20261215/README.md)
at finer resolutions. All three new measurements are native.

| Grid | Original | Projected compact | Sixth-order control | Adjacent order |
| --- | ---: | ---: | ---: | ---: |
| 8³ | 69.2567% | 12.9292% | 7.74556% | — |
| 16³ | 32.9565% | 1.1944% | 0.095449% | 6.3425 |
| 32³ | 3.6230% | 0.15526% | 0.0013895% | 6.1021 |

The following raw RMS values have units of magnetic field per box length.
The [independent operators](../../../../crates/mhd-vector-pot/src/operators3.rs)
trace a separate linear fit and sum fluxes using either arithmetic means
or limited linear traces on both sides of each face. The first two agree
on these uniform cubes. All three decline under refinement in this
initialization study.

| Grid and method | Cell least squares | Arithmetic face | Limited face |
| --- | ---: | ---: | ---: |
| 8³ original | 0.00169240 | 0.00169240 | 0.00189492 |
| 8³ projected compact | 0.0872616 | 0.0872616 | 0.0834979 |
| 8³ sixth-order control | 0.161038 | 0.161038 | 0.155321 |
| 16³ sixth-order control | 0.0977689 | 0.0977689 | 0.135969 |
| 32³ sixth-order control | 0.0283406 | 0.0283406 | 0.0838229 |

The harmonic response follows by substituting a unit complex sample
with phase advance $x$ into each line equation. Removing the phase shift
to the face gives $P(x)=[15\cos(x/2)+\cos(3x/2)]/[10+6\cos x]$.
The transverse mean has response $S(x)=[93+27\cos x]/[103+17\cos x]$.
With $x_j=2\pi k_j/N$, the derivative multiplying $i$ is

$$
d_j=2N\sin(x_j/2)P(x_j)\prod_{\ell\ne j} S(x_\ell).
$$

The [independent reader](../../../../benchmarks/m2/alfven/cartesian_opening.py)
applies $i d\times A$ to the mode. It checks all 39,936 cell records
against the predicted field, gas state, pressure and both centered
divergences. The maximum comparison error was below 1.90e−14.
The minimum recovered pressure was 0.0996213. The five-component gas
budget error was below 2.23e−16 and the scaled magnetic mean drift
rounded to zero. At 8³ the six cases retained the original gas integrals,
potential and analytic field words exactly. Measured frame differences
in B were zero.

The periodic inverses couple whole coordinate lines. This cost and
the requirement for regular cubes prevent direct use on an arbitrary
deformed mesh. The discrete gradient control uses the same commuting
derivatives as the curl. A sampled continuum gauge gradient need not
cancel. No step, restart, moving-mesh convergence gate or solver default
changes here.

## Reproduction

The native source was `0b6db6a4c67324b1f4bda1fa7c932be907ed4765`
with Rust 1.85.1. Slurm job 7172 ran the four polynomial, seam, gauge
and mean tests. Array 7175 ran the eight cases on nnew001 with one CPU
and 4 GiB each. Native times were 0.03, 0.20 and 1.64 s at 8³, 16³
and 32³, including geometry and output. Maximum RSS at 32³ was 260,204
KiB. The release executable SHA-256 was
`9c49d1b3234257f49294037b257fd261e237f88e9e238920315679a97cc5e514`.
Independent review jobs 7185 and 7186 used the same raw traces. The
latter passed all three Python controls at `33a0fd2b88` and reproduced
the archive byte for byte with Python 3.12.16. The largest numeric change
with Python 3.9.25 was below 1.12e−16.

From the repository root run the lightweight check, then build with the
registered features for native replay.

~~~sh
d=benchmarks/m2/alfven
python3 -B "$d/test_cartesian_opening.py" -v
features=rounded-unit-periodic-chart,portable-wave
cargo test --release --locked -p mhd-vector-pot --features "$features" --example m2c-cartesian-opening
cargo build --release --locked -p mhd-vector-pot --features "$features" --example m2c-cartesian-opening
gzip -dc tests/reference/m2c_oblique_wave/b01-cleaning-w36-20261214/catalog.txt.gz > catalog.txt
~~~

Submit the following invocation for each registered combination of
`n`, `wave` and `boost` to a separate worker. Use an empty output
directory. Boost indices 0, 1 and 2 correspond to rest, (2, −1, 0.5)
and (10, 7, −3). Use index 0 for the two finer cases.

~~~sh
target/release/examples/m2c-cartesian-opening catalog.txt "$n" "$wave" "$boost" \
  > "$out/n$n-$wave-$boost.raw"
~~~

Set `ORIGINALS` to the [original pilot](../split-projection-20261215/README.md)
directory containing the six original raw streams. Run the signed and
cell-by-cell checks after all eight cases finish.

~~~sh
python3.12 -B "$d/cartesian_opening.py" "$out" "$ORIGINALS" diagnosis.json
~~~
