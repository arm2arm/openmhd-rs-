# Paired divergence results

[PROTOCOL.md](PROTOCOL.md) fixes the quantities and limits. The raw rows are in
`rows/`. Apply the limits with
`python verdict.py rows/localized.txt rows/static-wave.txt`, and add
`--fine` as the first argument for the 32³–128³ amendment.

## Localized fields, seed 1 mesh

| Field | Meshes | Field L1 error | Field order | Paired orders | Verdict |
|---|---|---|---|---|---|
| `xy` | 16³, 32³, 64³ | 27.97, 8.78, 2.16% | 1.803 | 1.70, 1.70, 1.78 | **failed** |
| `xyz` | 16³, 32³, 64³ | 30.95, 9.87, 2.44% | 1.785 | 1.62, 1.62, 1.73 | **failed** |
| `xy` | 32³, 64³, 128³ | 8.78, 2.16, 0.34% | 2.342 | 2.27, 2.28, 2.20 | passed |
| `xyz` | 32³, 64³, 128³ | 9.87, 2.44, 0.39% | 2.313 | 2.15, 2.17, 2.09 | passed |

Paired orders are for `cell_ls`, `face_mean` and `face_limited`. The second
verdict was registered after the first had failed and before any 128³ run. It
does not replace the first.

The local field order still rises with resolution: about 1.7, 2.0 and 2.7 from
16³ to 128³. These meshes therefore do not establish an asymptotic order.

The older strict rule asks the raw RMS to fall at each refinement. On
32³–128³ it still fails for `face_mean` on `xyz`: 0.2047, 0.2209, 0.2103.

The 128³ reference program reproduced the certified 64³ averages to 9.3e-16
(`xy`) and 1.9e-16 (`xyz`), against a limit of 1e-12.

## Static wave

All four wave and mesh combinations pass on 16³–64³.

## Evolved waves

States of the C02 matrix after one full period, `rows/evolved.txt`.

| Families | Meshes | Verdict |
|---|---|---|
| regular cells, fixed and rigid (4) | 16³, 32³, 64³ | passed |
| regular cells deforming, all displaced cells (8) | 16³, 32³ | no verdict, all checks passed so far |

The normalized paired error at 64³ is 0.008–0.019%, against a limit of 2%. The
older strict rule fails for `face_limited` in three of the four families.

At 32³ the largest single-cell value on displaced cells reaches 1.2e-2. The
limit of 1e-2 applies at 64³.
