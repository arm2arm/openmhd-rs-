# Moving-volume magnetic expansion results

All **12 histories passed** the [registered checks](PROTOCOL.md) on
27 December 2026 UTC. The expansion source preserved material pressure
and comoving flux on moving cells. The earlier gravitational work
discrepancy persisted with and without a guide field. The four
midpoint restarts reproduced every subsequent numerical record and
the final checkpoint bytes in the native driver.

## Source work and energy defect

The [complete replay](through-d.json) covers 27 gas cells and 27 live
particles on a 30³ PM grid over a total drift of 1/1024. The table
uses the offset seed. All entries are integrated supercomoving energies
in box units. For each history the signed defect is

    Δ(E*gas + Kdm + aU) − Σ [(U₀ + U₁) Δa/2 + W_B].

Here W_B includes the two instantaneous magnetic sources of the interval.
The final column compares the signed face transport work with gas
kick work. No additional face work was applied.

| Background | Field | Σ W_B, four steps | Defect, two steps | Defect, four steps | Face minus kick, four steps |
| --- | --- | ---: | ---: | ---: | ---: |
| Static | Zero | 0 | +5.34113e−10 | +5.33979e−10 | −1.45151e−9 |
| Static | Guide | 0 | +5.32142e−10 | +5.31976e−10 | −1.44938e−9 |
| Expanding | Zero | 0 | +1.33894e−10 | +1.33860e−10 | −3.62964e−10 |
| Expanding | Guide | +7.28820405e−8 | +1.30430e−10 | +1.30394e−10 | −3.59488e−10 |

Halving the step reduced each defect by less than 0.032%. The largest
difference between the independently summed step defects and the
endpoint balance was 2.94e−19. This checks the arithmetic. It leaves
the physical discrepancy unresolved. Nine of 27 owners lost specific
log entropy in every offset interval. Mass moves through their faces,
so an owner history cannot establish irreversible heating.

## Field response

Across 64 source applications the largest relative pressure change
was 4.45e−16 or less. The largest absolute change in any component
of Bc was below 6.94e−18. The expanding uniform guide contributed
7.28820403e−8, consistent with (a_end − a_start) |Bc|²/2. With the
offset seed and four expanding steps, the gas density fundamental
ended at 1.00179000 times its initial amplitude with the guide and
1.00177533 without it. The prescribed initial velocities contribute
to these changes.

In that guide run the maximum final cell departure from the initial
Bc was 1.25141e−4 of the guide strength. The four accepted drifts
added 1.16891e−12 to magnetic energy separately from expansion. The
largest per-step Euclidean difference between the induction target
and reconstructed B* was 1.09205e−7, down from 2.18319e−7 in two steps.
Across all saved states the maxima of V^(1/3) |div B*| / √a were
4.36e−21, 4.02e−21 and 6.57e−21 for the least-squares trace, arithmetic
face flux and limited face flux respectively. The variation is almost
entirely transverse on aligned product planes. These small divergences
cannot establish accuracy on a general moving mesh.

## Checks and replay

The [source controls](source-controls/provenance.json) include five
synchronized and six fixed-source tests. The [coupled receipts](rows/provenance.json)
identify the binaries at revision `3a8edee14d` for 14 Rust controls
and 12 histories. The eight Python controls used the separately
hashed reader files at `86ef3bdc`. The largest net force was below 3.80e−19 and
the largest reported |U − Σ mΦ/2| below 5.53e−18. Relative geometric
conservation error stayed below 3.75e−16. The longest trajectory took
54.79 s or less and peak resident memory reached 62,248 KiB.

The [reader](magnetic.py) uses 1e−14 absolute for clocks and step GCL
agreement, 1e−11 for repeated arithmetic including cellwise conservative
incidence and divergence reconstruction, 2e−11 for force identities,
1e−12 for GCL and 1e−9 for stage solve residuals. Pressure, nonzero
source work, uniform field and comoving flux checks use 1e−10 relative,
with the guide strength as field scale even in zero-field controls.
The original mass, momentum and work budgets remain 1e−10.
Swept volumes are reconstructed from the linear plane paths.
The restart digests bind the native comparison to the saved endpoints.

From this directory, replay [a](through-a.json), [b](through-b.json),
[c](through-c.json) or [d](through-d.json) cumulatively. For the full set run

```sh
python3 -B magnetic.py rows --through d
```

These smooth, synchronized histories leave topology changes, mixed
clocks, rank distribution, shocks and matched cosmological growth open.
