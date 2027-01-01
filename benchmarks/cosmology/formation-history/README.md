# Star formation and accretion per comoving volume

The [magnetic source histories](magnetic/README.md) compare direct and
tabulated primordial cooling with a common seed field at 32³ and 64³.
A separate dense control exercises births, winds and black hole growth.

The [two 64³ host studies](host/README.md) apply these measurements
to sources started in an evolved gas box. They distinguish expected
stellar mass, discrete births, seeding and accretion. Histories that
stopped at a failed step are labelled separately.

The [reader](../../../scripts/cosmic_formation.py) measures a complete
`cosmic-box` or `cosmic-box-mpi` history. It reads `sources.tsv`,
optional `holes.tsv` and every birth file, including files written
by previous MPI layouts. Use it on a completed output directory.
Example for a box 50 comoving Mpc/h on a side with h = 0.678, from
the repository root.

```sh
python3 -B scripts/cosmic_formation.py /path/to/box --box-mpc-h 50 --h 0.678
```

Set `--baryons` to the independently known initial baryon mass in
10¹⁰ solar masses/h when available. Otherwise the first recorded
endpoint is the reference and the first step cannot be audited against
the initial inventory. Include the sink ledger for black-hole runs.
The reader merges birth files by stellar ID with one cursor per file.
It checks consecutive IDs, the birth time and total drawn mass per
interval. The rate tables use physical years and comoving Mpc³.

## Which rate to use

- `formed` counts all gas processed into stars before prompt return.
- `returned` counts the prompt return to gas. It is included in
  `formed`. Their difference is the expected locked mass.
- `expected_locked` reproduces the writer's `expected_sfr_msun_yr`
  divided by comoving volume.
- `sampled_stars` uses mass actually transferred to stellar particles.
  Random draws can make this differ from the expected rate.
- `bh_accreted` counts accreted gas. Seed mass is reported separately
  in `seed_msun`. Gas, sampled stars and total black-hole mass enter
  the baryon inventory once each.

The volume is (L/h)³. For a transfer ΔM in box units over Δt seconds,
the rate is (10¹⁰ ΔM/h) × 31,557,600 / (Δt × volume).
The overall mean uses the full duration. In the 32³ example the
intervals lasted 260,510 and 2,612 years. Equal weighting would give
the short second interval too much influence.

## Measured controls on 30 December 2026

All [eight independent REANA checks](controls.json) passed before the
[six archived histories](results.json) were reduced. The columns below
are time-weighted rates in solar masses per physical year per comoving
Mpc³.

| Input | MPI ranks | Newly formed | Prompt return | Expected locked | Sampled stars | BH accreted |
|---|---|---:|---:|---:|---:|---:|
| Cold catalogue, 16³ | 1, 3 | 0 | 0 | 0 | 0 | 0 |
| Manufactured clouds, 16³ | 8 | 3.380366 | 0.338037 | 3.042329 | 3.042329 | 1.621 × 10⁻⁸ |
| Manufactured clouds, 32³ | 4, 8, 4 → 8 | 3.380366 | 0.338037 | 3.042329 | 3.042329 | 1.621 × 10⁻⁸ |

The [cold initial conditions](../source-catalogue/README.md) span
1.225 Myr and form no stars through a = 0.016. The
[dense controls](../wind-mpi/owners/README.md) span 0.263 Myr.
At 32³ the relative difference in any interval rate across rank
layouts or restart was at most 1.82 × 10⁻¹³. Maximum relative
baryon error against the cosmological inventory was 5.17 × 10⁻¹³.
The cloud content, tiny target stellar mass, early seed and loading
10⁸ are artificial. The agreement tests the measurement and preserves
the distinction between the two initial conditions. A resolved
cosmological sample, a halo catalogue and a resolution study are
still required for C3.

The [group catalogue](groups/README.md) checks those endpoints.
No dark group had more than one particle, including in the boxes
with 65,536 stars.

The [protocol](PROTOCOL.md) gives the checks. To replay from the
repository root without launching a simulation, run

```sh
d=benchmarks/cosmology/formation-history
python3 -B "$d/replay.py" | diff -u "$d/results.json" -
```
