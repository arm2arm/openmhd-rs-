# From the revised populations through diffuse dust to detector counts

At 500 Myr, the [population calculation](../populations/README.md) supplies
the spectrum emerging from each unresolved birth cloud. Pass this spectrum
once to the [diffuse calculation](../transfer/POPULATIONS.md). Use its
direct plus scattered starlight as input to the detector. Adding another
screen here would count some attenuation twice. Thermal re-emission is
tracked separately in the infrared.

Apply the [camera commands](README.md#reproduce-the-cutouts) through the
end of the loop, with `MAPS` set to the revised transfer reduction's
`final/main` and a fresh `OUT`. Keep the same 75 Mpc distance, central
25.13 kpc width and four 600 s exposures per band. The input field is
sampled every **250 pc**. Reprojection onto 14.54 pc pixels adds no spatial
information. The scattered component has large local Monte Carlo noise.
Use aperture sums. The [original preview](README.md) uses finer direct-only
maps and has a different caption and sampling.

Expected source counts in millions of electrons, integrated over each
cutout before noise. The [records](combined.json) retain the input and FITS
hashes, calibration, seed and measurements for each view. The optional
`dust` field is absent from the transfer maps and appears as null in the
detector records. All four inputs include diffuse scattering.

| Feedback | View | F555W | F438W | F336W |
|---|---|---:|---:|---:|
| Kinetic | Face | 369.630 | 98.894 | 28.714 |
| Kinetic | Edge | 153.120 | 36.119 | 9.101 |
| Thermal | Face | 340.054 | 88.914 | 25.487 |
| Thermal | Edge | 161.688 | 37.912 | 9.404 |

These are predictions for idealised detector cutouts. The underlying
star formation and hydrodynamics were unchanged. The separate comparison
with NGC 3184 uses SDSS passbands on the original source populations.
