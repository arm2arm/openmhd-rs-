# C03 Drift midplanes from archived cells

[Orszag–Tang at *t* = 1](vortex.png) · [Log magnetic energy](vortex-log.png)

[Periodic blast at *t* = 0.02](blast.png) · [Log pressure and kinetic energy](blast-log.png)

The [numerical archive](planes.npz) contains six binary64 arrays of shape
`(3, 64, 64)`. Each compares Athena++ constrained transport (CT) at 128³
restricted to 64³, then the [C03 Drift](../../m2/c03/RECOVERY.md#drift-28-case-review)
fixed and rigid-rest 64³ endpoints at `bdeda42e1f`, in that order. All
values are in code units in the laboratory frame of a periodic unit cube.
The ideal gas has γ = 5/3 and μ₀ = 1. These post hoc maps compare the
archived simulations only. They introduce no acceptance limits.

## What the arrays measure

[The plane reader](../../m2/c03/plot_c03_midplanes.py) averages layers
31 and 32 (zero based), a slab of width 2/64. Columns increase along *x*.
Rows increase along *y* for the vortex at *z* = 1/2 and along *z* for
the blast at *y* = 1/2. Pixel centres lie at (i + 1/2)/64.

Energy densities are formed **in the native cells before any averaging**.
Magnetic energy is ½|**B**|² from the three cell-centred components. It
does not measure unresolved field variance inside a cell. Kinetic energy
is |**P**|²/(2MV) for integrated momentum, mass and volume. The rigid
case uses **P** = **P**′ + M**U** and periodic translation **U**t with
**U** = (1/2, −1/4, 1/8). The [C03 remap](../../m2/c03/voronoi_cartesian_remap.py)
uses exact interval overlaps on this product grid. The kinetic projection
applies those weights one axis at a time. CT uses 2 × 2 × 2 volume means.

For each field, divide the sum of absolute differences over all 4096
pixels by the sum of absolute CT values. The differences include the
effects of projection and resolution as well as evolution.

| Array | Fixed vs CT | Rigid vs CT | Rigid vs fixed |
| --- | ---: | ---: | ---: |
| `vortex_magnetic_energy` | 15.70% | 20.47% | 11.06% |
| `vortex_dens` | 5.07% | 6.25% | 3.38% |
| `blast_dens` | 0.703% | 0.621% | 0.176% |
| `blast_press` | 7.75% | 7.40% | 0.648% |
| `blast_magnetic_energy` | 0.465% | 0.441% | 0.064% |
| `blast_kinetic_energy` | 12.10% | 11.00% | 2.98% |

Linear maps share each row’s complete range. Log maps use 0.001–0.3 for
vortex magnetic energy, 0.5–40 for blast pressure and 0.1–30 for blast
kinetic energy. Light grey indicates values below the lower limit.
[Display records](display.json) give counts, ranges and PNG hashes.
No values exceed the upper limits. Statistics retain all pixels.

## Provenance and replay

[The reduction record](reduction.json) pins inputs, output and individual
arrays (SHA-256 of little-endian binary64 values in C order). All 18
[previously displayed planes](../../../docs/images/c03_recovery_20261212/drift/planes.npz)
match exactly. The [original reducer](../../m2/c03/recovery/plot_comparison.py)
reproduced the twelve registered 16³ errors for each of the four
[Drift endpoints](../../../tests/reference/m2_c03_recovery/bdeda42e1f/).
Across all three blast grids the maximum absolute difference between total
energy density and the sum of magnetic, kinetic and 3p/2 is 3.20 × 10⁻¹⁴.

From the repository root, redraw with NumPy and Matplotlib alone.

```sh
P=benchmarks/mhd-archive/paper-planes
python3 -B "$P/plot.py" "$P" results/plane-display
```

[Full extraction](extract.py) requires the separately retained C03 recovery
files. Set `ARCHIVE` to the directory containing `ct/<fixture>/ct-n128.tab.gz`
and `bdeda42e1f/rec-<family>-n64-<motion>/reduction-*/`. Each reduction
needs `initial.txt`, `snapshot.txt`, `inputs/grid.npz` and `inputs/remap.json`.
Use the C03 review environment (here Python 3.12.13, NumPy 2.5.5 and
SciPy 1.18.1). The reader processes endpoints serially.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 \
  python3 -B "$P/extract.py" "$ARCHIVE" results/plane-replay
```
