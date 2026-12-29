# A fivefold sample of the two barred discs

Registered before the repeat. Use the same [physical model and measurements](PROTOCOL.md)
as the original pair. Change the sampling of each massive component and the
disc gas by exactly five. Keep their masses and radial profiles fixed. The
additional dilute atmosphere is constructed from the gas distribution and
evolves adaptively. Its cell count is not prescribed.

| Component | Original | Repeat |
|---|---:|---:|
| Dark halo | 150,000 | 750,000 |
| Old stellar disc | 80,000 | 400,000 |
| Bulge | 25,000 | 125,000 |
| Disc gas sites | 20,000 | 100,000 |
| Total before ambient gas | 275,000 | 1,375,000 |

The same start key (2) samples the same underlying distributions. Changing
the number of draws also changes the realization. Use paired starting
states at the new resolution. The gas and new stellar target is 50,000
solar masses. Follow the galaxy driver's established force scaling, from
150 pc to 150 / ∛5 ≈ 87.72 pc. Thus force and mass resolution both change.
Keep the isolated nonmagnetic geometry, zero central black hole mass, stellar
draw key and feedback parameters. Reserve 25% of prompt supernova energy at
target loading 2 in the kinetic case. The thermal control keeps the full
thermal budget. Neither model includes radiation forces from the pictures.

## Execution

Build once with `cargo build --release --locked -p galaxy-sim --example wind-disc`.
Use a separate fresh REANA workflow for each of the following command pairs,
submitted together after the driver checks. Each requests 16 CPUs and 16 GiB,
with 16 Rayon threads and one thread in each other library.

```sh
wind-disc thermal 1 thermal --fivefold --snapshots
wind-disc thermal 100 thermal --fivefold --snapshots
```

```sh
wind-disc kinetic 1 kinetic --fivefold --snapshots
wind-disc kinetic 100 kinetic --fivefold --snapshots
```

Check the first 5 Myr and resume the sealed state. Retain all 101 physical
outputs at 5 Myr spacing through 500 Myr. The optional snapshots are full
double-precision restart files in `snapshots/NNNN.bin`. The last checkpoint
must match `restart.bin`. Save hashes and failure logs. Use the original
sampling and sign conventions for SFR, vertical flux in both directions,
large cells, the bar and conservation. Compare equal time windows and
report refused sources. A partial interval is a pilot. Two resolutions of
one pair cannot establish convergence, and motion through a slab cannot
establish escape. Keep the original rows and reductions separate.
