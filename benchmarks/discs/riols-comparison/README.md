# Stratified gas and dust compared with Riols et al.

**The longer gas histories show about twice the transport at half the cooling
time, with nearly unchanged mean Q. The gas resolution discrepancy remains
large.** The three resolved dust layers get thinner relative to the gas as
St increases. Their cooling time and height definition differ from those in
the published simulations.

This is a retrospective reduction of unmagnetized runs. The [method](METHOD.md)
defines the windows, averaging and units. The [JSON](comparison.json) retains
all windows, both transport averages and the printed reference values. No
acceptance decision follows from this comparison.

## Gas

The [2017 definition](https://arxiv.org/pdf/1706.06537#page=4) uses
the adiabatic sound speed in Q. Its α₁₇ is 0.4 times stress divided by
pressure for γ = 5/3. The last two columns give the gravity fraction
of the mean stress and the local ratio of mean stress to mean pressure.
Times are in Ω⁻¹. For [Table 1](https://arxiv.org/pdf/1706.06537#page=7)
the time column gives the averaging duration after transients.

| Gas run | β | Window or duration | Mean Q | Mean α₁₇ | Gravity fraction | Mean T / mean p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 10 | 50–100 | 1.149 | 0.03358 | 0.701 | 0.08234 |
| A | 10 | 100–200 | 1.185 | 0.04214 | 0.630 | 0.10273 |
| B | 10 | 50–100 | 1.558 | 0.03792 | 0.439 | 0.09435 |
| C | 20 | 50–100 | 1.178 | 0.01443 | 0.742 | 0.03434 |
| C | 20 | 100–300 | 1.186 | 0.02039 | 0.703 | 0.05108 |
| PL20-64 | 20 | 500 | 1.14 | 0.0176 | 0.791 | — |
| PL20-128 | 20 | 3000 | 1.24 | 0.02005 | 0.690 | — |
| PL20-512 | 20 | 200 | 1.26 | 0.0226 | 0.618 | — |
| PL20-512-β10 | 10 | 200 | 1.27 | 0.039 | 0.633 | — |

In the later window C's Q and gravity fraction lie between PL20-64 and
PL20-128. Its mean α₁₇ is slightly above both.
The PL20-512 pair also shows stronger transport at β = 10 with little
change in Q. Our late A and C windows each cover ten cooling times.
Both runs [initially missed balance](../gravitoturbulence/README.md).
At fixed β = 10, increasing nominal resolution from five to eight cells
per initial height raised Q from 1.149 to 1.558 in the same early window.
The sound-speed comparison failed.

The [2017 setup](https://arxiv.org/pdf/1706.06537#page=4) starts with
a polytrope, delays cooling and usually evolves the upper half with
midplane symmetry. It permits outflow and replenishes mass. Our boxes
start isothermal, cool immediately and use reflecting walls at ±3 initial
heights. Horizontal widths are 20 in each study's own initial height
units. The paper's [long-time fluctuations](https://arxiv.org/pdf/1706.06537#page=5)
also caution against inferring convergence from the shorter windows.

## Dust

The [2020 simulations](https://arxiv.org/pdf/2003.01167#page=6) report
Hd/Hg above 0.85 and 0.6 near St = 0.0016 and 0.016, respectively.
They measure a dust density crossing and fit a Gaussian gas width.
Our [archived heights](../dust-layers/layers.tsv) are RMS distances.
The model column evaluates [their Eq. 24](https://arxiv.org/pdf/2003.01167#page=7)
at our estimated midplane St, keeping their β = 20 parameters. These
are analytic values. No points were digitized or fitted.

| Run | Window | St | RMS Hd/Hg, β = 10 | Eq. 24, β = 20 | Peak cell dust/gas |
| --- | ---: | ---: | ---: | ---: | ---: |
| E | 100–200 | 0.00845 | 0.686 | 0.786 | 0.050 |
| F | 100–200 | 0.02340 | 0.579 | 0.608 | 0.891 |
| D | 100–200 | 0.08566 | 0.474 | 0.371 | 0.248 |
| G | 100–200 | 0.85305 | 0.240 upper limit | — | 4.714 |
| D | 50–100 | 0.08502 | 0.438 | 0.373 | 0.384 |
| W | 50–100 | 0.09163 | 0.496 | 0.361 | 0.396 |

G has 0.79 cells per dust height and lies beyond the paper's St range.
For D and W doubling the width changed the gas and dust heights by
17.2% and 32.6%. Both width checks and the wide-box energy check
[failed](../dust-layers/README.md). Direct comparison would also need
matched loading, drag and gravity. The [paper](https://arxiv.org/pdf/2003.01167#page=3)
uses gas gravity and adiabatic sound speed in the Epstein time, with
[0.0035 dust per species](https://arxiv.org/pdf/2003.01167#page=5) added to
turbulent gas. Here a single species starts at 0.01 with the gas, contributes
to [gravity](../../../crates/galaxy-sim/src/disc.rs) and uses the
[isothermal speed](../../../crates/galaxy-sim/src/dust.rs) in drag. The
[archived projections](profiles/RESULTS.md) give two-sided dust
density crossings at Ωt = 200. Gas profiles cover 51 pictures, so
simultaneous fitted ratios are unavailable. The [matched centroid
moments](sampling/RESULTS.md) show that the long-window D ratio
shifts by −0.0663 when taking the last picture alone. The turbulent
dust flux remains unmeasured in these runs.

## Replay

From this directory use Python 3.9 or later and the standard library.
The [reader](compare.py) verifies the [archive hashes](inputs.sha256)
before reading the [gas](../gravitoturbulence/rows/) and
[dust](../dust-layers/rows/) histories and the layer table.

```sh
python3 -B compare.py | diff -u comparison.json -
```

The two [analytic controls](test_compare.py) run independently on REANA
with one CPU, one thread, 1 GiB and five minutes each.

```sh
python3 -B test_compare.py Reduction.test_average -v
python3 -B test_compare.py Reduction.test_dust_model -v
```

Both controls [passed on REANA](logs/provenance.json) at `b618ec96`.
The two averages of the stress ratio differ even in the three-row
analytic example, so the report retains both.
