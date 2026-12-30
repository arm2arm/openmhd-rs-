# For the sheet solver owner

All five replacement histories fail as replays. The [archived comparison](../sheet.json)
at 23:38 UTC on 29 December 2026 finds **different step counts** before
cooling turns on. These exceed even the last-digit allowance for totals
in 52e2d160090514b2f58915ca5cdc0e5d5a1c1ba5. The 256² result is separate.

| γ | Ωτ | First clock split | Steps, original → fast | Halved trials | Peak density | Q |
|---|---|---:|---|---|---|---|
| 2 | 10, 20, 50 | 8.25 | 5580 → 5547 | 4 → 2 | 3.274887145 → 3.274873758 | 2.715169188 → 2.715169134 |
| 5/3 | 20, 50 | 8.5 | 5027 → 4949 | 7 → 2 | 4.407772343 → 4.407776240 | 2.454378364 → 2.454378050 |

The first smaller γ = 2 difference is the potential at 1.75,
−0.1256496085 → −0.1256496086. Changing reduction order can
account for a last-digit difference, but the counters are integers.
See the exact TSV rows at each clock split in [the archive](../sheet),
line 35 for γ = 2 and line 36 for 5/3, and the previous line for
the last matching clocks. The new runs are separate trajectories.
Do not splice the histories or use new checkpoints in the old solver.

| Source | SHA-256 of sheet-turbulence example source | External Linux binary SHA-256 |
|---|---|---|
| 533b933fe97da84dc4b4fc7a51ac446f76754a5b | d3853d6bb2f431bed55a290dff66ef7f638e8e7af169ed5e378b5562adfa4022 | db89652d614a0250c282c6575c42662562fe3391c7079a1b39d87b6d8a61eb6e |
| 1705bdaecbaed51407890f6dbc53761f867c5e24 | a116b3290dcd65a53184410cfc38c660d7ab0ae75d16cc3317b96ffeee0f299a | 6548b6d27e33d6092035cc729b0bfa6c27d260a4df6f2c7c89daf9c2d02ec866 |

The candidate change first appears in b8766e6b6b0791ed683e2e72b1cab7af3160e480.
At 1705bdaec, crates/mhd-vector-pot/src/shearing.rs lines 915–922,
the solver skips the cleaning timestep test when div A and φ are
both exactly zero. In a field-free sheet, the old test still capped
dt at 0.15 √(Δx Δy/π)/cs. The driver retries a rejection at half dt
and holds the reduced step for up to 32 steps. A single skipped test
can thus change many later accepted steps. The [isolation protocol](PROTOCOL.md)
tests this hypothesis without touching the continuing calculations.

The later external revision a716cbd0d7605d6f4c554f9259e48d88adc31470
(30 December, 00:10 UTC) attributes the split to the guard and
removes the requirement that the histories repeat. It describes a
256² speed comparison through 14. The 512² replay verdicts here
retain the earlier requirement from 52e2d1600. Neither that change
nor the [runtime amendment](EXTENSION.md) changes the original
hydrodynamic measurements or the criteria of the guard study.
