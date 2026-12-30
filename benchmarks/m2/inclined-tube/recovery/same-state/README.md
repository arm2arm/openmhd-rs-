# Switching to Drift on a Local state leaves the axial rate difference negative

**Drift greatly reduces the part of the target the discrete curl cannot
represent. It does not reverse the fine minus coarse axial rate at
t = 1/16.** On the same Local states, that rate is negative under
all three face choices. With Jump the target is more representable
than with Local but the axial rate difference is more negative.
A smaller incompatible norm alone is insufficient to fix the sign.

![Fraction of the induction increment outside the curl range and contributions to the axial rate difference at the two saved states](probe.png)

## Which part changes the axial difference?

The last four columns give fine minus coarse changes in axial ratio
per crossing multiplied by 1000. The net includes the face increment,
its orthogonal projection correction and the residual after two
screened passes. Percentages give the incompatible fraction of each
target increment.

| Start | Rule | Outside at 16 | Outside at 32 | Face | Projection | Screen | Net |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | Drift | 0.1284% | 0.1224% | +1.732 | +1.679 | +0.011 | +3.421 |
| 0 | Local | 1.8817% | 1.8932% | +1.761 | +5.301 | +0.028 | +7.091 |
| 0 | Jump | 1.6555% | 1.6732% | −8.182 | +3.088 | −0.017 | −5.110 |
| 1/16 | Drift | 0.0516% | 0.0292% | −6.702 | −0.126 | +0.023 | −6.805 |
| 1/16 | Local | 1.2753% | 1.0454% | −6.336 | −3.246 | +0.024 | −9.559 |
| 1/16 | Jump | 1.1346% | 0.9630% | −19.672 | −1.669 | +0.015 | −21.327 |

At the later time the Drift and Local face contributions are close.
Drift's smaller projection correction explains its less negative
net rate. The longitudinal component dominates the incompatible
norm. For Local at N = 32 it is 9.184 × 10⁻⁵ of the initial RMS
field there, versus 6.910 × 10⁻⁸ from null modes.

The earlier [Drift history](../phase/README.md) has positive
cumulative axial separation. Its face choice on an evolved Local
state is insufficient to recover that ordering in one interval.
The [reciprocal comparison](../reciprocal/README.md) subsequently
recovered a positive rate difference for Drift faces on Drift's
incoming state with either predictor. Local and Jump remained
negative in all four pairings at 1/16.

## Energy and translation

For the forward probe at 1/16, rates of change of the energy ratio
and of the mean translation error per crossing are

| Rule | Energy at 16 | Energy at 32 | Translation at 16 | Translation at 32 |
| --- | ---: | ---: | ---: | ---: |
| Drift | −0.000882 | −0.000259 | +0.04631 | +0.06022 |
| Local | −0.364776 | −0.196768 | +0.23090 | +0.23302 |
| Jump | −0.375779 | −0.203079 | +0.23766 | +0.23669 |

Translation compares with the discrete curl of the original sampled
potential shifted by the bulk flow, using mean vector distance over
0.001. At 1/16 the grid shift is integral and the prior errors
reproduce. The next fractional shift uses the sampled analytic
potential. These short slopes include the sampling phase.

## What is held fixed

Use the [archived Local pairs](../phase/README.md) at the only
two times with all cell vectors, t = 0 and 1/16. Restore the Drift
gas integrals and both sets of potentials and magnetic fields.
The file lacks the auxiliary velocity grid origin. Set it to the
bulk displacement t (1,1,2). Each regenerated frame, including both
fields, pressure and both sets of divergence estimates, had to match
the archive byte for byte.

Use the same Drift material traces, Local magnetic state and Local
predictor for all three correctors. Drift here means the magnetic
line traces **on this Local state**. Jump uses the full Compact
difference and Local uses a projection informed by neighbouring
fields. All three keep the line mean. These probes cannot supply
the cumulative outcome of changing a face rule.

The first control rejected the assumption that the raw curl stays
fixed when only the face inputs change. The [stage operator](../../../../../crates/mhd-vector-pot/src/moving3/stage.rs)
uses the face electromotive term and the face magnetic field in the
potential rate. The [amended probe](PROTOCOL.md#first-control-stop-and-independent-common-curl)
therefore measures each native result and separately solves twice
on the difference between its induction target and **Local's**
raw curl. This separates the change in the finite-volume target
from the change in this other path. All limits stayed fixed.

For target T, let P be its orthogonal projection onto the range
of the [actual discrete curl](../PROTOCOL.md#freeze-each-accepted-target).
The incompatible fraction is RMS(T − P) / RMS(T − B) for entering
field B. This is a fraction of the **increment** in a vector norm.
The axial ratio uses the mean absolute component along (−1,0,2)/√5
divided by the initial RMS field on each grid. Its change upon
projection can have either sign.

The intervals are 1/1024 and 1/2048, respectively. Compare rates
over each interval. At t = 1/16 these are forward probes beginning
at the previously compared endpoint. They describe a short response
on different histories at each resolution. They supply no new
comparison with the published points or evidence of convergence.

## Controls and evidence

At t = 0 the N = 32 Drift raw curl differs from Local's by up to
4.6365 × 10⁻⁵ of the field scale in a cell. On the same target the
native and common-raw final curls differ by only 1.1150 × 10⁻¹⁰.
Across all twelve probes, the largest final difference due to using
a different raw curl was below 3.86 × 10⁻¹⁰. The native Local and
common-raw results agreed within 4.94 × 10⁻¹⁵. Changing the raw
curl is a real effect, but two passes leave little of it here.

All four archived frames regenerated exactly. The first Local
target, raw curl and final field hashes reproduced on both grids.
After the [first control stop](initial-controls.json), all eleven
revised controls, four matched probes and the independent comparison
ran as separate REANA workflows. The [probe output](measurements.json),
[complete report](report.json), [workflow records](runs.json)
and [replay guide](REPLAY.md) include all inputs, checks, translation
errors and three divergence estimators. The archived runs have
four requested Rayon threads and CPUs per probe. Resource receipts
reported one processor, so these results carry no scaling claim.
The archive replay reproduced every parsed value. Figure 15
agreement remains open and production settings are unchanged.
