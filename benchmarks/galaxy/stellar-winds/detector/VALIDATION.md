# UVIS2 projection measurements

## Real maps

The [reproduction commands](README.md#reproduce-the-cutouts) used the four
500 Myr direct-beam NPZ maps, without rerunning the galaxy simulations.
These are expected source counts in **millions of electrons** per
cutout for 2,400 s per band. The last column compares the PSF-convolved
F555W cutout with the entire archived F555W map at the same distance.

| Feedback | View | Seed | F555W | F438W | F336W | F555W retained |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Kinetic + thermal | Face | 271 | 299.864 | 77.219 | 24.446 | 95.94% |
| Kinetic + thermal | Edge | 272 | 114.461 | 25.583 | 6.755 | 95.37% |
| Thermal | Face | 273 | 288.759 | 72.852 | 22.462 | 95.66% |
| Thermal | Edge | 274 | 128.636 | 28.640 | 7.496 | 95.81% |

Across the twelve cutouts, the PSF changes the geometric field sum by
at most 0.0142%. Most of the missing light falls outside the chosen
field. The peak expected charge including background is 1,317 electrons
per exposure. The integrated noisy residuals range from −2.70 to +1.93
times the square root of the summed variance. Median native-pixel
F336W signal-to-noise is only 0.13–0.41. These are simulated observations.

[The example record](examples.json) gives each input and FITS hash,
exposure, fitted profile, computed throughput and summary. The archived
products were generated on arm64 with Python 3.12.13, NumPy 2.5.5,
SciPy 1.18.1, Astropy 8.0.3, Pillow 13.0.0 and Matplotlib 3.11.2.
Parent modules and legacy maps correspond to repository base `18f7629f`.
Floating point fits, pseudorandom draws and compressed bytes may vary with
the environment. The two preview PNGs are for inspection. Raw calibration
tables, galaxy inputs and the 530 MiB of FITS products stay outside Git.

## REANA checks

[Case records](checks.json) · [Test code](checks.py)

The second preflight and all five cases passed on REANA on 26 December
2026 UTC. The FITS fixture hashes agree across both submissions.

| Filter | Integral of T dln λ | AB zero point | STScI AB | EE at 0.40″ | Max absolute EE error | Held-out max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| F555W | 0.08432628 | 25.80055 | 25.796 | 0.91312 | 0.001569 | 0.001569 |
| F438W | 0.03473153 | 24.83745 | 24.834 | 0.90887 | 0.002014 | 0.002014 |
| F336W | 0.03126000 | 24.72311 | 24.719 | 0.89460 | 0.002162 | 0.000921 |

* `photometry` counts photons of a flat 1 μJy spectrum directly in
  wavelength space and checks an independently normalized luminosity
  at 75 Mpc, the inverse-square law and pivot wavelengths. The three
  rates are 5.75731, 2.37127 and 2.13425 electrons/s in table order.
  The two integrations agree within 3 × 10⁻¹⁶ relative. The derived
  zero points differ from the [STScI UVIS2 infinite-aperture table](https://www.stsci.edu/hst/instrumentation/wfc3/data-analysis/photometric-calibration/uvis-photometric-calibration)
  by up to 0.00455 mag (test limit 0.01 mag). The renderer uses the
  actual throughput integral without rescaling to that table.
* `psf` checks a centred point response with independent 128-node
  quadrature at all 51 radii per filter, including 12 withheld from the
  fit. The limit is 0.01 absolute. Full-support flux loss or gain for an
  offset finite source pixel is below 6 × 10⁻¹⁶ relative across bands.
* `sampling` measures an integrated flux ratio of 1.0 at a noninteger
  pitch ratio. Subdividing constant source pixels into four changes
  a projected pixel by at most 6.8 × 10⁻²¹ in the fixture. The wide
  Gaussian reproduces a constant to 3.6 × 10⁻¹⁴. The test also checks
  pixel corners, finite-aperture loss and distance-independent surface brightness.
* `noise` uses 1,048,576 pixels per level at 0, 0.1 and 10 electrons/s.
  All three sample means are within 1.27 standard errors of expectation
  (limit 5), and the largest fractional variance error is 0.00082
  (limit 0.01). Identical seeds repeat exactly. Changed seeds and
  band indices give distinct realizations.
* `products` writes and reopens six FITS files from a small numerical
  fixture, verifies checksums, orientation, calibration, signed noise,
  variance, metadata and byte-identical repeats. It rejects reversed
  filter order, negative luminosity and conflicting observer metadata.

**Development failures.** The first local archive conversion caught an
invalid primary FITS checksum. The writer now adds checksums after
finalizing the EXTEND card. The first REANA photometry test failed at
1.143 × 10⁻⁹ relative because it used $\pi(120\,\mathrm{cm})^2$ in
place of the SYNPHOT area used by the projector. The revised test uses
the published SYNPHOT constant in both calculations and retains the
2 × 10⁻¹⁰ limit. The projector was unchanged. During the second
`products` submission the upload client timed out before execution.
Only missing inputs were uploaded to that same workflow. The job
verifies their SHA-256 values before running the fixture.

## Replay on REANA

From this directory use the same `CAL` as for the maps. Set `WORK` to a
fresh absolute output path and `PREFIX` to a unique REANA name prefix.
`prepare.py` reads source files and calibration data, packages no galaxy
maps and makes no service calls. Each serial workflow requests one CPU and
2 GiB and uses single-threaded numerical libraries. The observed memory
limit matched, with no CPU quota shown by the cgroup.

```sh
image=$(awk -F"'" '/^IMAGE =/{print $2; exit}' ../../../../scripts/reana_cases.py)
python3 -B prepare.py "$CAL" "$WORK" --image "$image"
(cd "$WORK/preflight" && reana-client run -w "$PREFIX-preflight" -o CACHE=off)
reana-client status -w "$PREFIX-preflight.1"
reana-client download -w "$PREFIX-preflight.1" -o "$WORK/preflight/out" receipt
```

After the import preflight finishes successfully with `PASS` in its
receipt, submit the five ready cases together.

```sh
for name in photometry psf sampling noise products; do
  (cd "$WORK/$name" && reana-client run -w "$PREFIX-$name" -o CACHE=off) &
done
wait
```

After completion, use the same `status` and `download` commands with
each case name in place of `preflight`. Inspect the terminal status,
`source.tar` digest, JSON measurements and final `PASS` line.
