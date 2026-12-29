# Stellar photometry and a nearby spiral

In the same SDSS aperture, **both dusty models are redder than NGC 3184**.
The g−r offsets are +0.110 mag with winds and +0.114 mag for thermal feedback.
The models differ by only 0.004 mag there. This comparison uses the original
[500 Myr nonmagnetic discs](../PROTOCOL.md), including the bulge, with the
[direct-beam prescription](../DUST.md). One galaxy and one realization of
each model cannot select a feedback law.

[Reproduce the reductions](REPLAY.md) · [Radial colours](profiles.csv) ·
[Observational comparison](spiral.json) · [Hubble audit](audit.json) ·
[REANA checks](execution.json)

![SDSS g−r and r−i versus semimajor axis for NGC 3184 and each disc with and without internal extinction](profiles.png)

## SDSS comparison

| Source | g−r (mag) | r−i (mag) | g−r slope (mag/kpc) | r−i slope (mag/kpc) |
|---|---:|---:|---:|---:|
| NGC 3184 | 0.499 ± 0.005 | 0.283 ± 0.005 | −0.0280 ± 0.0042 | −0.0150 ± 0.0048 |
| Kinetic, direct | 0.610 | 0.338 | −0.0185 | −0.0146 |
| Thermal, direct | 0.613 | 0.333 | −0.0085 | −0.0111 |
| Kinetic, intrinsic | 0.486 | 0.264 | +0.0078 | +0.0022 |
| Thermal, intrinsic | 0.495 | 0.267 | +0.0146 | +0.0041 |

**Aperture.** We integrated the measured profiles over the elliptical
annulus from 6″ to 192″ (0.250–8.005 kpc). Its inner boundary is the first
published point. Its outer boundary is the last sample inside the published
194″ Petrosian radius. This excludes the unsampled nucleus and outer disc.
The numbers are aperture colours, distinct from extrapolated total magnitudes.
For each band, convert the AB surface brightness to relative intensity
$I=10^{-0.4\mu}$, interpolate $I$ linearly in semimajor axis $a$ and
integrate $2\pi q\int a I(a)\,da$ exactly on each interval. For the models,
the same integral uses linear specific luminosity per kpc². Common geometric
and unit factors cancel in $-2.5\log_{10}(F_1/F_2)$. Gradients are unweighted
least-squares slopes at the 29 radii from 24″ to 192″ (1.001–8.005 kpc),
excluding the inner kpc. Both intrinsic gradients change sign when the
foreground columns inside the models are included.

**Observation.** [Muñoz-Mateos et al. (2009), ApJ 703, 1569, Tables 1 and 3,
§§2–3](https://doi.org/10.1088/0004-637X/703/2/1569), published by IOP
for the American Astronomical Society, give fixed-ellipse photometry of the
SAB(rs)cd spiral NGC 3184 from SDSS DR6. We used the paper's 8.6 Mpc distance,
diameters 7.4′ × 6.9′, PA 135° and 6″ step. The published AB mag arcsec⁻²
already remove Galactic extinction (E(B−V) = 0.017, Li & Draine curve,
$R_V=3.1$). The galaxy retains internal attenuation. The models include
no Milky Way foreground. Compare the direct rows to the data. The intrinsic
rows isolate the model's dust effect. The displayed uncertainties propagate
the tabulated sky and photometric errors to first order, assuming independent
radii and bands. They omit covariance, distance error and calibration.
The authors quote 2–3% relative photometric uniformity. Differences between
the two simulated integrated colours are smaller than this scale.

**Matching the instrument.** [spiral.py](spiral.py) integrates the rest
spectra through the [SDSS 2.5 m DR6 system responses](https://www.sdss2.org/dr6/instruments/imager/index.php),
column 2 at 1.3 airmasses, the survey's defining system. We use the reported
AB convention with no fitted offsets. Residual calibration differences and
extended-source scattering in r and i are possible. We shift each spectrum
by $1+z$, with $z=593.3\,\mathrm{km\,s}^{-1}/c$ from
[Walter et al. (2008), Fig. 33](https://doi.org/10.1088/0004-6256/136/6/2563).
Extinction acts at rest wavelengths. The observer-frame wavelength density
includes $1/(1+z)$. The synthesis uses the photon integral below on the
union of shifted spectral and filter knots. We interpolate log band luminosity
per locked mass on the parent's log age, log Z and 481-point log(1+τ₅₅₀)
grid. No colour transformation from HST is used.

**Viewing geometry.** We rotate the model about x by $\arccos q$ with
$q=6.9/7.4$ (thin-disc approximation). Model x maps to the observed major
axis. The bar phase is unconstrained. We rotate stars, gas generators,
bisectors and enclosing boxes, then recompute the foreground columns
toward camera +z with [sightlines.py](../sightlines.py). The 25 independently
checked rays per disc agree within 5 × 10⁻¹⁰ M☉ kpc⁻². We use the bulge
centre, [32–200 pc smoothing](../starlight.py), a 20 kpc field and 12.5 pc
pixels. A circular Gaussian adds the [DR6 median r seeing of 1.4″](https://www.sdss2.org/dr6/index.php)
in all three bands. We bilinearly sample 4096 equal eccentric-anomaly
intervals per ellipse and average intensity before forming colours.
This approximates the published IRAF ellipse measurements. The actual
band-dependent PSFs, masks, sky subtraction and clipping are unavailable
here. The initial disc and bulge ages are assumed. The calculation omits
nebular light, scattered return and birth clouds. Neither the galaxy mass
nor its star formation history was fitted.

## Independent WFC3 UVIS2 audit

[Audit code](audit.py) · [651 AB comparisons](uvis.csv) ·
[660 Johnson residuals](johnson.csv) · [Linear image measurements](maps.json)

For each [STScI UVIS2 throughput](https://www.stsci.edu/hst/instrumentation/wfc3/performance/throughputs)
$T$, [light.py](../light.py) uses photon counting. With wavelength in
Å, $c$ in Å/s and $L_\lambda$ in solar luminosities per Å,

$$
L_\nu = \frac{\int L_\lambda T\lambda\,d\lambda}{c\int T\,d\lambda/\lambda},
\qquad M_{\rm AB}=-2.5\log_{10}\left(\frac{L_\nu L_\odot}{4\pi(10\,\mathrm{pc})^2}\right)-48.60 .
$$

We use $L_\odot=3.828\times10^{33}$ erg/s and cgs flux per Hz. The parent
returns luminosity, so the audit applies the explicit AB conversion.
[STScI synphot](https://synphot.readthedocs.io/en/stable/) independently
converts FLAM at 10 pc to AB with `Observation.effstim(u.ABmag)`.
It reads the complete F555W, F438W and F336W responses including red leaks.
The measured pivots are 5307.912, 4325.143 and 3354.656 Å respectively.

[BC03](https://doi.org/10.1046/j.1365-8711.2003.06897.x) Padova 1994
Chabrier spectra are per initial solar mass. The independent reader uses raw
spectra and the particle's locked mass divided by `.4color` column 7
($M_*$). Setting locked mass to that column recovers a unit initial mass.
The tabulated $M_* + M_{gas} - M_{galaxy}$ residual reaches 5 × 10⁻⁶ M☉.
Doubling the locked mass changes every magnitude by −2.5 log₁₀ 2 within
1.5 × 10⁻¹⁴ mag. This checks the chosen normalization. Instantaneous
locking in the solver and age-dependent mass return in BC03 remain distinct.

We sample nine library ages from 0.125893 Myr to 20 Gyr for each of
Z = 0.008, 0.02 and 0.05. The oldest is a library boundary test. Four
more cases exercise the zero-age floor, an intermediate young population,
and the 5.5 and 10.5 Gyr disc and bulge clocks. Off-grid references average
corner magnitudes with log age and log Z weights. We independently read the
[Draine extinction cross section](https://www.astro.princeton.edu/~draine/dust/dustmix.html)
and mass per H, obtaining κ₅₅₀ = 34576.665 cm²/g. Each depth is evaluated
directly, without the parent's depth interpolation.

| Maximum absolute difference (mag) | τ = 0 | 0.3 | 1 | 5 | 20 | 35 | 50 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Native BC03 wavelengths | 0.000021 | 0.000023 | 0.000050 | 0.000084 | 0.000372 | 0.000208 | 0.000133 |
| Extinction also at throughput knots | <10⁻⁹ | 0.000009 | 0.000047 | 0.000082 | 0.000376 | 0.000798 | 0.002092 |

Native synphot interpolates photon flux after extinguishing the tabulated
spectrum. The second reference interpolates intrinsic $L_\lambda$ first
and applies $\exp[-\tau_{550}\kappa(\lambda)/\kappa(550\,\mathrm{nm})]$
at the combined knots. The largest second-reference difference is −0.002092
mag in F336W at Z = 0.05, 20 Gyr, τ = 50. It quantifies sampling sensitivity
at extreme obscuration. The maximum absolute colour differences are
0.000479 and 0.001750 mag respectively. These are sample maxima.

**Separate Johnson/Vega check.** We use the [GALAXEV data](https://www.bruzual.org/bc03/Original_version_2003/)
in `src.tgz` without executing its code. The Buser responses in `filterfrm.res`
are U, B2, B3 and V (12–15). Following `rf_color.f` and `filter_n.f`, we
normalize the Kurucz 1992 Vega spectrum to bolometric magnitude 0.03 − 0.25
with solar 4.75, and count photons relative to Vega. The original `.1color`
uses U−B2 and B3−V, with B = V + (B3−V) and U = B + (U−B2).
Over all 660 positive-age templates the colour residuals are at most
0.0000513 and 0.0000536 mag. Absolute U, B and V differ by up to 0.006372
mag (V at 20.8929 Myr, Z = 0.05, residual −0.006372). The age-dependent
absolute residual is unresolved. We applied no offset. These filters and
the Vega zero point differ from WFC3 AB.

**Original 500 Myr images.** [maps.py](maps.py) sums linear luminosity
density times pixel area in the 30 × 30 kpc face and 30 × 10 kpc edge
fields. All twelve attenuations agree with [dust.json](../dust.json)
within 5 × 10⁻¹⁶ mag. Direct face-on F336W−F438W and F438W−F555W are
(1.142, 0.514) for kinetic and (1.173, 0.537) for thermal. No display RGB
values enter the measurements.

## Data use

This research used the [VizieR catalogue access tool, CDS, Strasbourg](https://doi.org/10.26093/cds/vizier),
specifically [J/ApJ/703/1569, Table 3](https://doi.org/10.26093/cds/vizier.17031569)
through the Harvard mirror on 26 December 2026 UTC. The [CDS usage rules](https://cds.unistra.fr/vizier-org/licences_vizier.html)
are linked from the catalogue metadata. The main rules page was unavailable
during retrieval. We use the scientific access and attribution terms
described by [Landais et al. (2018), §1](https://doi.org/10.1051/epjconf/201818602003).
Credit for the data remains with Muñoz-Mateos et al., ApJ/AAS and SDSS.
Only derived measurements and our own plot are included. External tables,
spectra, passbands and third-party software retain their respective rights
and are excluded from the repository's MIT grant.
