# Dark matter force at 1/50 of the mean particle spacing

Registered by the preflight scripts before the 128³ trajectory check.
The 50 Mpc/h box has mean spacing 390.625 comoving kpc/h. We used
ε = 7.8125 comoving kpc/h (0.0078125 in input units) and spline support
2.8 ε = 21.875 comoving kpc/h. This is a fixed comoving parameter.
The corresponding physical length is ε / (1 + z).

[Zhang et al.](https://academic.oup.com/mnras/article/487/1/1227/5491314)
use 1/50 as a conventional starting choice and examine smaller lengths.
[Ludlow et al.](https://arxiv.org/abs/1812.05777) show the importance
of two-body relaxation and orbital time resolution. Neither this fraction
nor the spline radius defines a halo convergence radius. Before using
halo profiles quantitatively, repeat with identical phases and half and
twice ε, reduce the time step independently, and compare the density
and circular velocity profiles at matched particle count.

## Results

The [previous comparison](../README.md) used 20 kpc/h. Here we retain
the same PM resolution, periodic point reference and phases. We also
sample ε, half the spline radius and the spline radius. The reference
inside the spline modifies only the central mass contribution. It
keeps the periodic images. The [checker](check.py) requires inward
forces throughout, relative radial error below 0.002 against this
reference and vector error below 0.002 against the point reference
at and outside the support. Four additional equal-mass controls
require an inward ratio within 0.0005 of unity for TreePM and
reproduce the old reversal in the bare PM path.

| Separation in comoving kpc/h | Inward force / periodic point force |
| ---: | ---: |
| 7.8125 | 0.32919246–0.32919254 |
| 10.9375 | 0.63333326–0.63333347 |
| 21.875 | 0.99999936–1.00000101 |

All 288 hybrid samples are inward. The maximum radial error against
the spline reference is 0.1265% (rounded up). For the 224 samples
at and outside the support the maximum vector error is 0.1271%.
See [all ratios and signed controls](report.json).
The phase test uses a fully opened octree. The equal-mass controls
use θ = 0.3 and each is a single exact leaf pair. These checks test
the force kernel only.

## Replay

Use the [same source and instructions](../README.md#reproduction-and-failure-history)
but replace the hybrid probe with [this source](treepm-response.rs).
The 32³ smoke check and 18 periodic-box and example tests ran under
Slurm 609931. The earlier attempt 609928 stopped with signal 53 at
startup, before any compute work or logs, because the login path
was unavailable to compute nodes. The corrected working path was
checked from both nodes. Jobs 609932_0–7 each ran one 256³ case
with four workers. Save stdout of case i to `phase<i>.csv`, replacing
`<i>` with the decimal index. Job 609933 ran the following checks.

```sh
sha256sum --strict -c complete.sha256
python3 -B check.py
```

Compare the decoded JSON with the archived report. The SHA-256 of
the probe is `4d998fa54aff2e7ecf7c0bd46d827ea80a488a5e664309d226627085982d1e91`.
The numerical driver and solver defaults are unchanged.
