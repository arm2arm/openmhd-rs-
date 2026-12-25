# Fixed periodic MHD gravity source check

## Registration of 11 December 2026

This short operator check for [#15](https://github.com/arm2arm/openmhd-rs-/issues/15)
keeps the [original gas blob](README.md) unchanged. Use its registered units,
density quadrature, periodic 8³ fixed Voronoi mesh, gas pressure, ideal EOS,
binary64, CIC particle-mesh force, 16 steps of 1/128 and all 18 numeric
comparisons. For the new pair only, impose a uniform guide field
$(0,0,1/8)$ in units with $\mu_0=1$, zero initial periodic potential and
cleaning scalar, and include $|B|^2/2$ in total energy density. Use the
existing limited-linear, globally synchronized total-energy reference.
The gravity case has a half impulse on either side of each MHD step.
Recompute the force from the new masses before the closing impulse. The
matched control skips both kicks.

A body force over a duration $h$ at fixed mass updates $p'=p+mhg$
and $E'=E+(|p'|^2-|p|^2)/(2m)$ in integrated units. The source leaves
the magnetic field, potential, cleaning variable and time fixed. Check
the work independently with the mean velocity. Test a rejected impulse
late in the cell array and restart after a valid impulse. Compare a
uniform kick in two velocity frames using the same potential, field
and thermal pressure. Reject dual energy and moving metrics.

Additional limits for the new pair are in [magnetic.json](magnetic.json).
Demand a change above roundoff in the gravity run and a stationary control.
Measure the maximum relative guide-field mean drift over all stages, and
the volume RMS of $B-B_0$ relative to $|B_0|$ at the endpoint. As diagnostics,
report the endpoint volume RMS of the trace of the unlimited linear
least-squares fit to cell B, the signed arithmetic-mean face sum divided
by cell volume, and the same sum with component-limited reconstructed
traces averaged at the face. The three RMS values are dimensional, in
field per code length. None is assumed zero. This single resolution cannot
establish convergence, isolated collapse, a gas plus potential energy
invariant or a general moving-mesh MHD qualification.

Build the locked release example and its test target on REANA. Run the
two magnetic cases, both original controls, and the two kick regressions
as separate one-CPU, 2 GiB workflows after a successful preflight.
Compare the original stdout files byte for byte with their archive.
Use the same executable for all four trajectories.

```sh
cargo build --release --locked -p cosmology --example gas-blob
cargo test --release --locked -p cosmology --example gas-blob --no-run
target/release/examples/gas-blob magnetic-gravity > magnetic-gravity.txt
target/release/examples/gas-blob magnetic-control > magnetic-control.txt
python3 benchmarks/gravity/gas-blob/check.py --magnetic magnetic-gravity.txt magnetic-control.txt
```

## Measurements

All 22 comparisons passed at `ca54ba59`. Both impulse regressions passed.
The original [gravity](evidence/20261211/gravity/stdout.txt) and
[control](evidence/20261211/control/stdout.txt) files matched the new runs
byte for byte. [Checks and limits](evidence/magnetic-20261211/verdict.json) ·
[Build, six workflow IDs and SHA-256 digests](evidence/magnetic-20261211/provenance.json)

<!-- replay: python3 tables.py magnetic -->

| Quantity | [Gravity](evidence/magnetic-20261211/magnetic-gravity.txt) | [Control](evidence/magnetic-20261211/magnetic-control.txt) |
| --- | ---: | ---: |
| Core mass at 1/8 | 0.04025235 | 0.03783008 |
| Inward speed at 1/8 | 0.052651 | −3.49e−20 |
| Minimum pressure | 0.098841 | 0.1 |
| Maximum relative mass error | 4.78e−15 | 0 |
| Maximum relative energy minus work error | 6.37e−15 | 0 |
| Maximum relative guide-field mean drift | 3.66e−15 | 2.19e−34 |
| Relative field RMS change | 0.012278 | 1.56e−17 |
| Cell least-squares divergence RMS | 1.73e−4 | 1.13e−17 |
| Arithmetic-face divergence RMS | 1.73e−4 | 3.93e−18 |
| Limited-face divergence RMS | 7.99e−4 | 5.23e−18 |

The core mass increased by 6.403% relative to the control. The mean magnetic
field was preserved within roundoff while the local field changed. These
dimensional divergence values do not use the normalized C03 scale. Recompute
the paired verdict from the archive with

```sh
cd benchmarks/gravity/gas-blob
python3 check.py --magnetic evidence/magnetic-20261211/magnetic-gravity.txt \
  evidence/magnetic-20261211/magnetic-control.txt
```
