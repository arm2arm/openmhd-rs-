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
