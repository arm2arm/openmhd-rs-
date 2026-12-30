# Interface preserves the ordering on the inherited state

This test isolates the effect of replacing [Pressure](../pressure-contrast/README.md)
with [Interface](PROTOCOL.md#interface) on the same initial gas,
potential and magnetic field. The initial state is the paired
Drift gas and Local magnetic state at 11/1024, with pressure
recovered at fixed total energy. Each trajectory then advances
its own gas and field together through 13/1024. The published
axial lines are clipped at these early times.

## Two common intervals

The mean absolute axial component is divided by each grid's
initial RMS field. The table gives N = 32 minus N = 16 in
millionths of that ratio. A common tick is 1/1024 of a crossing,
one step on the coarse grid or two on the fine grid.

| Rule | Tick 11 | Tick 12 | Tick 13 | Change 11–12 | Change 12–13 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pressure | +1.287899 | +0.308200 | −3.882964 | −0.979699 | −4.191165 |
| Interface | +1.287899 | +5.615549 | +10.983177 | +4.327650 | +5.367628 |

The [geometric rule](../rim-coupled/README.md) reached +23.442746
at the same endpoint. Its face choices used the known tube axis
and radius. Neither of the rules above reads these quantities.

## Which cells triggered a correction?

![Measured opening fields with marked cell centers for both rules](locations.png)

Pressure marked cells even in very weak fields. The two-sided
rule recognized more of the older rim on both grids. Weak
fluctuations far from strong material still triggered some
marks in the corners on the fine grid. Cell centers near the
axis also triggered both rules.

At the opening of tick 11, the following are full-volume counts.
The median is B·B/(0.001)² over marked cells. The overlap uses
the earlier geometric face band at 0.2375 ≤ R < 0.3625,
applied after selection only. This band contains 6,464 faces at
N = 16 and 51,680 at N = 32.

| N | Rule | Marked cells | Median | Local faces | In rim | Rim covered |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 16 | Pressure | 1,392 | 0.805522 | 6,656 | 2,160 | 33.42% |
| 16 | Interface | 1,856 | 0.539190 | 7,312 | 4,592 | 71.04% |
| 32 | Pressure | 10,880 | 0.000485 | 53,568 | 20,128 | 38.95% |
| 32 | Interface | 9,760 | 0.342014 | 39,488 | 26,560 | 51.39% |

## Tradeoffs

The table gives Interface minus Pressure multiplied by 10⁶.
Energy loss is one minus the retained magnetic energy fraction.
Translation is the mean vector error against the displaced seed
curl divided by 0.001. The final columns give differences of
raw RMS divergence in code units. Interface increased the loss
and translation error and reduced all three RMS measures in
every row.

| N / tick | Energy loss | Translation | Linear LS | Arithmetic | Limited |
| --- | ---: | ---: | ---: | ---: | ---: |
| 16 / 12 | +192.26566 | +35.27109 | −0.11242 | −0.11242 | −0.13074 |
| 16 / 13 | +374.88002 | +65.17920 | −0.20666 | −0.20666 | −0.23373 |
| 32 / 12 | +120.19050 | +4.24753 | −0.15264 | −0.15264 | −0.67442 |
| 32 / 13 | +231.46089 | +11.51648 | −0.26164 | −0.26164 | −1.11991 |

## Controls and scope

The nine individual Rust controls and four graph, clock and
stage checks passed before the four inherited trajectories.
Both comparison controls passed before the from-seed trajectories.
The recompiled Pressure controls reproduced the prior marking
decisions, flux and stage records, complete accepted frames and
compressed archive hashes. All four short archives were retrieved
and the independent vector reader reproduced each recorded value.
The largest normalized gas budget error across these short runs
was 4.8752 × 10⁻¹⁴. The largest opposite exchange discrepancy
was 5.2736 × 10⁻¹⁶.

The four workflow IDs begin with `om26-itedge6d3b56bfs`.
Append `16-pressure16.1`, `16-interface16.1`,
`32-pressure32.1` or `32-interface32.1`. See the [replay
guide](REPLAY.md) for all commands and how to verify the
stored vectors. These measurements do not predict the response
to changing the earlier history by evolving from the seed.
