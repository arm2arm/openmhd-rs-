# Does the particle sampling result depend on grid placement?

20 December 2026 UTC · [M4 and issue #15](https://github.com/arm2arm/openmhd-rs-/issues/15)

## Protocol

The [eight-grid follow-up](BAND.md#follow-up-on-particle-sampling) improved
the common-mode dark matter force in the coarse case where ordinary
compensation failed. That comparison used one placement of the base
grid. Check whether the sign of the improvement depends on placement
before considering the expense of multiple particle assignments.

Reuse the 19 binary64 records, periodic unit box and conventions from
[BAND.md](BAND.md). Hold the physical coordinates, masses, gas assignment
and compensation fixed. Shift only the origin of the particle lattice
by all triples of 0, 1/4, 1/2 or 3/4 of its spacing. Express every
particle row in the same physical coordinates before combining it with
gas. Compare three rules at every offset, separately for both gas laws.

* **One** uses ordinary compensated particle CIC.
* **Two** averages the complex rows at the offset and its body-diagonal
  half-cell shift.
* **Eight** averages the rows at the offset and all seven nonzero
  Cartesian half-cell shifts.

Use each averaged row for both deposit and gather. Check eight against
a shifted grid with twice as many nodes per side, at the same modes.
Check the unshifted rows against the native FFT and the resulting
errors against the earlier comparisons. Reject discrepancies exceeding
1e−10 in code units. Use exact gas volume transforms and exact point
phases as the common continuum reference.

Report the RMS acceleration error for each species and the absolute
error in the binding energy (subtract the particle self terms).
Measure the worst error over offsets and count paired improvements,
ties and regressions relative to one. Count changes within 1e−10 as
ties. Require the total force and the mass-derivative energy identity
to agree within 1e−10 in every comparison. For each quantity, test
whether eight improves the worst sampled error at every closing state.
Keep exceptions. Test two by the same rule.

Keep the common and wider bands separate. Across the 16 closes count
the first 8³ snapshot once. Shifts that differ by a half-cell along an
averaged direction repeat the same calculation by symmetry. The
comparisons are paired and statistically dependent.
This isolates particle placement. A common translation of both grids
would require recomputing the transported gas history. A static binding
energy error cannot establish the energy drift of an evolution.

## Measurements on 20 December 2026

Averaging two particle grids lowered the worst sampled force and
binding energy errors in all 70 comparisons. Eight grids also passed
this test. **Both procedures made the dark matter force worse at one
coarse placement** under both gas laws. At 4³ and offset (3/4, 3/4,
3/4) of a cell the fitted-gas dark matter error rose from 0.135942
to 0.145847 for two grids and 0.148177 for eight. The earlier 92.77%
reduction applies to the original unshifted placement.

The first table compares each averaged rule with one grid at the
same offset. There are 35 state and band combinations (one at 4³,
32 at 8³, two at 16³), each with two gas laws and 64 offsets. The last
column counts comparisons that reduced the maximum over the 64 offsets.
The second table gives this maximum for the dark matter RMS acceleration
error with transported gas at the first close. Compare methods within
a row because increasing K changes the target.

| Grids | Error | Smaller | Tied | Larger | Smaller maximum |
| --- | --- | ---: | ---: | ---: | ---: |
| Two | gas | 4480 | 0 | 0 | 70/70 |
| Two | dark matter | 4478 | 0 | 2 | 70/70 |
| Two | binding energy | 3828 | 0 | 652 | 70/70 |
| Eight | gas | 4480 | 0 | 0 | 70/70 |
| Eight | dark matter | 4478 | 0 | 2 | 70/70 |
| Eight | binding energy | 3831 | 0 | 649 | 70/70 |

| Grid | K | One | Two | Eight |
| --- | ---: | ---: | ---: | ---: |
| 4³ | 1 | 1.302852 | 0.149728 | 0.148177 |
| 8³ | 1 | 0.418096 | 0.032371 | 0.031144 |
| 8³ | 3 | 2.935680 | 0.613255 | 0.381382 |
| 16³ | 1 | 0.107660 | 0.012998 | 0.012989 |
| 16³ | 7 | 24.976588 | 4.353404 | 2.223266 |

Over all 16 closes on 8³ with fitted gas and K = 1, the worst particle
error for two grids was 7.7–12.8% of its single-grid value. With eight
grids it was 7.4–12.6%. At K = 3 the two ranges were
20.7–21.0% and 13.0–13.5%, respectively. The two-grid method therefore
merits a timing test on the common modes. Keep the eight-grid or
equivalent refined calculation as a check on the wider band. Counting
grids alone gives no execution-time measurement.

Neither rule improves binding energy at every placement. Retain the
coupled energy and work tests before using either to drive an evolution.
This experiment leaves the Rust force law and all acceptance decisions
unchanged.

## Reproduction

The [calculation](sampling.py) uses a product of the three one-dimensional
linear interpolation factors. The [analytical tests](test_sampling.py)
compare explicit deposit onto displaced nodes, exercise periodic wrapping
and check joint translation of the lattice and positions. The largest
absolute discrepancy between eight averages and the corresponding
refined-grid coefficients was below 1.32 × 10⁻¹⁴. Use one BLAS thread.

The [results](../../../../tests/reference/m4_adaptation/925537bb0d/sampling.zip)
contain the side, stopping rule, closing index, original trace digest,
coefficient discrepancy and all errors. Each 64-row list follows
`itertools.product(range(4), repeat=3)` with z changing fastest. Each
row contains gas error, dark matter error and absolute binding energy
error in code units. The [standard-library checks](test_sampling_archive.py)
verify the digests, unshifted baselines, offset symmetries, direction
of changes and both tables.

Run from this directory. The last command prints one example with
NumPy, using the last adaptive close. To repeat all 19 comparisons
iterate over the records in `samples()` and use the matching side,
stop and index.

```sh
python3 -B test_sampling_archive.py -v
python3 -B test_sampling_archive.py --tables
python3 -B test_sampling.py -v
python3 -B - <<'PY'
from zipfile import ZipFile
from sampling import compare
from test_sampling_archive import samples
from test_probe_archive import BASE

r = samples()[-1]
with ZipFile(BASE / "76b497b565/forces.zip") as old:
    frame = old.read(f"{r['side']}-{r['stop']}.txt")
    got = compare(frame, r["side"], r["stop"], r["index"])
    print(got["bands"]["1"]["errors"]["transport"]["two"][0])
PY
```
