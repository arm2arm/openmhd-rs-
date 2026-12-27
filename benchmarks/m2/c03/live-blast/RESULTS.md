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
