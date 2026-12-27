# Matching gas work increases the initial force error

**The reflected closing impulse moves the gas force farther from the
smooth reference on all three grids and both reconstructions.** At
64³ it raises the relative error from 0.0816% to 0.5649% on Drift and
0.4997% on limited linear. Velocity–gravity covariance is substantial,
but in five of six cases its signed sum opposes the net work discrepancy.

These are [initial-rate estimates](PROTOCOL.md) at a = 0.25, with
ε = 1/16. The reference integrates the smooth initial map with the
same spline. Each measured rate uses signed first-interval values
extrapolated to zero duration from clocks 768 and 1536. The earlier
[finite-interval study](../source-split/README.md) measured cumulative
work over a different time window.

## Force and power

Each percentage is the sum of absolute plane errors divided by the
sum of absolute smooth plane forces or powers, respectively. The
nominal force includes both ordinary kicks. The paired force includes
the reflected correction. W is the power inferred from accepted mass
transport through the faces, which the correction holds fixed.

| Method | N | Nominal force error | Paired force error | W error |
| --- | ---: | ---: | ---: | ---: |
| Drift | 16 | 1.4164% | 3.3744% | 4.8186% |
| Drift | 32 | 0.3327% | 1.6488% | 1.1877% |
| Drift | 64 | 0.0816% | 0.5649% | 0.2445% |
| Limited linear | 16 | 1.4164% | 1.8510% | 2.4560% |
| Limited linear | 32 | 0.3327% | 1.4901% | 0.8682% |
| Limited linear | 64 | 0.0816% | 0.4997% | 0.2103% |

At 64³ sampling the gas and dark matter sources changes the force on
smooth gas targets by 0.02262% and 0.0000030% respectively. Changing
those targets to uniform gas volumes changes the sampled force by
0.09492%. These changes partially cancel. The nominal force agrees
with the independently calculated uniform-target force to within
0.56 ppm of the smooth force norm on every grid.

## How much of W − K is covariance?

K denotes nominal kinetic power from the kicks. For sampled sources
acting on smooth gas targets, write Fₛ and Pₛ for force and power,
and Cₛ = Pₛ − q̄ Fₛ for the covariance with velocity. F₀ uses uniform
gas targets. The first four numerical columns are **signed sums** in
ppm of the smooth power norm. The last column divides the signed
covariance sum by the signed mismatch sum. The identity also includes
the small remainder Σ(q̄ F₀ − K), between +1.27 and +1.37 ppm.

| Method | N | W − Pₛ | Cₛ | q̄(Fₛ − F₀) | W − K | ΣCₛ / Σ(W − K) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Drift | 16 | −42179.9 | +29036.0 | −9224.5 | −22367.1 | −129.8% |
| Drift | 32 | −10430.3 | +7689.1 | −2303.8 | −5043.7 | −152.4% |
| Drift | 64 | −2092.6 | +1946.8 | −590.6 | −735.1 | −264.8% |
| Limited linear | 16 | −14807.4 | +29036.0 | −9224.5 | +5005.5 | +580.1% |
| Limited linear | 32 | −6189.3 | +7689.1 | −2303.8 | −802.7 | −957.9% |
| Limited linear | 64 | −1629.8 | +1946.8 | −590.6 | −272.3 | −714.9% |

The ratios exceed 100% in magnitude because the terms cancel. At 64³
with limited linear reconstruction, the covariance magnitude is 93.1%
of the sum of **absolute** plane mismatches, yet its signed contribution
is positive against a negative net mismatch. A subtraction based on
that 93.1% would have the wrong sign. The comparison favors checking
face mass transport and spatial force averaging together before a
longer run. It cannot identify irreversible heating, resolve a shock
or qualify a local force correction.

## Sensitivity and replay

Changing the pair of clocks used for extrapolation to 384 and 768
changes the force estimates by at most 1.93 ppm and the power
estimates by at most 4.47 ppm of their respective reference norms.
At 16³ the two finest adjacent clock pairs differ by less than
0.070 ppm in all four rates. These are sensitivity measurements,
not uncertainty bounds. Doubling quadrature resolution and Fourier
mode count separately changes the normalized reference values by
less than 3.2 × 10⁻¹⁷ and 3.8 × 10⁻¹⁶ respectively. The largest
uniform-target acceleration discrepancy from the recorded initial
field is 1.41 × 10⁻¹⁴ in code units.

The [five controls](controls/provenance.json), [three reference jobs
and comparison](rows/provenance.json) passed on REANA. The archived
stdout hashes, Python source hashes, three reference input hashes
and all 30 ledger hashes agree. The [full comparison](rows/comparison.txt)
reproduced exactly for both methods on all grids. From this directory,
supply the raw JSON records under the filenames expected by the reader.

```sh
d=$(mktemp -d)
for n in 16 32 64; do cp "rows/$n.txt" "$d/$n.json"; done
python3 -B review.py "$d" > "$d/comparison.txt"
cmp rows/comparison.txt "$d/comparison.txt"
```
