# Do the thin gas layers survive the first steps?

**Registered 27 December 2026 before the first run. No magnetic field evolves.**
The [column mesh](COLUMNS.md) passes every frame-zero limit at rest. The galaxy
code then moves its cells with the gas and merges light ones. A cell may merge
if it is lighter than half the target of 50,000 solar masses, smaller than
20,000 kpc³ and less than four times as large as its smallest neighbour. That
holds for 2,148,648 of the 2,181,464 gas cells at the start.

## Runs

Both runs start from the accepted thermal galaxy and take eight steps of
gravity, gas, cooling and star formation with the settings of the fivefold
runs. `with` keeps the merging rule. `without` turns off merging and
splitting and changes nothing else. Each is one REANA workflow with 16 CPUs
and 24 GiB, through [`moved.sh`](moved.sh).

## Measurement and limits

At steps 0, 1, 2, 4 and 8 the initial potential is put on the present mesh and
the [frame-zero limits](LAYERED_FRAME.md#measurements) are applied unchanged.
A run passes if all of them hold at every one of these steps. Total mass
must stay the same to 10⁻¹¹.

Every step also reports, without a limit, the number of cells, the original
gas cells left, the cells inside the field region, merges and splits, and the
wall time.

## How to read the outcome

| `with` | `without` | Meaning |
| --- | --- | --- |
| pass | pass | The layers last this long. Test a longer time next. |
| fail | pass | Merging destroys the layers. The rule has to follow the mass of each layer. |
| fail | fail | Motion alone spoils the mesh. |

The limits describe how well a mesh can hold one given field. They do not
follow a field in time. Atmosphere is recognised by its lack of metals, so gas
that mixes into it no longer counts as atmosphere and the leakage can be
underestimated. Eight steps are far shorter than one rotation.

## Result, 27 December 2026

**Both runs fail, so motion alone spoils the mesh. Merging makes it happen
sooner.** The runs used `8aea3f907`. The unchanged outputs are
[with.txt](moved/with.txt) and [without.txt](moved/without.txt).

| Step | Peak, with (μG) | Vector error, with | Verdict | Peak, without (μG) | Vector error, without | Verdict |
| ---: | ---: | ---: | --- | ---: | ---: | --- |
| 0 | 0.0998 | 2.2% | pass | 0.0998 | 2.2% | pass |
| 1 | 0.671 | 3.7% | fail | 0.0998 | 3.2% | pass |
| 2 | 1.073 | 4.6% | fail | 0.0998 | 3.7% | pass |
| 4 | 0.176 | 11.2% | fail | 0.192 | 11.6% | fail |
| 8 | 1.950 | 25.2% | fail | 2.263 | 24.7% | fail |

At step 8 both also exceed the limits on the pressure ratio (5.8 and 5.4) and
on the divergence (0.22 and 0.20). Merging left 1,941,591 of 2,721,851 cells
after eight steps. A step took 74–102 seconds in either run.

## Where the field is lost

A diagnostic without a limit, `moved.sh where`, repeats the run without
merging. It applies the same limits after every step and saves position, shape, gas state
and field of each cell with r < 9.5 kpc and |z| < 0.25 kpc.

A bad cell differs from the exact field by more than 0.02 μG, a fifth of the
largest value. There are 0, 2,501, 25,893, 57,359 and 156,331 of them at steps
1, 2, 3, 4 and 8. All lie within 5 kpc of the centre. They first appear at the
top of the gas layers, 100–125 pc from the middle plane, and have reached about
50 pc by step 8. None lies below 40 pc. They hold 69% of the error at step 8.

These cells were steered. The gas code pushes a site back towards the centre of
its cell once it is 0.225 cell radii away. That is 5 pc here, little for a cell
100 pc wide but as much as its thickness. Of the cells that slipped this far,
9–59% were bad one step later, against less than 0.2% of the others.

### Without steering

`moved_unsteered` lets the sites follow the gas and never corrects them. It ran
on a cluster node with 24 threads, not on REANA. Its start file is
the same to the last byte as in the REANA runs. The output is
[unsteered.txt](moved/unsteered.txt).

| Step | Peak (μG) | Vector error | Pressure ratio | Verdict |
| ---: | ---: | ---: | ---: | --- |
| 1–6 | 0.0998 | 3.1–3.2% | up to 0.067 | pass |
| 7 | 0.0998 | 3.3% | 0.19 | pass |
| 8 | 0.273 | 3.4% | 0.46 | **fail**: 5 failed fits, 4 long supports |

Steering is the main cause, but the mesh also needs it. At step 8, 765 cells are
bad and 728 of them lie within 1 kpc of the centre. All failed fits are within
0.3 kpc, where the gas moves up or down with up to 50 km/s. Sites there lie one
to two cell radii from the centres of their cells.

## Steering flat cells as layers

**Registered 27 December 2026 before the run.** Two sites on top of each other
are a thickness t apart in cells of width w. If one slips sideways by s, their
face tilts by s/t, and its edge moves by half a thickness at s = t²/w. That is
0.25 pc here. `Motion::Layered` therefore splits the offset of a flat cell:

- **Across the layer** the offset is compared with the thickness, with the
  limits that the present rule has for a cube. The push is a third of the
  present one, because the time step is three times longer for a flat cell.
- **Along the layer** the offset is compared with the width. The push is the
  offset times the velocity gradient. The speed of sound is left out, since it
  differs from layer to layer and would shear the stack.

Thickness and width come from Σ A d dᵀ / 2V over the faces, with the area A and the
vector d from site to site. The rule acts fully on cells more than four times as
wide as thick. It fades out until the thickness is half the width. Rounder cells keep
the present rule to the last bit. `Motion::Flow` stays the default.

`moved_layered` repeats the eight steps without merging. **It passes if the same
limits hold after every one of the eight steps.** No constant of the rule was
fitted to these steps, and none may be changed after the run without saying so.

### Result, 27 December 2026

**The run fails from step 5 on.** It used `bcc50d5f6` on a cluster node with
24 threads. The output is [layered.txt](moved/layered.txt).

| Step | Peak (μG) | Vector error | Pressure ratio | Verdict |
| ---: | ---: | ---: | ---: | --- |
| 1–4 | 0.0998 | 3.1–3.3% | up to 0.058 | pass |
| 5 | 0.114 | 3.4% | 0.36 | **fail** |
| 6 | 0.113 | 3.6% | 0.64 | **fail** |
| 7 | 0.268 | 3.7% | 0.89 | **fail** |
| 8 | 0.462 | 3.9% | 1.62 | **fail** |

At step 8 there are 4,197 bad cells, against 156,331 with the present steering
and 765 without any. No fit fails. The steps differ in length, so the three runs
end at 0.81, 0.56 and 1.15 Myr. The new rule therefore loses the field earlier
than no steering in both steps and time.

Of the bad cells, 99.7% lie within 2 kpc of the centre. Most sit in the top of the
stack, 105–125 pc from the middle plane, where the gas borders on the atmosphere.

The gas in neighbouring layers moves in the plane with speeds that differ by
0.1–1 km/s. In 1 Myr that is 0.1–1 pc, about the slip that moves the edge of a
face by half a layer. The columns therefore break up even if every site follows
its own gas exactly, as in the run without steering. The push along the layer
probably adds to the slip, but this was not tested separately.

## Moving whole columns together

**Registered 28 December 2026 before the run.** `Motion::Columns` steers each cell
as `Motion::Layered` does. All sites of a column then get the same velocity
sideways: the mean of the column by mass. Along the column each site keeps its
own motion. The gas that slides past the sites flows through the faces.

Two cells belong to one column if one of them is less than half as thick as it is
wide, and the sites lie on top of each other, with less than a quarter of that
width between them sideways. Columns are found anew at every step. The rule needs
the whole mesh in one process. `Motion::Flow` stays the default.

A test of the motion alone came first. It moved the sites within 1 kpc with the gas
speeds saved in the run without steering, and looked at the cells within 0.7 kpc
after 1.15 Myr. With its own gas for each site, half of the cells had their site more
than one radius off the centre. With whole columns, none had. That test has no flow
through faces and no field.

`moved_columns` repeats the eight steps without merging. **It passes if the same
limits hold after every one of the eight steps.** No constant of the rule may be
changed after the run without saying so. A pass would cover about 1 Myr, much less
than one rotation, and would not cover merging.

### Result, 28 December 2026

**The run passes all eight steps, but it covers only 0.33 Myr.** It used
`8e66321e8` on a cluster node with 24 threads. The output is
[columns.txt](moved/columns.txt).

| | Present steering | Layered | No steering | Columns |
| --- | ---: | ---: | ---: | ---: |
| Bad cells at step 8 | 156,331 | 4,197 | 765 | 0 |
| Peak at step 8 (μG) | 2.263 | 0.462 | 0.273 | 0.0998 |
| Vector error at step 8 | 24.7% | 3.9% | 3.4% | 3.1% |
| Time at step 8 (Myr) | 0.56 | 0.81 | 1.15 | 0.33 |
| First failed check (Myr) | 0.17 | 0.52 | 1.15 | none |

At equal times this beats only the present steering. The layered rule and the run
without steering also still passed at 0.33 Myr. The eight steps therefore do not
show that the columns last longer than those two.

The steps are shorter because the gas above the disc does not turn with it. More than
150 pc from the middle plane and within 5 kpc of the centre, this gas slides past
the columns at up to 207 km/s, and the time step has to resolve that. It was
0.049 Myr at first and 0.035 Myr at step 8. Without steering it grew to 0.19 Myr.

## The columns for a longer time

**Registered 28 December 2026 before the run.** `moved_columns_longer` continues
from the same start with the same rule and limits. It applies the limits at every
fourth step until 3 Myr, or until the first failure. **It passes if they hold at every
check until 1.2 Myr**, which is longer than any other run held the field. The time
reached is reported in any case. The total mass has to stay the same to 10⁻¹¹.

### Result, 28 December 2026

**The run fails. The limits held until 0.56 Myr and not at the next check, 0.67 Myr
(step 20).** It used `562198e59`. The output is
[columns-longer.txt](moved/columns-longer.txt).

| Step | Time (Myr) | Peak (μG) | Vector error | Pressure ratio | Verdict |
| ---: | ---: | ---: | ---: | ---: | --- |
| 4 | 0.18 | 0.0998 | 3.1% | 0.0013 | pass |
| 8 | 0.33 | 0.0998 | 3.1% | 0.0014 | pass |
| 12 | 0.45 | 0.0998 | 3.1% | 0.0014 | pass |
| 16 | 0.56 | 0.0998 | 3.1% | 0.0014 | pass |
| 20 | 0.67 | 21.0 | 6.8% | 121 | **fail** |

**The cells are still good. The fit that measures the field lost its neighbours.** The
1,015 bad cells lie within 2.4 kpc of the centre, in intact columns, in four narrow
directions. Their sites are typically within 1% of a cell radius of the centre.
The fit uses two rings of neighbours, but none farther than 4h, with h the cube root
of the volume. As the layers settled, h fell from 36.8 pc to about 35 pc and
4h from 147 pc to 140 pc. The diagonal columns are 1.41 widths away, about 139 pc. Without
them a quadratic fit cannot tell the two directions in the layer apart. All bad
cells have 4h below 141.6 pc, and none of the 51,000 others in that part of the disc is bad.

A separate fit of the saved potential, outside the galaxy code, chose neighbours by
distance only. It gave these errors in the bad cells:

| Run | Bad cells | Tested | Still bad with 4h | Still bad with 5h | Largest error with 5h (μG) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Columns, step 20 | 1,015 | 1,015 | 1,009 | 0 | 0.0013 |
| No steering, step 8 | 765 | 765 | 6 | 0 | 0.0099 |
| Layered, step 8 | 4,197 | 1,500 | 21 | 5 | 0.030 |
| Present steering, step 8 | 156,331 | 1,500 | 10 | 0 | 0.015 |

In the three earlier runs the 4h limit is not the cause. There the tilted faces
probably hide near neighbours from the two rings. This check looks at single
cells and does not replace the limits on the whole field.

## All four motions with a wider choice of neighbours

**Registered 28 December 2026 before the runs, after the failure above was understood.**
`Choice::Wide` adds cells to the fit of a flat cell: those within 1.7 widths along the
layer and 2.5 thicknesses across it that can be reached in four steps from cell to
cell. Rounder cells keep their fit. The verdicts above stay as they are, since they
belong to the registered fit.

`longer_columns`, `longer_unsteered`, `longer_layered` and `longer_present` start from
the same galaxy, without merging. They apply the unchanged limits at the start and at every
fourth step until 3 Myr, with the old fit and with the wide one. **A motion passes if
the limits hold with the wide fit at every check until 1.2 Myr.** The old fit is reported
next to it. A run stops when the wide fit fails.

| Outcome | Meaning |
| --- | --- |
| The present steering passes | The mesh was never the problem. No new motion is needed for this. |
| Only columns pass | The new motion is needed, together with the wide fit. |
| None passes | Flat cells do not hold the field long enough. The mesh has to be redesigned. |

### Result, 28 December 2026

**None of the four motions passes. The columns come closest.** The runs used
`0f072fbee` on cluster nodes with 24 threads each. The outputs are
[wide-present.txt](moved/wide-present.txt), [wide-unsteered.txt](moved/wide-unsteered.txt),
[wide-layered.txt](moved/wide-layered.txt) and [wide-columns.txt](moved/wide-columns.txt).
All values are for the wide fit.

| Motion | Last pass (Myr) | First fail (Myr) | Peak at the fail (μG) | Vector error | What fails |
| --- | ---: | ---: | ---: | ---: | --- |
| Present steering | 0 | 0.24 | 0.195 | 13.4% | peak, pressure ratio, error, divergence |
| Layered | 0.40 | 0.81 | 0.375 | 5.3% | peak, pressure ratio |
| No steering | 0.41 | 1.15 | 0.273 | 4.2% | peak, pressure ratio, 14 fits, 4 long cells |
| Columns | 1.14 | 1.25 | 0.0996 | 3.3% | 21 long cells |

The checks are four steps apart, so the times are coarse.

- **The wide fit does not rescue the earlier motions.** The separate fit of single bad
  cells had suggested that it might. The present steering fails at the first check.
- **The columns with the wide fit keep every limit on the field at every check.** They fail
  the limit on cell shape at 1.25 Myr: 21 cells reach farther than 4h from site to
  vertex. All lie in the four innermost columns, 0.08 kpc from the centre and
  77–80 pc from the middle plane, where layers are squeezed to about half a parsec.
- With the old fit the columns fail from 0.67 Myr on, as before.

By the table above, this outcome asks for a new mesh. The next section shows that the
starting gas has to be looked at first.

### The gas disc is not at rest

The saved cells of the column runs show that the disc swells. Gas with metals and
|z| < 240 pc, by mass:

| Radius (kpc) | Sound speed at 0 → 0.33 → 0.67 → 1.25 Myr (km/s) | Mean outward speed at 1.25 Myr (km/s) | Half-thickness, start → 1.25 Myr (pc) |
| --- | --- | ---: | --- |
| 0–1 | 15.5 → 28.3 → 35.1 → 39.3 | 26.5 | 18.2 → 36.1 |
| 1–2 | 15.5 → 26.8 → 33.1 → 37.1 | 25.0 | 18.3 → 35.0 |
| 2–3 | 15.5 → 24.7 → 30.5 → 35.2 | 19.8 | 23.2 → 35.2 |
| 3–5 | 15.5 → 21.7 → 26.5 → 31.4 | 11.3 | 37.8 → 43.6 |
| 5–9 | 15.5 → 18.3 → 20.8 → 24.1 | 3.1 | 85.0 → 86.4 |

The start has the same sound speed everywhere. The gas then heats up, most where it is
densest, and the heat per mass in the inner disc grows 6.4 times. The likely source is the
star formation model, which holds dense gas at a higher pressure. It was not switched off
to test this. The thin inner disc is then far from balance, and its
expansion squeezes the layers above it. A mesh made for the first moment does not
fit the disc that forms within 1 Myr.
