# Gas-driven periodic blast measurements

## Initial state

Five Rust and seven Python [controls](rows/provenance.json) passed
in separate REANA workflows. Both [independent seeds](through-seed.json)
matched the projected native snapshots byte for byte. Remapping onto
each matched Athena++ grid gave zero maximum component difference.
The largest discrepancy from the analytic state was 1.43 × 10⁻¹⁴.
The box volume and total mass were both 1 and the total momentum
was zero in each case.

| Grid | Hot cells | Hot volume fraction | Energy integral |
| --- | ---: | ---: | ---: |
| 8³ | 8 | 1/64 | 53.8203125 |
| 16³ | 32 | 1/128 | 52.66015625 |

The factor of two in initial hot fraction changes the injected
energy. Use a matched grid at each resolution. Differences between
the two grids alone cannot yield a convergence order.

Use Python 3 and NumPy from this directory. The [registered
criteria](PROTOCOL.md) keep the high-resolution C03 limits at their
original resolution.

    python3 -B live_blast.py rows --through seed

## Full blast time at 8³

All [three histories](through-8.json) reached 0.02 in 128 synchronized
steps. Each restored its midpoint, repeated every subsequent stage
record and matched the final native checkpoint exactly. In the rest
frame the maximum |512V − 1| was 8.337% for both moving grids.
The largest normalized difference after unboosting was 7.04 × 10⁻¹⁴.
The largest intermediate plane displacement discrepancy was
1.26 × 10⁻¹⁵. This check covers a joint boost of (2, −1, 1/2).

All 768 stages kept density above 0.494 and pressure above 0.694.
The minimum timestep limit divided by the actual step was 1.7298
or higher. The largest normalized gas budget error was 2.91 × 10⁻¹⁵,
the largest normalized mean-field error 4.34 × 10⁻¹⁵, the geometric
residual at most 2.09 × 10⁻¹⁷ and the projection residual below
10⁻¹¹. The signed corrector transfers accounted for the change in
integrated magnetic energy to within 8.36 × 10⁻¹⁷ of the initial
total energy. The fixed run reported 11,436 face reconstruction
fallbacks across both stages. Each moving run reported 11,468.

### Differences from Athena++ at the same resolution

The conservative overlay closed the source and target volumes.
These are absolute volume-weighted L₁ differences in the code units
of the fixture. The boost gives the same values as planes to the
precision shown.

| Motion | Density | Pressure | Magnetic vector | Magnetic energy | Gas energy | Magnetic shell sum L₁ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 0.013594 | 0.47993 | 0.122860 | 0.91033 | 0.76134 | 0.10128 |
| Planes | 0.012709 | 0.45684 | 0.117780 | 0.87039 | 0.72108 | 0.09468 |

The magnetic vector difference fell by **4.13%**. The moving and
fixed fields differed from one another by 0.006891 in the same norm.
The moving field's inversion residual was 1.84 × 10⁻¹⁵ or less.
The full record includes every component, signed mean and shell.

### Native divergence at 0.02

All three native RMS divergences rose with motion. Each entry
gives the raw divergence in field per unit length followed by
the dimensionless divergence using the C03 equivalent cell radius
and local field scale. These are diagnostics at this resolution.

| Motion | Least-squares trace | Arithmetic faces | Limited faces |
| --- | ---: | ---: | ---: |
| Fixed | 0.19296 / 0.001520 | 0.19296 / 0.001520 | 0.31876 / 0.003036 |
| Planes | 0.20664 / 0.001669 | 0.21088 / 0.001705 | 0.33492 / 0.003241 |

    python3 -B live_blast.py rows --through 8
