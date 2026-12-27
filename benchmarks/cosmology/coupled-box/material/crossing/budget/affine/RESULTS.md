# Exact work along a recorded drift leaves every jump verdict unchanged

For every layer we integrated the quadratic compression stress on
its actual affine drift. At 128 layers and 768 steps this increased
the mass-weighted post-fold change in K by **0.01175%**. The median
lower-bound entropy gap on the original flanks fell from 0.07210420
to 0.07210383. None of the 751 original post-fold samples on either
side changed its joint verdict.

Here K = P/ρ^(5/3). The [protocol](PROTOCOL.md) fixes the trajectories,
momenta, pressure-peak labels and physical comparison intervals.
The computed changes describe sensitivities on those paths. The
pressure correction was never fed back into a force or a drift.

## Work along the recorded layers

Each increment is the mass-weighted change in K divided by K₀ from
common boundary 197 to 384, summed over the entire periodic domain.
The last column reports the minimum ratio of discrete to exact heat
in a single compressing layer during that interval.

| Layers / steps | Recorded | Exact on path | Increase | Minimum heat ratio |
| --- | ---: | ---: | ---: | ---: |
| 64 / 384 | 0.66386536 | 0.66392982 | 0.00971% | 0.99976630 |
| 128 / 384 | 0.61924598 | 0.61953730 | 0.04704% | 0.99905548 |
| 128 / 768 | 0.61958033 | 0.61965310 | 0.01175% | 0.99976415 |

The largest normalized discrepancy between recorded and independently
reconstructed discrete increments was 8.12 × 10⁻¹⁶. Halving the time
step at 128 layers reduced the accumulated work correction by a factor
of 4.00. This ratio alone says nothing about convergence of the shock.

## How changing the sampled path changes the source

Hold the 128/768 motion fixed and apply the exact source to pairs of
adjacent layers and consecutive drifts. Combining the layers **before**
evaluating compression nearly triples the post-fold source. The speed
in the quadratic stress depends on the change of the entire layer width.
This dependence persists even if both children have the same density.

| Sampling of the 128/768 motion | Two recorded drifts | One chord |
| --- | ---: | ---: |
| Separate children | 0.61965310 | 0.61920899 |
| Merged parent | 1.84510191 | 1.84428942 |

The actual 64/384 trajectory gives only 0.66392982 with the exact source.
The signed decomposition below uses the recorded 128/768 result as
origin. The path column includes every change in the solved motion,
including its gravitational response. The work column gives the change
in quadrature error between the two recorded calculations.

| Target | Time sampling | Spatial averaging | Interaction | Path | Work | Total change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 128 / 384 | −0.00044412 | 0 | 0 | +0.00032832 | −0.00021855 | −0.00033435 |
| 64 / 384 | −0.00044412 | +1.22544881 | −0.00036838 | −1.18035960 | +0.00000831 | +0.04428503 |

The large spatial and path contributions have opposite signs. The
small difference between two end states therefore understates the
sensitivity to spatial averaging. The signed sums close to within
2.40 × 10⁻¹⁶ in all four windows, including the last 96 common steps.

## Shock test and replay

On each side, 66, 85 and 168 native samples respectively reached the
entropy test. Every comparable gap shrank and all remained disjoint.
On the [same physical intervals](../../refine/WIDTHS.md), all 36
comparable epochs still show a larger gap on refinement for both
clocks and both entropy averages. With the equation-of-state average
at 128/768 the median increase was 0.14771. A quadrature correction
alone does not explain the spatial trend. The next comparison needs
a coupled pressure and momentum response at fixed physical support.

All [eight independent algebra checks](controls/provenance.json)
passed on REANA. Run `python3 -B paths.py` from this directory. The
[reader](paths.py) verifies the archived histories and fixed-interval
reference, uses all 1,536 accepted drifts, and reports the final K
offset by label. The [measurements](results.json) replay with CPython
3.9 and 3.12. The earlier [coarse-clock stop](../../RESULTS.md)
and all original shock failures remain on record.
