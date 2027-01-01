# How ordinary gas joins the two-phase model

**A pressure match at 10⁴ K is possible at all 11 sampled epochs for both
backgrounds. A match at the temperature where heating balances cooling
is available across the full density search at just four illuminated
epochs.** Keep the existing star formation calibration in cosmological
runs. These are diagnostics of the public synthetic field, with no
physical reionization table.

[Registered design](PROTOCOL.md) ·
[110 comparisons](evidence/comparison.csv) ·
[Detailed reduction](evidence/overview.json) ·
[Case records](evidence/receipts.json) · [Workflow records](evidence/workflows.json) · [Replay](#replay)

The [wind-enabled comparison](volume/README.md) repeats the pressure
match with the 25% energy reservation used in the expanding boxes.
Its fixed threshold is 0.049076 H cm⁻³. The thresholds below refer to
the separate calculation with no wind reservation.

## Thresholds

The 22 REANA comparisons use binary64. Each compares five prescriptions.
The two backgrounds are zero UV and a public synthetic history at
q = log₁₀(1 + z) = 0, ⅛, …, 1, plus the paired box endpoints a = 0.2
and 0.205. Here a = 1/(1+z) is the scale factor. The synthetic field is dark at a = 0.1. All six inventory
controls passed first. The reduction used source `d4a6f64ef` and workflow
`om26-onset-1080da3a02-summary.1`.

| Ordinary energy used for matching | Background | Eligible matches | Threshold range in H cm⁻³ | EOS samples |
| --- | --- | ---: | ---: | ---: |
| Network ionization at 10⁴ K | Zero UV | 11 of 11 | 0.657622–0.660411 | 2,827 |
| Network ionization at 10⁴ K | Synthetic | 11 of 11 | 0.202802–0.657622 | 2,827 |
| Thermal balance | Zero UV | 0 of 11 | Unavailable | 0 |
| Thermal balance | Synthetic | 4 of 11 | 0.224537–0.801178 | 1,028 |

The current zero-UV, fully ionized reference gives 0.130286 H cm⁻³.
Against the prescribed ionized energy, that fixed calibration still gives
pressure errors from −0.4409% to +8.3081% in the synthetic history.
At a = 0.2 and 0.205 the ordinary 10⁴ K match would give 0.237238 and
0.233989 H cm⁻³ respectively. Changing to those thresholds would
change the gas eligible to form stars. No paired run was recalibrated.

At the selected joins the largest relative pressure discontinuity against
the chosen ordinary target was 5.56 × 10⁻¹⁶. The maximum independent
pressure difference over checked samples was 2.45 × 10⁻¹⁵ relative.
All selected crossings had the restoring sign and positive sampled
pressure slopes. Gas at threshold remained ordinary. At slightly greater
density only the cooler probe entered the two-phase state.

## Where the thermal comparison failed

The zero-UV cases and the dark synthetic endpoint had no ordinary thermal
root on the registered temperature interval. Six illuminated cases had
a pressure crossing alongside density nodes without a usable ordinary
state. The independent Python reference could not bracket thermal balance
over the whole density range in any of the six cases. They remain
failed comparisons. A root on part of the density interval cannot
satisfy the original coverage rule.

Neither a sign scan nor agreement between the two equilibrium solvers
certifies a continuous branch or its time-dependent stability. A
calibration change would require further review and new runs.

## Why the low-density end has gaps

Six [independent REANA diagnostics](gaps/PROTOCOL.md) examined the
temperature endpoints at every density, then all 1,281 temperature nodes
at each gap. In every case the gaps started at the lowest density and
were consecutive. At all 854 affected density nodes, photoheating at
1,000 K exceeded atomic cooling. Adding the signed Compton loss changed
the net sign to cooling. At every higher sampled temperature the total
loss remained positive. A root below the lower limit would fall outside
this search.

| Synthetic field | Missing nodes of 1,537 | Lowest sampled H cm⁻³ with a bracket | Unselected pressure crossing in H cm⁻³ |
| --- | ---: | ---: | ---: |
| [q = 0.500](gaps/synthetic-q4/result.json) | 41 | 2.091 × 10⁻⁸ | 0.176343 |
| [q = 0.625](gaps/synthetic-q5/result.json) | 105 | 6.612 × 10⁻⁸ | 0.224471 |
| [q = 0.750](gaps/synthetic-q6/result.json) | 169 | 2.091 × 10⁻⁷ | 0.315805 |
| [q = 0.875](gaps/synthetic-q7/result.json) | 259 | 1.055 × 10⁻⁶ | 1.367974 |
| [a = 0.200](gaps/synthetic-a200/result.json) | 143 | 1.310 × 10⁻⁷ | 0.272750 |
| [a = 0.205](gaps/synthetic-a205/result.json) | 137 | 1.176 × 10⁻⁷ | 0.264709 |

The independent bisections reproduced each detected pressure crossing
within 6.0 × 10⁻¹⁵ relative. That agreement helps explain the failures
without changing the original selection or extending the rate interval.

## Replay

On a Linux REANA worker, stage this directory together with the
[specific-rate reference](../reference/reference.py) at the same relative
path and run the following command at the repository root. One CPU and
2 GiB suffice. Python 3 uses only the standard library.

```sh
python3 -B benchmarks/cosmology/ultraviolet/onset/replay.py
```

The [reader](replay.py) checks the six control and 22 comparison records
against the workflow receipts. It reruns the original reduction in an
empty directory and compares all three outputs byte for byte. It then
checks the 854 density rows against the six independent gap reports,
their input digests and the thermal decisions in the reduction. The
[verified REANA replay](evidence/replay.json) reproduced all three
outputs and retained all six failed comparisons.

To repeat one of the gap scans, start a separate REANA job for each of
the six cases. In an empty directory stage `plan.json` from the chosen
case alongside [audit.py](gaps/audit.py), the [gap protocol](gaps/PROTOCOL.md),
[compare.py](compare.py) and [reference.py](../reference/reference.py).
The staged protocol file must have the name `PROTOCOL.md`. Supply the
recorded plan digest from [workflows.json](evidence/workflows.json).

```sh
python3 -B audit.py "$PLAN_SHA256"
```

Compare `unavailable.json` and `result.json` with that case's saved
outputs. These are independent Python diagnostics. The original Rust
[driver](../../../../crates/galaxy-ism/examples/uv-onset.rs), [build](prepare.py)
and [workflow staging code](stage.py) are available for new measurements.
Keep each label and source revision distinct. No physical UV table is
needed for this study.
