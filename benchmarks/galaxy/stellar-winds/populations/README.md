# Stellar populations and an unresolved hydrogen nebula

This opt-in calculation uses the [two archived nonmagnetic discs](../PROTOCOL.md)
at 500 Myr. The imposed ages and abundances of the original particles change
their light only. New stars retain their recorded formation times and metal
fractions. Both runs use the same initial catalogue, seed, filters and model.
The [original photometry](../README.md#mock-hubble-colours) remains available.

## Measured changes

Relative to the [published direct beam](../DUST.md), the face-on U band
dims, while the edge-on U band brightens. In the edge-on images B
brightens more than U, making U−B redder in both orientations. These
are aperture sums of the linear maps. Δ(U−B) is the change in
−2.5 log₁₀(F336W/F438W) in magnitudes.

| Case | View | F555W | F438W | F336W | Δ(U−B) |
|---|---|---:|---:|---:|---:|
| kinetic | face | -0.56% | +0.08% | -10.16% | +0.117 |
| kinetic | edge | +12.04% | +16.56% | +9.48% | +0.068 |
| thermal | face | -0.45% | +0.64% | -8.35% | +0.102 |
| thermal | edge | +10.41% | +15.09% | +8.88% | +0.060 |

The next table uses **all particles before diffuse extinction**. Each row
reports a fractional change from the preceding model in that case, starting
with the legacy stellar luminosity. Changes are multiplicative. Age and
metallicity redistribution can change which stars sit behind large columns,
so these totals alone do not predict the change in a particular view.

| Case | Change | F555W | F438W | F336W |
|---|---|---:|---:|---:|
| kinetic | SSP interpolation | +0.55% | +0.72% | +1.02% |
| kinetic | Old profiles | -1.86% | -0.07% | -1.35% |
| kinetic | Nebula | +0.88% | +1.14% | +3.54% |
| kinetic | Cloud | -2.41% | -4.84% | -16.25% |
| thermal | SSP interpolation | +0.56% | +0.75% | +1.03% |
| thermal | Old profiles | -1.92% | -0.08% | -1.38% |
| thermal | Nebula | +1.15% | +1.50% | +4.55% |
| thermal | Cloud | -2.71% | -5.46% | -18.00% |

[Measurements and hashes](measurements.json) include per-component
16th/50th/84th percentiles, annuli in **initial** radius, all source totals,
and each map's aperture luminosity. For the stellar and direct stages they
also give the ratio to the respective archived map and
`relative_l1 = sum(abs(new-old))/sum(old)`. The latter is 0.304–0.324
in direct F336W. No display gains enter any number. The unchanged legacy
model and projection reproduced all eight archived arrays exactly on the
recorded local environment. This is a sensitivity study of a matched pair,
without a calibration to these galaxies or a convergence claim.

## Old populations and the BC03 grid

[Catalogue](catalogue.py) joins the initial sample to each epoch by unique
unsigned particle ID, checking the old tags, masses, metal fractions and birth
markers. It uses initial cylindrical radius R for disc stars and initial
spherical radius r for the bulge, both in kpc about the bulge centre.
Each ID supplies two independent pseudorandom deviates via a SplitMix64
mixing function on the ID XOR seed (1701), with different stream offsets.
The high 52 bits specify midpoints of equal intervals in (0,1).
Inverse Gaussian CDFs sample **truncated** distributions. There is no
resampling as the bar evolves or the catalogue order changes.

With C(x,a,b) denoting clipping to [a,b], the default Gaussian centres
before truncation are

| Component | Initial age in Gyr | log₁₀(Z/0.02) |
|---|---|---|
| Disc | 7.5 − 0.50 [C(R,2,11) − 2] | −0.08 − 0.056 [C(R,5,15) − 8] |
| Bulge | 9.5 | −0.04 − 0.06 min(r,3.5) |

Disc age scatter is 2.5 Gyr on [0.01,13] Gyr. Bulge scatter is 2 Gyr
on [2,13] Gyr. Add the simulation time to these initial ages. The
corresponding abundance scatters are 0.20 and 0.32 dex. At fixed radius,
age and abundance draws are independent. The bulge has a single broad
distribution. These choices do not model bimodality, α enhancement,
vertical structure, migration before the start, or a chemical evolution history.

The disc prior follows the inner flattening, outward decline and broad ages
in [Imig et al. (2023), p. 16 and Figs. 19–21](https://arxiv.org/pdf/2307.13887).
Their near-plane [Fe/H] slope of −0.056 dex/kpc at R ≥ 7 kpc sets the slope scale.
[Sit & Ness (2020)](https://arxiv.org/abs/2006.01158) find older bulge
stars and broader [Fe/H] dispersion than locally.
[Hill et al. (2011)](https://arxiv.org/abs/1107.5199) resolve rich and poor
components. We use a weak spherical gradient as a sensitivity parameter.
The survey populations, [Fe/H] and the simulation's total metal fraction
are different quantities. Radii, offsets, scatters, caps and the conversion
to scaled-solar BC03 Z are modelling choices, without a fit to these data.

We reuse [light.spectra and light.bands](../light.py) with the hash-checked
[BC03 Padova 1994 Chabrier archive and UVIS2 curves](../README.md#reproduction).
The explicit grid adds Z = 0.0001, 0.0004 and 0.004 to 0.008, 0.02 and
0.05. Truncate the old logarithmic abundance prior to the full range.
The same unbounded draws would put 3,070 disc and 1,270 bulge particles
outside it. Of the retained draws, 6,630 disc and 5,897 bulge particles
fall below 0.008. New stars outside the full grid cause an error.
Their ages are t − t_birth. The spectrum alone uses the youngest
125,893 yr template at younger ages (one kinetic and five thermal stars).
The old disc has a median age of 7.85 Gyr inside 3 kpc and 3.81 Gyr at
11–15 kpc at the final epoch. Median log₁₀(Z/0.02) there is +0.073 and
−0.339 respectively.

Divide each SSP spectrum by its surviving mass, then weight by particle
locked mass in solar units. The new path uses the four convex bilinear
weights in log age and log Z on **linear** spectral luminosity. This gives
one spectrum for ionizing photons, arbitrary wavelength bins and filters,
including exact zero samples. The unchanged legacy path interpolates
log band luminosity. The first row per case above isolates this difference
at fixed original ages and Z. The nebula does not alter particle masses.

## Ionizing photons and birth clouds

For stars younger than 10 Myr, [nebular.py](nebular.py) integrates BC03
from 91 Å to the H edge at 911.8 Å, inserting a linearly interpolated
endpoint. With Lλ in erg s⁻¹ Å⁻¹, Q = ∫ λ Lλ dλ / (hc), c in Å/s.
The conversion uses 3.828 × 10³³ erg/s per L☉. A grey fraction
`gas_fraction` (default 1) of this luminosity and photon rate is removed
from the outgoing ionizing spectrum. The rest, and all older LyC, is
unprocessed by this local model. We assume steady, pure-H case B at
10⁴ K and 100 cm⁻³, without competing ionizing dust absorption.

- **Lines.** For Q_gas absorbed photons per second,
  L(Hβ) = 4.78 × 10⁻¹³ Q_gas erg/s, with α_B = 2.59 × 10⁻¹³ cm³/s
  [Saito et al., Eqs. 1–2](https://arxiv.org/pdf/2003.06394).
  The Hα, Hβ, Hγ and Hδ energy ratios are 2.86, 1, 0.468 and 0.259
  [Groves et al. (2012), Table 1](https://academic.oup.com/mnras/article/419/2/1402/989087).
  These are delta lines at 6562.80, 4861.32, 4340.46 and 4101.73 Å
  in air. Each contributes L_line λ T(λ) / [c ∫ T(λ) dλ/λ] to the
  photon-weighted band before any attenuation.
- **Continuum.** For x = hν/kT and xₙ = hc/(911.8 Å kT n²), the
  free-free plus free-bound energy per Hz per recombination is
  4π(5.44 × 10⁻³⁹) exp(−x) [1.1 + 1.05 Σ xₙ exp(xₙ)/n] / (α_B √T)
  in cgs. Include levels 2–100 with x ≥ xₙ, using constant Gaunt
  factors from [Fernandez & Komatsu (2006), Eqs. 10–16](https://arxiv.org/pdf/astro-ph/0508174).
  Add 0.36 × 2 h y P(y) for y = ν/ν_Lyα < 1 (1215.67 Å),
  using the renormalized symmetric polynomial of
  [Fernandez et al. (2010), Eqs. 17–19](https://arxiv.org/pdf/0906.4552).
  Convert to per Å with c/λ² and retain only nonionizing emission.
  The energy ledger integrates on the native BC03 grid with the edge inserted.
- **Energy boundary.** The 119 kinetic and 138 thermal young particles
  supply 3.0603 and 3.8662 × 10⁵³ photons/s respectively. Of the LyC
  power absorbed by gas, 6.50% and 6.59% go to the four lines, 24.71%
  and 25.04% to continuum and 68.80% and 68.37% remain unmodelled.
  This last term includes the allowance for resonant Lyα, other transitions
  and gas heating. The model omits helium and metal lines including [O II]
  and [O III], higher Balmer lines, line profiles, shocks and gas transport.
  Missing lines can substantially affect broadband colours. Each source
  must stay within its ionizing power. The all-source balance
  L_stellar = L_cloud + L_cloud_removed + L_unmodelled closes to
  2.1 × 10⁻¹⁶ relative or better by construction. The photon ledger is
  Q_all = Q_gas + Q_unprocessed. This arithmetic check cannot establish a
  correct line spectrum or the physical fate of the remainder.

For ages below `cloud_myr` (10 by default), multiply both stellar and
nebular **nonionizing** light by exp[−0.7 (λ/5500 Å)⁻¹·³].
The extra optical depth uses the birth-cloud term only from
[da Cunha, Charlot & Elbaz (2008), Eqs. 2–4 and p. 13](https://arxiv.org/pdf/0806.1020),
with (1 − μ) τ_V = (1 − 0.3) × 1. The sharp cutoff can introduce jumps
in movies. The implementation treats this as **excess local obscuration
above the cell mean**. It adds no second smooth ISM law and no dust mass.
The archived ray already includes the foreground part of the host cell.
Unresolved excess is unconstrained and could overlap with the simulated
column. Use `cloud_tau_v=0` to remove that assumption. Cloud losses are
reported separately without infrared reradiation.

The direct stage applies exp[−κ(λ) Σ_dust] once using the
[existing sightlines, Draine opacity and units](../DUST.md) at the
continuum quadrature nodes and exact line wavelengths. The opt-in
calculation evaluates each column directly. It includes extinction out of
the beam, with no in-scattering, telescope optics, noise, Doppler shifts
or redshift. Each nebula is co-located with its stellar particle.

## Reproduce the calculation

Run from `benchmarks/galaxy/stellar-winds` with Python 3.12, NumPy, SciPy,
Matplotlib and Pillow. Use the archived wind root `WIND` with
`photometry/{bc03.tar.gz,UVIS.zip}`, `dust/inputs/mw31.dat`,
`{kinetic,thermal}/frames/restart.bin`, the [movie cache](../DUST_MOVIE.md)
under `dust-film/cache/{kinetic,thermal}/{0000,0100}.npz` and the
original linear maps under `hst/` (undimmed) and `dust/`. The restart
hashes, IDs and catalogue fields are checked before reduction. Reuse
the licensed input archives separately. No templates or raw snapshots
are included here.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1 NUMEXPR_NUM_THREADS=1
python3 -B -m populations "$WIND" "$OUT"
python3 -B populations/summary.py "$OUT/measurements.json"
```

`OUT` must be new. Pass `--config FILE.json` for optional [Config](catalogue.py)
overrides, e.g. `{"profiles":false,"gas_fraction":0,"cloud_tau_v":0}` to
isolate the interpolation change. The original scripts remain the exact
legacy control. Each `OUT/{stellar,intrinsic,cloud,direct}/CASE-VIEW.npz`
holds `lnu_per_kpc2` [H,W,3] float32 in L☉ Hz⁻¹ kpc⁻² in F555W, F438W,
F336W order. As with the original stills, the images span 30 kpc at
12.5 pc/pixel, 2400² face-on (+z) and 2400 × 800 edge-on (−y), with
positive y or z up and 32–200 pc projected Gaussian smoothing.
The extra `stage` field distinguishes the two kinds of attenuation.
`OUT/sources/CASE.npz` holds pre-diffuse float64 source luminosities
for all three stages, IDs, positions, tags, locked masses, birth markers,
model age and Z, Q and Q_gas in cache order.

### Transfer interface

```python
from pathlib import Path
import numpy as np
from populations import Config, Library
from dust import extinction

wind = Path("WIND")  # substitute the archive root
lib = Library(wind / "photometry")  # reuse for both cases and all epochs
cache = wind / "dust-film/cache/kinetic"
with np.load(cache / "0000.npz") as initial, np.load(cache / "0100.npz") as frame:
    s = lib.sources(initial, frame, Config())
    raw = s.bands("intrinsic")         # [N,3], stellar + H, before cloud
    incident = s.bands("cloud")        # [N,3], Lsun/Hz into the diffuse medium
    bins = s.binned([0, 3600, 4800, 6000, 12000], stage="cloud")
    cont = s.continuum([3360, 4380, 5550], stage="cloud", rows=slice(0, 512))
    wave, line = s.lines(stage="cloud")
    direct = s.direct(frame["sigma"][0], extinction(wind / "dust/inputs/mw31.dat"))
    budget = s.budget()
```

`stellar` is the unprocessed SSP stage. `continuum` accepts a 1D vector
in Å, returns [N_selected,W] in L☉/Å and excludes delta lines.
`lines` returns wavelengths and [N,4] integrated L☉. `binned` gives
[N,bins,3] contributions to the fixed UVIS2 bands in L☉/Hz. It groups
the native quadrature nodes and exact lines in left-closed bins (last
right edge inclusive). Edges must include all response support, including
the red leaks. Sum over bins to recover `bands`. Feed `cloud` to diffuse
transfer once. The `direct` stage already includes that extinction.
Inputs can be mappings or objects with the same fields, including `ids`.
For an interpolated movie frame, retain the corresponding subset of the
later sample's IDs after checking [interval](../dust_movie.py) alignment.

### Checks

[Six REANA workflows](checks.json) passed with synthetic spectra and
catalogues. They cover ID and epoch stability, malformed inputs and grid
limits, analytic Q, energy and line ratios, binned versus spectral
integration, and zero/grey dust. The initial workflow definitions failed
during shell-variable expansion before any test ran. The corrected
launcher uploads the shell script separately. Jobs requested one CPU and
1 GiB each. The memory limit was visible, while the cgroup CPU quota was
unlimited. BLAS and OpenMP were set to one thread. In an authenticated
project environment use a fresh directory and unique workflow prefix.

```sh
python3 -B populations/prepare_checks.py "$CHECKS"
for job in "$CHECKS"/*; do
    (cd "$job" && reana-client run -w "$PREFIX-$(basename "$job")" -o CACHE=off) &
done
wait
```

Check each workflow's terminal status and download `receipt`. The recorded
hashes bind the tested code and parent modules to the local reduction.
NPZ compression and floating-point reduction order can vary across platforms.
Use `python3 -B populations/summary.py` to replay both tables from the
committed record alone.
