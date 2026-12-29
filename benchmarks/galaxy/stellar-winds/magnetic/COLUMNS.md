# Gas columns that continue through the atmosphere

**Registered 27 December 2026 before the first run. Frame zero only.**
The [layered start](LAYERED_FRAME.md) failed, and the [location
diagnostic](LOCATIONS.md) placed its errors where the disc meets the
atmosphere. This page tests one change to the atmosphere. The gas sample,
stars, dark matter, field and every limit stay the same.

## What went wrong

These two explanations come from the site generator. The run below tests them.

- **Inner disc.** Gas columns stand 100 pc apart and end at 140 pc for
  radii below about 4.4 kpc. The random fill may start at 160 pc. A site
  above the middle of four columns is closer to the space between them than
  the columns are, down to roughly 90–100 pc. Atmospheric cells therefore
  reach into the 125 pc field. All 194 excessive peaks were in gas cells at
  50–125 pc that touch the atmosphere.
- **Outer disc.** The protected layer thins beyond 9 kpc and ends near
  10.6 kpc. The volume rule asks for spacings that fit between columns, so
  the fill can place sites in the gaps down to the midplane. One such cell
  touches many thin layers. 809 of the 849 oversized neighbourhoods were
  beyond 9 kpc.

## The change

Each gas column has a sequence of nominal bins that grow by at most 25%
until they are as tall as the column is wide. The gas uses the bins whose
centres lie below its surface. The atmosphere now takes the following bins
of the same sequence, up to the second cubic one. The random fill starts
after that, with the column width as its base length at every column site.
Its slope, clearance, random stream and limits are unchanged. A clearance
of 1.15 widths leaves no room in a gap whose centre is at most 0.87 widths
from the nearest site.

From the column plan I expect about 446,000 atmospheric sites on columns.
The random fill adds an unknown number. The limit for it stays 999,999.

## Checks before the frame

Run each control in its own REANA workflow, one CPU, one thread, 4 GiB.
Repeat the fourteen controls of the [location diagnostic](LOCATIONS.md)
and add three.

- `columns_continue_until_their_cells_are_cubic`: the gas and atmosphere
  bins of one column join without a gap or a repeated bin.
- `continuation_matches_the_gas_columns`: every new site stands on a gas
  column, above its gas and above 140 pc.
- `fill_stays_out_of_the_columns`: the new base length keeps the fill out
  of a small block of columns. The earlier rule must enter the same block.

Then run the thermal start alone with the resources of the last frame, four
CPUs and 12 GiB, through [`columns-frame.sh`](columns-frame.sh). The disc and
body digests must match the earlier ones. All [limits](LAYERED_FRAME.md#measurements)
apply unchanged, including at most 256 owners for every real cell. The
report also gives the number of gas cells that still touch the random fill,
the smallest radius where that happens, and the error locations. Run the
kinetic start only if the thermal one passes.

## First attempt at the controls

At `4d2edd904` 16 of the 17 controls passed on REANA and
`fill_stays_out_of_the_columns` **failed**
(`oc3-collib4d2edd9-gaps.1`). The new base length kept the fill out of the
block. The earlier rule did not enter it either, so the test showed no
difference between the two. I had put the block at the centre of the disc,
where a separate rule keeps every random site away from the plane out to
9 kpc. That zone ends at 10.6 kpc.

The block now sits at 11 kpc, where the oversized neighbourhoods were found.
Its size, its layers and both assertions are unchanged, and so is the
generator. The frame waits until all 17 controls pass at one commit.

## Result of 27 December 2026

**All 17 controls and both starts pass at `5064f3226`.** The thermal and the
kinetic galaxy give the same numbers in every printed digit. REANA never started
the controls `raw`, `counts` and `sparse`, so they were submitted again in the
group `colsib`. The corrected gap test shows that the earlier rule does enter
the gaps between outer columns and the new one does not.

| Check | Limit | Before | Now |
|:---|---:|---:|---:|
| Neighbourhoods above 256 cells | 0 | 849 | 0 |
| Missing curls | 0 | 7 | 0 |
| Recovered peak (μG) | 0.099–0.101 | 0.14392 | 0.0998191 |
| Largest magnetic / thermal pressure | < 1 | 1.324 | 0.000879109 |
| Vector error | 0.1 | 0.109573 | 0.0217683 |
| Magnetic energy / analytic | 0.9–1.1 | 1.01934 | 0.983901 |
| Energy in the atmosphere / analytic | < 0.01 | 0.00437678 | 0 |
| Gradient divergence | 0.1 | 0.0797297 | 0.000758026 |
| Face divergence | 0.1 | 0.0261977 | 0.000758026 |

The mesh has 2,721,851 cells: 2,181,464 gas, 446,360 atmosphere on columns, as
predicted, and 94,027 random. `python3 columns_report.py` repeats this table
from the [stored outputs](layered/columns.json.xz). The next test asks whether
the layers [survive motion and merging](MOVED.md).

## What a pass would not show

This start is a static mesh. In the last frame 2,140,571 of 2,181,464 gas
cells were candidates for merging, because their masses are far below the
50,000 solar mass target. Together with split candidates they held 99.6% of
the magnetic energy. The first adaptation step could remove these layers.
A pass therefore leads to a test of adaptation and motion over short times,
before any matched control or magnetic evolution.

I wrote this change and its tests. No one else has reviewed them.
