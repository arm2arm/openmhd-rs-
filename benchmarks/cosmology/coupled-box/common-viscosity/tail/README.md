# Added heat on the finer 16³ clocks

**Both reconstructions passed the [finer clock comparison](../TIME_TAIL.md).**
The [original linear failure](../refinement/README.md) remains reproducible.
These runs isolate time subdivision at a fixed physical endpoint. They
do not establish a shock profile or validate a longer interval.

## Common endpoint

Each run starts at a = 0.25 and ends at 0.2511959383373448. J is
the number of synchronized intervals. H measures energy converted
by the explicit exchange in parts per million of the grid's initial
thermal energy. Excess is the part above the summed local deficits.

| J | Drift H | Drift excess | Limited linear H | Limited linear excess |
| ---: | ---: | ---: | ---: | ---: |
| 8 | 524.580012 | 254.602847 | 34.207347 | 6.529730 |
| 16 | 520.781572 | 252.619910 | 34.016214 | 6.854216 |
| 32 | 518.911634 | 251.636595 | 33.909151 | 7.452944 |
| 64 | 517.981515 | 251.147263 | 33.853173 | 8.632950 |

The three successive absolute differences in H fell from 3.798440 to
1.869937 to 0.930119 ppm with Drift and from 0.191133 to 0.107063 to
0.055978 ppm with limited linear reconstruction. All 240 accepted
intervals passed the physical and accounting checks. The minimum
K/K₀ was 0.9999999999999981, the minimum global thermal ratio exceeded
1.000013 and the largest CFL number was below 0.01606.

The linear total is approaching a nonzero value over this short time.
Even as its differences shrink, its excess over the local deficits
**increases**. At 64 intervals the total exceeds the summed deficits
by 34.23%. The comparison tests the change in total H. It does not
establish convergence of every component or justify extending the
heating prescription to the shocked flow.

## Why the first clock comparison failed

The table combines each zero-based x layer i with 15 − i using
the [reader’s per-layer results](../time_tail.py). Entries are signed changes of the
limited-linear heat in ppm, finer minus coarser. Each comes from the
difference in thermal energy across the exchange. The last row
includes all 16 planes. Per-plane deficits and excesses, with their
signs and rankings, are in the [full reduction](results.json).

| Planes | J = 2 → 4 | 4 → 8 | 8 → 16 | 16 → 32 | 32 → 64 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3 and 12 | −0.072412 | −0.067330 | −0.043432 | −0.022445 | −0.011192 |
| 4 and 11 | −0.075680 | −0.069013 | −0.044250 | −0.022842 | −0.011387 |
| 6 and 9 | +0.038588 | −0.062330 | −0.051447 | −0.030775 | −0.016649 |
| 7 and 8 | +0.031322 | −0.066063 | −0.053399 | −0.031783 | −0.017162 |
| All planes | −0.076003 | −0.262562 | −0.191133 | −0.107063 | −0.055978 |

In the first column the inner two pairs partly cancelled the outer
two. At the next refinement all four pairs contributed with the same
sign. That explains the increase in the global difference. The central
two planes never had a positive deficit on either ladder. They gained
heat from the conservative exchanges with their neighbours. Planes 6
and 9 each had one deficient step in every run with J ≥ 2. There is
no evidence here of a sudden increase in the central heat requirement.

## Reproduction

The [first submission](../tail-attempt/README.md) stopped at a parser
limit on the two highest clocks for each reconstruction. Build
`d04d4b3d60` retained the 4096 limit for ordinary jobs and allowed
the two denominators only for the registered fresh short trial. On
REANA the [17 Rust and 15 earlier Python checks](provenance.json)
and [five new reader controls](reader-tests/provenance.json) passed
before all eight trajectories ran on this build. The new execution
test exercised both higher clocks with their mandatory stops and
rejected partial or restarted variants.

Both streams from the four previously completed jobs matched byte for
byte. The two eight-step cases also matched the original refinement
archive. From the parent directory run `python3 -B time_tail.py tail`.
The reader verifies the earlier strict Linux reduction and raw records,
checks the independent initial integrals, uses the verified
fractional-power brackets, and reconstructs the exchanges, paired
gravity kicks and budgets. It reports the earlier and new decisions
separately. The JSON reproduced exactly on the collection host.
