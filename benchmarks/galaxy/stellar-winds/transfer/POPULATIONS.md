# Changing the incident stellar spectrum

The default [transfer experiment](README.md) is self-contained with the
original parent modules. A second measured run used the optional
`populations` module at `c9932e9d118fb3b14ec673677eead8e566051328`.
That module supplies old stellar age and abundance profiles, a hydrogen
nebula model and a birth-cloud screen. Use its default `Config()` and
the `cloud` stage before diffuse attenuation. It is an optional dependency
only for the adapter. Both sets of runs use the same gas and stars,
dust recipe, mesh, random seeds, camera fields and packet counts.

## Measured diffuse transfer with the updated sources

The [independent record](populations.json) starts its energy ledger at
912 Å to 160 µm **after** the population model. Ionizing energy outside
this interval, unmodelled nebular cooling and any energy removed by the
unresolved cloud screen lie outside the ledger. In particular these IR
measurements cover only the resolved diffuse dust distribution. The
cloud screen supplies no absorption versus scattering split. Its loss
cannot simply be added to the thermal power.

Powers below are in 10⁹ L☉. There was zero unaccounted packet energy.
The heated dust mass-weighted temperatures were 22.93 and 23.87 K.
The reconstructed equilibrium spectra peak in νLν at 91 and 85 µm.

<!-- replay: python3 table.py populations.json energy -->
| Feedback | Injected | Direct escape | Scattered escape | IR escape | IR reabsorbed | Incident power absorbed |
|---|---:|---:|---:|---:|---:|---:|
| kinetic | 70.138 | 49.965 | 7.466 | 12.707 | 0.063 | 18.12% |
| thermal | 68.876 | 49.398 | 5.998 | 13.480 | 0.158 | 19.57% |

Camera fractions use the input to the diffuse calculation in the same
field. The first column of measurements retains the original direct-only
ratio using its own original stellar populations in both numerator and
denominator. All remaining columns refer to the updated sources.
V, B and U are F555W, F438W and F336W. For the same updated populations
the integrated direct fluxes differ from the separately rendered maps
by at most 1.67 × 10⁻⁵ relative across all twelve entries.

<!-- replay: python3 table.py populations.json camera -->
| Feedback | View | Original direct V | Direct V | Scattered V | Total V | Total B | Total U |
|---|---|---:|---:|---:|---:|---:|---:|
| kinetic | face | 74.12% | 77.24% | 19.78% | 97.03% | 93.98% | 87.54% |
| kinetic | edge | 28.23% | 32.87% | 6.84% | 39.71% | 34.14% | 27.82% |
| thermal | face | 73.99% | 77.33% | 15.68% | 93.01% | 89.25% | 80.50% |
| thermal | edge | 32.63% | 37.49% | 5.79% | 43.28% | 37.46% | 29.55% |

The largest pilot-to-main change in an aperture scattered fraction was
0.886 percentage points and in diffuse absorbed fraction 0.030 percentage
points. Main batch standard errors of aperture scattering were 0.054 to
0.326 percentage points. The pixelwise absolute scatter-map changes summed
to 48–116% of the main signal. Keep the [same limits](METHOD.md) on local
interpretation as in the original-population run.

## Reproduce the adapter run

Use the [same data layout and threading](README.md#reproduce) plus the
initial and final movie catalogues in
`DATA/dust-film/cache/{kinetic,thermal}/{0000,0100}.npz`.
Put the optional module under the parent directory or include its
`stellar-winds` directory in `PYTHONPATH`. Use a fresh `WORK`, `PREFIX`
and `SOURCE_MAPS`. Paths should be absolute. The measured REANA prefix
was `wdt-p2c-261226`.

```sh
(cd .. && python3 -B -m populations "$DATA" "$SOURCE_MAPS")
mkdir -p "$WORK"
for case in kinetic thermal
do
  python3 -B from_populations.py "$DATA" "$case" "$WORK/$case.npz"
  python3 -B prepare.py "$DATA" "$WORK" "$case" --sources "$WORK/$case.npz"
done
python3 -B campaign.py checks "$WORK" "$PREFIX"
python3 -B campaign.py fetch "$WORK" "$PREFIX"
# Repeat fetch to completion and verification before run.
python3 -B campaign.py run "$WORK" "$PREFIX"
python3 -B campaign.py fetch "$WORK" "$PREFIX"
# Repeat fetch through completion.
python3 -B reduce.py "$DATA" "$WORK" "$PREFIX" "$WORK/final" \
  --population-direct "$SOURCE_MAPS/direct"
```

[The adapter](from_populations.py) accesses the four SSP mixture weights
and the library continuum and line responses. It adds a recombination
template with the appropriate rate, duplicates screened templates only
where necessary and retains separate Balmer line nodes. It checks all
per-particle band powers against `Sources.bands(stage)`. The 912 Å lower
edge differs slightly from the optional model's 911.8 Å hydrogen edge.
The command also accepts `--stage stellar` and `--stage intrinsic`.
Only use the reduction's `--population-direct` option for the measured
default cloud-stage configuration.

## Generic interface

Use `prepare.py --sources FILE.npz` with the following numeric arrays
and no pickle. Every template may contain both continuum quadrature
nodes and integrated emission lines. Only power in the specified interval
enters the diffuse transfer.

| Key | Shape | Meaning |
|---|---|---|
| `ids` | N | Exact stellar IDs in restart order, including bulge |
| `wave_A` | W | Strictly increasing wavelengths from within 912–1,600,000 Å |
| `power_lsun` | T × W | Nonnegative integrated bin or line power per unit template normalization |
| `band_per_power` | W × 3 | Nonnegative response per unit power in Hz⁻¹, in F555W, F438W, F336W order |
| `template_index` | N × K | Integer indices into the T template rows |
| `scale` | N × K | Nonnegative multipliers, including the mass or rate appropriate to each row |

For star i, sum `scale[i,k] * power_lsun[template_index[i,k]]` over k
to obtain its vector of emitted powers in L☉. Matrix multiplication
by `band_per_power` must reproduce the desired luminosities per Hz.
For continuum weights use the [quadrature definition](METHOD.md#sources-and-opacities).
For a narrow line at λ use λT(λ) divided by c times the integral of
T(λ)/λ over the filter, with c in Å s⁻¹. Combine coincident nodes only
when their response factors agree. Three broadband fluxes alone do not
specify the available heating luminosity.
