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
