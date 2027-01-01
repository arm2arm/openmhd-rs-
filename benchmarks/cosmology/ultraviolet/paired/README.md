# How synthetic UV changes the gas at matched source times

**At 64³ the gas ended with 7.86% more thermal energy on the
27-step schedule and 7.94% more on the 54-step schedule.** Each
percentage is the mean of three paired changes. The response was
larger at [32³](LOWER.md), where both changes were about 18%.
The thermal response depends on resolution.

[Explore the six 64³ pairs](evidence/both/paired.html) ·
[Protocol](PROTOCOL.md) · [Measurements](evidence/both/summary.json) ·
[All pairs](evidence/both/pairs.csv) · [Histories](evidence/both/evolution.csv) ·
[Replay](REPLAY.md)

## What changes with UV and what changes with the clock

Each of the 16 REANA runs followed gas and dark matter in the same
periodic 50 Mpc/h volume. They started at redshift four and reached
a = 0.205 after 57.93 Myr. The eight processes in each run used one
compute thread apiece. The [first UV comparison](../README.md)
had different accepted times across some histories. Here the two
members of each pair used the same initial conditions, seed and
binary64 source times. The 54-step schedule bisects the 27 intervals
in scale factor. The particle gravity clocks still respond to local
conditions.

| Gas cells | Steps | Seeds | Final gas heat | Gross stellar formation and mean SFR density | Particles born in each background, in seed order |
|---|---:|---|---:|---:|---|
| 32³ | 27 | 17 | +18.015% | Undefined | 0 |
| 32³ | 54 | 17 | +18.099% | Undefined | 0 |
| 64³ | 27 | 17, 18, 19 | +7.856% | −0.460% | 2, 0, 2 |
| 64³ | 54 | 17, 18, 19 | +7.943% | −0.368% | 2, 1, 1 |

The columns with percentages use (illuminated − dark) / dark for each
pair, followed by the arithmetic mean. A zero denominator leaves the
percentage undefined. Gross formation integrates the source prescription.
The mass in sampled stellar particles changes discretely. For a given
seed and clock, switching on UV never changed the birth count. Halving
the interval increased gross formation by 4.73–5.98% at 64³ and changed
the count for two seeds. The response to the clock is larger than the
measured UV effect on this quantity. These small counts cannot establish
a converged cosmic star formation rate.

At 64³, 14 cells ended above the star formation threshold in every run.
At 32³ none did. No seeded black hole accreted after insertion at
a = 0.202. The gas fraction matched within every UV pair. The peak
relative baryon error was 4.37 × 10⁻¹⁴ and the largest scaled thermal
source residual was 5.78 × 10⁻¹⁶, both below 10⁻⁹. The seed 17
27-step illuminated history reproduced the earlier uninterrupted gas,
dark matter, stellar and source records exactly. No physical UV
background or reionization history is tested here.

## Execution and replay

Eight of the 16 first attempts reached the one-hour worker limit.
Their [timing records](evidence/both/timeouts.json) and
[attempt identifiers](evidence/both/attempts.json) are retained.
Each retry used the identical case digest with a four-hour limit.
Only complete trajectories enter the [case archive](evidence/both/cases.json).
The [analysis and rendering receipts](evidence/both/receipts.json)
identify the original inputs and outputs.

For 64³ the [secondary timing study](TIMING.md) covers 486 intervals
and 3,888 per-process reports. A new process group read the checkpoint
at every interval. The median share spent loading was 27–36% of driver
time across the four groups. Peer time, including waiting, was 59–72% of aggregate
rank time. The timings overlap. All eight ranks ran in the same
shared-memory domain, and the jobs had variable throughput. See
[the timing input](evidence/timing-64/timing-input.json),
[interval data](evidence/timing-64/intervals.csv), [profiles](evidence/timing-64/timing.json)
and [receipt](evidence/timing-64/receipt.json).

On a Linux REANA worker, stage this directory together with the original
[reference cases](../evidence/cases.json) in the same directory structure.
Use one CPU, 2 GiB and Python 3. Run the following command at the workspace
root.

```sh
python3 -B benchmarks/cosmology/ultraviolet/paired/replay.py
```

The [REANA replay](evidence/both/replay.json) passed. The
[reader](replay.py) checks all retry plans, binds the timing rows
to the physical case digests, then regenerates the comparisons and
offline report from the saved inputs. It compares all five archive
files byte for byte. Rebuilding the timing rows themselves requires
the original process logs as described in [TIMING.md](TIMING.md).
