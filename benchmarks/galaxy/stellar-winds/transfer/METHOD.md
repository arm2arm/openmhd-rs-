# Transfer model

This is stationary, scalar, three-dimensional Monte Carlo postprocessing.
The fluid, stars, metal masses and dust prescription are frozen. No radiation
force, magnetic field, time delay, cosmological effect, foreground Milky Way
extinction, detector, velocity shift or incoming radiation is included.

## Sources and opacities

Use the sealed final checkpoint, matching frame and bulge frame from
[the original experiment](../PROTOCOL.md). The default spectra are
[Bruzual & Charlot (2003)](https://arxiv.org/abs/astro-ph/0309134),
Padova 1994, Chabrier, Z = 0.008, 0.02 and 0.05, per surviving stellar
mass. Follow [the original ages and filter definitions](../README.md#mock-hubble-colours).
For each population use four **linear luminosity** weights, bilinear in log
age and log Z, for the entire spectrum. A single positive mixture then
describes both heating and synthetic photometry. The old renderer interpolated
log band luminosity and log transmission separately. Measure the resulting
difference against its actual linear NPZ files.

Trapezoid weights $q_j$ in Å integrate the native $L_\lambda$ in
$L_\odot$ Å⁻¹ from 912 Å (a linearly inserted knot) through 160 µm.
Keep the sparse long-wave sampling of the library. Record the omitted
91–912 Å power separately. No LyC processing, lines, nebular light or
birth-cloud screen is in the default. The project photon-counter weights
$R_{jb}$ give $\langle L_\nu\rangle_b=\sum_j L_{\lambda,j}R_{jb}$
in $L_\odot$ Hz⁻¹ over each full UVIS2 response.
A packet drawn in proportion to $L_{\lambda,j}q_j$ contributes its
luminosity times $R_{jb}/q_j$ to band $b$ before angular weighting.
The deterministic direct image integrates that same spectrum at 481
samples uniform in $\log(1+\tau_{550})$ from zero through $\tau_{550}=50$,
then linearly interpolates band power. Reject higher columns. The
half-density interpolation discrepancy is recorded against intrinsic
light. Smooth the direct star centres exactly as in the original maps
before binning 20 × 20 pixels. Binning preserves the projected flux.

Use [the inherited gas selection](../DUST.md#from-gas-metals-to-an-image)
inspired by [Camps et al. (2016)](https://arxiv.org/abs/1607.04402).
Assign 30% of metals where SFR is positive or the temperature proxy is
below 8000 K. Uniform density in each reconstructed Voronoi cell preserves
its dust mass. There is no smaller-scale structure. For the
[Draine Milky Way Rᵥ = 3.1 data](https://www.astro.princeton.edu/~draine/dust/dustmix.html)
use $\kappa_e=(C_{\rm ext}/H)/(1.398\,10^{-26}\ {\rm g}/H)$ in cm² per
gram of dust, $\kappa_s=\omega\kappa_e$ and $\kappa_a=(1-\omega)\kappa_e$.
Interpolate log extinction, tabulated albedo $\omega$ and asymmetry $g$
linearly in log wavelength. Deriving $\kappa_a$ by subtraction keeps the
split exact despite rounding in the tabulated absorption column.
Convert $M_\odot$ kpc⁻² to g cm⁻² with the parent surface-density constant.

## Histories and cameras

Each packet represents $L_*/N$ of the modeled stellar power. Draw the
particle and template from their integrated power and the wavelength from
the conditional spectrum. Emit isotropically. Draw an extinction optical
depth $-\log U$ for a uniform deviate and walk through neighbour planes,
as in [Camps et al. (2013)](https://arxiv.org/abs/1310.1854).
For generator $s$, neighbour displacement $d$, photon position $r$
and direction $n$, take the minimum over $n\cdot d>0$ of

$$
\ell=\frac{|d|^2/2-(r-s)\cdot d}{n\cdot d}.
$$

Accumulate $\rho_d\ell$ to the target column $\tau/\kappa_e$.
All dusty vertices are inside the original box. A bounding box over
those vertices with a 10⁻⁶ kpc margin terminates the path in vacuum.
Sources outside can still illuminate the disc. Use no periodic copies.
Fail on chords more negative than 10⁻⁸ kpc, a walk longer than the
site count plus one, or 10,000 interactions. No lost-history correction
is made. Before launch, both independent axial columns to **every**
source must agree with [original ray clipping](../sightlines.py)
within 10⁻¹² g cm⁻².

With probability $\omega$ scatter elastically. For unpolarized light,
use the normalized Henyey–Greenstein phase function

$$
4\pi p(\mu)=\frac{1-g^2}{(1+g^2-2g\mu)^{3/2}},\qquad \mu=n\cdot n'.
$$

Draw the outgoing cosine by inverse CDF and the azimuth uniformly.
This matches the first moment only. [Draine (2003)](https://arxiv.org/abs/astro-ph/0304060)
reports poor angular fidelity outside roughly 0.4–1 µm, particularly
relevant to F336W. Multiple scattering is included.

At isotropic emission and at each actual scattering, integrate another
ray to each observer (+z, −y). As in the
[peel-off estimator](https://arxiv.org/abs/1108.5056), accumulate the
isotropic-equivalent packet power times $\exp(-\tau_{\rm eye})$ and,
for scattering, times $4\pi p(n\cdot n_{\rm eye})$. There is no extra
albedo factor after selecting a scattering event. These estimates never
consume packet energy. Record them within the 30 × 30 and 30 × 10 kpc
apertures separately from the global escape counts. Stellar-band maps
use the deterministic direct image plus scattered packets. Thermal
emission is tallied separately even at the short end of its frequency
grid. The three broad bolometric camera maps use packet estimates
throughout, with point deposition at 250 pc. Optical scattered and
thermal maps consequently have different smoothing from direct starlight.

## Dust equilibrium

Use the temperature-correction principle of
[Bjorkman & Wood (2001)](https://arxiv.org/abs/astro-ph/0103249).
Every absorption, including IR self-absorption, increases the cell
heating by one packet. Equate cumulative absorbed power per dust mass
to

$$
P(T)=4\pi\sum_j \kappa_{a,j}B_{\nu_j}(T)\,\Delta\nu_j,
\quad B_\nu=\frac{2h\nu^3}{c^2[\exp(h\nu/kT)-1]}.
$$

Use cgs, $L_\odot=3.828\,10^{33}$ erg s⁻¹ and
$M_\odot=10^3(1.3271244\,10^{20}/6.67430\,10^{-11})$ g.
Use 256 logarithmic bins from 1 to 10,000 µm (approximately
$3\,10^{14}$ to $3\,10^{10}$ Hz), geometric centres and exact frequency
widths. Precompute 4096 log-spaced temperatures from 1 to 1500 K plus
zero. Interpolate adjacent spectra in total power, preserving the integral.
Reject power beyond the table. Draw a wavelength from the **finite
difference of the new and previous emission spectra**, each already
weighted by absorption opacity and bin width. Emit the same luminosity
isotropically at the absorption point and continue until escape. The
incremental spectra telescope to the equilibrium spectrum in expectation.
Reduction independently reconstructs the mixed spectrum, compares the
sampled emission CDF and checks the true Planck power at the interpolated
temperature. Escaping IR differs from gross emission by self-absorption.

This is one effective equilibrium temperature per cell, without a
background floor, sublimation, transient small-grain heating, stochastic
PAH emission or separate grain temperatures. Reusing the absorption
point approximates subcell emission. A cell with zero packet hits has no
temperature measurement and stores zero. Packet statistics, optical
data, source and gas resolution, and equilibrium assumptions all limit
the interpretation. Exact packet balance alone says nothing about the
accuracy of a local spectrum or image.
