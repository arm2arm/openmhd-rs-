# Magnetic cloud budgets through fixed surfaces

The gravity and stationary-control runs passed the [22 original checks](baseline.json)
and the [surface comparison](balances.json) on REANA. Seven checks
of the ledger and reader preceded both runs. The [receipts](rows/provenance.json)
identify the release build and all nine workflows. The initial field was
uniform and vertical. The gas was at rest. The two volumes use fixed
unions of whole cells in the same 8³ magnetized box.

| Gravity on, t = 0.125 | Core | Offset |
| --- | ---: | ---: |
| Fractional mass gain | 0.0640303 | 0.0266393 |
| Inward mass | 0.00242227 | 0.000988642 |
| Outward mass | 0 | 3.79 × 10⁻¹⁹ |
| Final / initial magnetic energy | 1.107984 | 1.052323 |
| Largest normalized angular momentum residual per step | 4.21 × 10⁻¹⁹ | 1.16 × 10⁻¹⁸ |

In the core, the net energy carried across faces was 0.000362715 and
gravity added 0.0000557914. The total agrees with the change in stored
MHD energy. The control had no measurable mass gain or magnetic energy
change. Because the volume is fixed, the field-energy change includes
transport through its surface. The observed mass gain gives no evidence
of an escaping wind. Rotation, extended collapse and a resolved outflow
remain outside this comparison.

See the [protocol](PROTOCOL.md) for units, normalization, torque arms,
and how the two stages resolve changes of direction. Rerun both readers
from this directory with

```sh
python3 -B ../gas-blob/check.py --magnetic rows/gravity.txt rows/control.txt
python3 -B check_surface.py rows/gravity.faces.gz rows/control.faces.gz rows/gravity.txt rows/control.txt
```
