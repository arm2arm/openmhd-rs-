# Sensitivity of the failed windows to time sampling

This diagnostic follows the [failed six-unit comparison](RESULTS.md)
on 27 December 2026 UTC. It uses only the archived histories.
Reproduce all twelve decisions with the [original reader](dyadic.py)
and retain all sixteen window failures, including the four pressure
failures. There is no new acceptance rule or subsequent run.

For each of the 84 windows compute trapezoidal and composite Simpson
means on the full uniform samples (16 per unit interval) and every
other sample (eight per unit interval). Retain both endpoints. Use
each rule for pressure and for each of the four stress components.
Hold endpoint storage, cumulative cooling and applied blend work
fixed. Report

    pressure error = ⟨P⟩ / [(γ−1) β C] − 1
    energy error   = (ΔE/Δt + C − S Σⱼ⟨Tⱼ⟩) / C
    blend fraction = ΔWblend / (Δt C).

Here C is the positive integrated cooling loss divided by the window
length. Wblend uses the three accepted-stage weights at the actual
step sizes. Compare the signed energy error with the measured blend
fraction subtracted. This last number is an accounting diagnostic.
Changing the flux would also change the entire trajectory.

First stage sampling.py and test_sampling.py together. Run each
method of Sampling as `python3 -B test_sampling.py Sampling.test_NAME -v`
in an independent concurrent REANA workflow with one CPU, one thread
and 1 GiB. Require all four controls before using
`python3 -B sampling.py rows`. Exit zero indicates successful replay.
The archived numerical decision stays false and transport unmeasured.

## Results

All [four controls](sampling-controls/provenance.json) passed
individually on REANA. The [full comparison](sampling.json)
reproduced the 84 original decisions. The following ranges use the
sixteen energy failures for the first two columns of measurements
and the four pressure failures for the last column. Errors are
dimensionless fractions. Both rules with eight intervals per unit
time discard alternate interior samples.

| Rule | Signed energy error | Energy error less blend fraction | Signed pressure error |
|---|---:|---:|---:|
| Trapezoidal, 16 | 0.13816 to 0.22615 | 0.01648 to 0.03490 | 0.00107498 to 0.00107550 |
| Trapezoidal, 8 | 0.16472 to 0.22794 | 0.01148 to 0.08601 | 0.00427695 to 0.00427830 |
| Simpson, 16 | 0.12111 to 0.22556 | 0.01346 to 0.02423 | 0.00000730 to 0.00000826 |
| Simpson, 8 | 0.11009 to 0.22375 | 0.00668 to 0.02280 | −0.00051427 to −0.00051206 |

The pressure comparison is sensitive to the sampling rule. Simpson
weights at the original cadence reduce the largest of the four
pressure discrepancies to 8.26 × 10⁻⁶. All sixteen energy errors
remain above 0.1 with every rule. The largest change in energy
error on halving the trapezoidal cadence is 0.05116 or less.
The measured low-order flux contribution remains large even with
the alternative quadratures. Testing a different update would
require fresh trajectories and all existing checks.
